"""Core checks for ShelfLint.

ShelfLint audits a product catalog CSV (Shopify, WooCommerce, a supplier
spreadsheet, ...) before it is published. It never modifies the input and
never invents product facts: risky marketing claims are flagged so a human
can attach evidence, not silently rewritten.
"""

from __future__ import annotations

import csv
import io
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

# Canonical field -> accepted header names (English + Chinese supplier sheets).
ALIASES: dict[str, tuple[str, ...]] = {
    "sku": ("sku", "variant sku", "货号", "商品编码", "商家编码"),
    "title": ("title", "name", "product name", "标题", "商品名称", "产品名称", "名称"),
    "description": (
        "description",
        "body (html)",
        "body_html",
        "short description",
        "描述",
        "商品描述",
        "产品描述",
        "详情",
    ),
    "price": (
        "price",
        "variant price",
        "regular price",
        "售价",
        "价格",
        "销售价",
        "常规售价",
        "常规价格",
    ),
    "sale_price": ("sale price", "促销价格", "促销价", "特价"),
    "compare_at_price": (
        "compare at price",
        "compare-at price",
        "variant compare at price",
        "原价",
        "划线价",
        "市场价",
    ),
    "image": ("image", "image src", "image url", "image_url", "images", "图片", "主图", "图片链接"),
    "image_alt": ("image alt text", "image alt", "alt text", "alt", "图片alt", "图片说明"),
    "weight": (
        "weight",
        "weight (kg)",
        "weight (lbs)",
        "variant grams",
        "grams",
        "重量",
        "重量(g)",
        "重量(公斤)",
        "重量(kg)",
    ),
    "inventory": ("inventory", "stock", "inventory quantity", "variant inventory qty", "库存", "库存数量"),
    "category": ("category", "categories", "product category", "类目", "分类", "产品类目"),
    "brand": ("brand", "vendor", "品牌", "厂商"),
    "gtin": (
        "gtin",
        "gtin, upc, ean or isbn",
        "gtin、upc、ean 或 isbn",
        "barcode",
        "variant barcode",
        "upc",
        "ean",
        "isbn",
        "条码",
        "条形码",
    ),
    # WooCommerce row type: simple / variable / variation. Variation rows
    # inherit description, category and images from their parent product.
    "row_type": ("type", "类型"),
}

# Claims that marketplaces and regulators routinely ask sellers to prove.
# ShelfLint does not say the claim is false; it says "show your evidence".
RISKY_CLAIMS: tuple[tuple[str, str], ...] = (
    (r"bpa[\s-]?free", "BPA-free"),
    (r"fda[\s-]?(approved|cleared|certified)", "FDA approved/cleared"),
    (r"medical[\s-]?grade", "medical grade"),
    (r"food[\s-]?grade", "food grade"),
    (r"100%\s*(safe|non[\s-]?toxic|natural|organic)", "100% safe/natural/organic"),
    (r"non[\s-]?toxic", "non-toxic"),
    (r"antibacterial|anti[\s-]?bacterial|kills?\s+99", "antibacterial / kills 99%"),
    # "treat" alone is usually the snack noun in pet catalogs ("treat puzzle",
    # "dry treats"), so only flag it in a medical context.
    (
        r"\bcures?\b|\bheals?\b|\bhealing\b"
        r"|\btreat(?:s|ed|ing|ment)?\s+(?:for\s+)?(?:anxiety|infection|disease|illness|pain|allerg\w*|diarrh\w*|vomit\w*|inflammation|arthritis|skin|ear|eye)",
        "cure/treat/heal",
    ),
    (r"waterproof", "waterproof (state the IP rating)"),
    (r"guaranteed|money[\s-]?back guarantee", "guaranteed"),
    (r"#\s?1\b|number one|best[\s-]?selling|world'?s best", "#1 / best-selling"),
    (r"eco[\s-]?friendly|environmentally friendly", "eco-friendly"),
    ("无毒", "无毒"),
    ("食品级", "食品级"),
    ("医用级", "医用级"),
    ("抗菌|杀菌|消毒", "抗菌/杀菌/消毒"),
    ("治疗|治愈|疗效", "治疗/疗效"),
    ("防水", "防水（请标注 IP 等级）"),
    ("销量第一|全网第一|最好|最佳", "销量第一/最好"),
    ("纯天然|零添加", "纯天然/零添加"),
)

