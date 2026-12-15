# ShelfLint

**Preflight checks for product catalog CSV files — before you publish, not after a marketplace rejects you.**

ShelfLint audits a Shopify, WooCommerce, or supplier product spreadsheet and
reports the problems that quietly cost sales: duplicate SKUs, missing images,
$0 prices, placeholder text, untranslated copy left in an English listing, and
marketing claims ("BPA-free", "food grade", "antibacterial", "waterproof")
that you may be asked to prove.

It runs locally, has **zero dependencies**, never modifies your file, and
never invents product facts. A risky claim is flagged so a human can attach
evidence — not silently rewritten by AI.

> 中文说明见 [README.zh-CN.md](README.zh-CN.md)。

## Quick start

```bash
git clone https://github.com/danrenpangl/shelflint.git
cd shelflint
PYTHONPATH=src python3 -m shelflint examples/products.csv
```

Or install it as a command:

```bash
pip install .
shelflint products.csv
```

Example output:

```text
ShelfLint: 4 row(s) checked, health score 33/100
  errors: 4  warnings: 15  info: 5

✗ line 3 [BOWL-BLU-01] duplicate_sku: SKU duplicates line 2.
    -> SKUs must be unique; imports overwrite or reject duplicates.
✗ line 4 [TOY-002] placeholder_text: Placeholder text 'tbd' is still in the description.
! line 4 [TOY-002] risky_claim: Claim needs evidence: BPA-free.
    -> Keep the test report / certificate on file, or soften the wording.
```

## What it checks

| Area | Checks |
| --- | --- |
| Identity | missing / duplicate SKU, missing / duplicate / over-long / ALL-CAPS title |
| Price | missing, non-numeric, zero or negative price; compare-at price that is not a real discount |
| Images | missing main image, image value that is not a full URL, missing alt text |
| Copy | missing or very short description, duplicated supplier copy, placeholder text (`TBD`, `待填写`, lorem ipsum) |
| Claims | BPA-free, FDA approved, medical/food grade, non-toxic, antibacterial, cure/treat, waterproof without an IP rating, "#1 / best-selling", and the Chinese equivalents （无毒、食品级、医用级、抗菌、治疗、防水、销量第一…) |
| Language | Chinese characters left in a listing meant for an English store |
| Logistics | missing/invalid weight, invalid inventory, missing category, missing GTIN/barcode |

Headers are recognised in English and Chinese, so a raw supplier sheet
（货号 / 商品名称 / 售价 / 主图 / 重量） works without renaming columns first.
UTF-8 and GB18030 encoded files are both accepted.

## Options

```bash
shelflint products.csv --format markdown --output report.md
shelflint products.csv --format json
shelflint products.csv --target-lang zh      # Chinese store: don't flag Chinese copy
shelflint products.csv --fail-on warning     # stricter CI gate
shelflint products.csv --fail-on never       # report only, always exit 0
```

Exit code is non-zero when errors are found, so it drops straight into CI or a
pre-import script.

## Why this exists

Sellers copy supplier spreadsheets and AI-generated copy into stores every
day. The copy often contains claims nobody verified — a material, a
certification, a waterproof rating — and fields nobody filled in. Marketplaces
suppress listings for exactly this, and buyers return products that do not
match the description. ShelfLint is the boring, deterministic check that
catches it first: no AI, no API key, no upload of your catalog to anyone.

## Roadmap

- [ ] Shopify / WooCommerce import-format presets with stricter rules
- [ ] Unit sanity checks (cm vs inch, g vs kg) in dimensions and weight
- [ ] Image URL reachability and dimension checks (opt-in, network)
- [ ] A `--fix` mode for safe mechanical fixes only (trim, casing, dedupe report)
- [ ] More claim patterns per category (pet, electronics, cosmetics, baby)

Issues and pull requests are welcome — especially real (anonymised) catalog
rows that ShelfLint should have caught.

## License

MIT. See [LICENSE](LICENSE).