PLACEHOLDERS = (
    "lorem ipsum",
    "placeholder",
    "coming soon",
    "tbd",
    "待填写",
    "待补充",
    "示例文本",
    "xxxx",
)

CJK_RE = re.compile(r"[\u4e00-\u9fff]")
HTML_RE = re.compile(r"<[a-z][^>]*>", re.IGNORECASE)
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


@dataclass
class Issue:
    severity: str  # error | warning | info
    code: str
    row: int  # CSV line number, header is line 1
    sku: str
    field: str
    message: str
    suggestion: str = ""

    def as_dict(self) -> dict:
        return {
            "severity": self.severity,
            "code": self.code,
            "row": self.row,
            "sku": self.sku,
            "field": self.field,
            "message": self.message,
            "suggestion": self.suggestion,
        }


@dataclass
class Report:
    rows_checked: int
    issues: list[Issue] = field(default_factory=list)
    columns_seen: list[str] = field(default_factory=list)
    fields_mapped: dict[str, str] = field(default_factory=dict)

    @property
    def counts(self) -> dict[str, int]:
        out = {"error": 0, "warning": 0, "info": 0}
        for issue in self.issues:
            out[issue.severity] += 1
        return out

    @property
    def score(self) -> int:
        """0-100 catalog health score. Errors hurt most; a clean catalog is 100."""
        if self.rows_checked == 0:
            return 0
        penalty = self.counts["error"] * 5 + self.counts["warning"] * 2 + self.counts["info"]
        # Scale by catalog size so one bad row in 10,000 is not a catastrophe,
        # but a small catalog full of problems still scores badly.
        per_row = penalty / max(1, self.rows_checked)
        return max(0, min(100, round(100 - 18 * math.sqrt(per_row))))

    def as_dict(self) -> dict:
        return {
            "rows_checked": self.rows_checked,
            "score": self.score,
            "counts": self.counts,
            "fields_mapped": self.fields_mapped,
            "issues": [i.as_dict() for i in self.issues],
        }


def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def read_rows(path: str | Path) -> tuple[list[dict[str, str]], list[str]]:
    text = _decode(Path(path).read_bytes())
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = [h.strip() for h in (reader.fieldnames or []) if h and h.strip()]
    rows: list[dict[str, str]] = []
    for raw_row in reader:
        row = {}
        for key, value in raw_row.items():
            if key is None:
                continue
            row[key.strip()] = (value or "").strip()
        if any(row.values()):
            rows.append(row)
    return rows, headers


def _normalise_header(header: str) -> str:
    # WooCommerce localised exports mix full-width and half-width punctuation,
    # e.g. 重量（公斤） vs 重量(公斤); treat them as the same header.
    text = header.lower().replace("（", "(").replace("）", ")")
    return re.sub(r"\s+", " ", text).strip()


def map_fields(headers: list[str]) -> dict[str, str]:
    """Return {canonical_field: actual_header} for headers we recognise."""
    lowered = {_normalise_header(h): h for h in headers}
    mapped: dict[str, str] = {}
    for canonical, aliases in ALIASES.items():
        for alias in aliases:
            if alias in lowered:
                mapped[canonical] = lowered[alias]
                break
    return mapped


def _number(value: str) -> float | None:
    cleaned = value.replace(",", "").replace("$", "").replace("¥", "").strip()
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _first_image(value: str) -> str:
    # WooCommerce exports gallery images separated by commas or pipes.
    for sep in ("|", ","):
        if sep in value:
            return value.split(sep)[0].strip()
    return value.strip()


def audit(
    rows: list[dict[str, str]],
    headers: list[str],
    target_lang: str = "en",
    min_description_chars: int = 40,
    max_title_chars: int = 140,
) -> Report:
    mapped = map_fields(headers)
    report = Report(rows_checked=len(rows), columns_seen=headers, fields_mapped=mapped)

    def get(row: dict[str, str], canonical: str) -> str:
        header = mapped.get(canonical)
        return row.get(header, "").strip() if header else ""

    def add(severity, code, line, sku, fld, message, suggestion=""):
        report.issues.append(Issue(severity, code, line, sku, fld, message, suggestion))

    seen_sku: dict[str, int] = {}
    seen_title: dict[str, int] = {}
    seen_description: dict[str, int] = {}

    for index, row in enumerate(rows):
        line = index + 2  # header is line 1
        sku = get(row, "sku")
        title = get(row, "title")
        description = get(row, "description")
        label = sku or f"row {line}"
        row_type = get(row, "row_type").lower()
        is_variation = row_type == "variation"
        is_variable_parent = row_type == "variable"

        # --- identity ---------------------------------------------------
        if "sku" in mapped and not sku:
            add("error", "missing_sku", line, label, "sku",
                "SKU is empty.", "Give every variant a unique SKU before importing.")
        elif sku:
            key = sku.lower()
            if key in seen_sku:
                add("error", "duplicate_sku", line, sku, "sku",
                    f"SKU duplicates line {seen_sku[key]}.",
                    "SKUs must be unique; imports overwrite or reject duplicates.")
            else:
                seen_sku[key] = line

        if "title" in mapped and not title and not is_variation:
            add("error", "missing_title", line, label, "title", "Title is empty.")
        if title and not is_variation:
            if len(title) > max_title_chars:
                add("warning", "title_too_long", line, label, "title",
                    f"Title is {len(title)} characters (limit {max_title_chars}).",
                    "Marketplaces truncate long titles; put the key words first.")
            letters = [c for c in title if c.isalpha()]
            if len(letters) >= 12 and all(c.isupper() for c in letters):
                add("warning", "title_all_caps", line, label, "title",
                    "Title is ALL CAPS.", "Use normal capitalisation; all-caps reads as spam.")
            key = re.sub(r"\s+", " ", title.lower())
            if key in seen_title:
                add("warning", "duplicate_title", line, label, "title",
                    f"Title duplicates line {seen_title[key]}.",
                    "Duplicate titles compete with each other in search.")
            else:
                seen_title[key] = line

        # --- price --------------------------------------------------------
        if "price" in mapped:
            raw_price = get(row, "price")
            price = _number(raw_price)
            if not raw_price and not is_variable_parent:
                # A variable parent carries no price of its own in WooCommerce;
                # its variations do.
                add("error", "missing_price", line, label, "price", "Price is empty.")
            elif raw_price and price is None:
                add("error", "invalid_price", line, label, "price",
                    f"Price {raw_price!r} is not a number.")
            elif price is not None and price <= 0:
                add("error", "zero_price", line, label, "price",
                    "Price is zero or negative.", "A $0 product can be ordered for free.")
            compare = _number(get(row, "compare_at_price"))
            if price is not None and compare is not None and 0 < compare <= price:
                add("warning", "compare_at_not_higher", line, label, "compare_at_price",
                    "Compare-at price is not higher than the price.",
                    "A fake discount looks broken and can violate marketplace rules.")
            sale = _number(get(row, "sale_price"))
            if price is not None and sale is not None and sale >= price:
                add("warning", "sale_price_not_lower", line, label, "sale_price",
                    "Sale price is not lower than the regular price.",
                    "Customers see a 'sale' that saves nothing; fix or remove it.")

        # --- image --------------------------------------------------------
        if "image" in mapped and not is_variation:
            image = _first_image(get(row, "image"))
            if not image:
                add("error", "missing_image", line, label, "image",
                    "No product image.", "Listings without a main image rarely sell.")
            else:
                parsed = urlparse(image)
                if parsed.scheme not in ("http", "https") or not parsed.netloc:
                    add("warning", "invalid_image_url", line, label, "image",
                        f"Image value {image[:60]!r} is not a full http(s) URL.",
                        "Use a direct image URL, not a product page or local file path.")
            if "image_alt" in mapped and image and not get(row, "image_alt"):
                add("info", "missing_image_alt", line, label, "image_alt",
                    "Image alt text is empty.",
                    "Alt text helps search engines and screen readers.")

        # --- description --------------------------------------------------
        if "description" in mapped and not is_variation:
            plain = HTML_RE.sub(" ", description).strip()
            if not plain:
                add("warning", "missing_description", line, label, "description",
                    "Description is empty.")
            elif len(plain) < min_description_chars:
                add("warning", "short_description", line, label, "description",
                    f"Description is only {len(plain)} characters.",
                    "Say what it is, what it fits, and what is in the box.")
            if plain:
                key = re.sub(r"\s+", " ", plain.lower())
                if len(key) >= min_description_chars and key in seen_description:
                    add("warning", "duplicate_description", line, label, "description",
                        f"Description duplicates line {seen_description[key]}.",
                        "Copied supplier copy ranks poorly and may describe another variant.")
                elif len(key) >= min_description_chars:
                    seen_description[key] = line

        # --- placeholder + risky claims + leftover language ---------------
        haystacks = {"title": title, "description": description}
        for fld, text in haystacks.items():
            if not text:
                continue
            low = text.lower()
            for marker in PLACEHOLDERS:
                if marker in low:
                    add("error", "placeholder_text", line, label, fld,
                        f"Placeholder text {marker!r} is still in the {fld}.")
                    break
            for pattern, claim in RISKY_CLAIMS:
                if re.search(pattern, text, re.IGNORECASE):
                    add("warning", "risky_claim", line, label, fld,
                        f"Claim needs evidence: {claim}.",
                        "Keep the test report / certificate on file, or soften the wording.")
            if target_lang == "en" and CJK_RE.search(text):
                add("warning", "untranslated_text", line, label, fld,
                    f"{fld.capitalize()} still contains Chinese characters.",
                    "Translate it, or run with --target-lang zh if this is intentional.")

        # --- logistics fields ---------------------------------------------
        if "weight" in mapped:
            raw_weight = get(row, "weight")
            weight = _number(raw_weight)
            if not raw_weight and not is_variation:
                add("warning", "missing_weight", line, label, "weight",
                    "Weight is empty.", "Shipping quotes and labels need a weight.")
            elif raw_weight and (weight is None or weight <= 0):
                add("warning", "invalid_weight", line, label, "weight",
                    f"Weight {raw_weight!r} is not a positive number.")
        if "inventory" in mapped:
            raw_stock = get(row, "inventory")
            stock = _number(raw_stock)
            if raw_stock and (stock is None or stock < 0 or stock != int(stock)):
                add("warning", "invalid_inventory", line, label, "inventory",
                    f"Inventory {raw_stock!r} is not a non-negative whole number.")
        if "category" in mapped and not get(row, "category") and not is_variation:
            add("info", "missing_category", line, label, "category",
                "Category is empty.", "Uncategorised products are hard to browse and filter.")
        if "gtin" in mapped and not get(row, "gtin") and not is_variation:
            add("info", "missing_gtin", line, label, "gtin",
                "GTIN/barcode is empty.",
                "Google Shopping and Meta feeds often require a GTIN or an exemption.")

    report.issues.sort(key=lambda i: (SEVERITY_ORDER[i.severity], i.row, i.code))
    return report


def audit_file(path: str | Path, **kwargs) -> Report:
    rows, headers = read_rows(path)
    return audit(rows, headers, **kwargs)
