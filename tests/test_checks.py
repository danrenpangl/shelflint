import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from shelflint import audit, audit_file  # noqa: E402
from shelflint.cli import main  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HEADERS = ["SKU", "Title", "Description", "Price", "Image Src", "Weight"]


def codes(report):
    return [issue.code for issue in report.issues]


class AuditTests(unittest.TestCase):
    def test_clean_example_has_no_issues(self):
        report = audit_file(ROOT / "examples" / "clean.csv")
        self.assertEqual(report.issues, [])
        self.assertEqual(report.score, 100)

    def test_dirty_example_flags_the_important_things(self):
        report = audit_file(ROOT / "examples" / "products.csv")
        found = codes(report)
        for expected in (
            "duplicate_sku",
            "duplicate_title",
            "duplicate_description",
            "missing_image",
            "zero_price",
            "placeholder_text",
            "risky_claim",
            "untranslated_text",
            "compare_at_not_higher",
            "title_all_caps",
        ):
            self.assertIn(expected, found)
        self.assertLess(report.score, 100)

    def test_chinese_supplier_headers_are_recognised(self):
        headers = ["货号", "商品名称", "商品描述", "售价", "主图", "重量"]
        rows = [
            {
                "货号": "A-1",
                "商品名称": "宠物慢食碗",
                "商品描述": "食品级材质，无毒抗菌，适合中小型犬使用，容量约两杯干粮。",
                "售价": "21.90",
                "主图": "https://example.com/a.jpg",
                "重量": "320",
            }
        ]
        report = audit(rows, headers, target_lang="zh")
        self.assertEqual(report.fields_mapped["sku"], "货号")
        self.assertIn("risky_claim", codes(report))
        self.assertNotIn("untranslated_text", codes(report))

    def test_untranslated_text_can_be_disabled(self):
        rows = [
            {
                "SKU": "A-1",
                "Title": "宠物慢食碗 Slow Feeder Bowl",
                "Description": "A maze bowl that slows down fast eaters at mealtime every day.",
                "Price": "9.99",
                "Image Src": "https://example.com/a.jpg",
                "Weight": "100",
            }
        ]
        self.assertIn("untranslated_text", codes(audit(rows, HEADERS)))
        self.assertNotIn(
            "untranslated_text", codes(audit(rows, HEADERS, target_lang="off"))
        )

    def test_woocommerce_chinese_export_headers(self):
        # Real WooCommerce zh-CN export: full-width punctuation, localised
        # price/weight/GTIN headers, and variation rows that inherit fields.
        headers = [
            "类型", "SKU", "GTIN、UPC、EAN 或 ISBN", "名称", "描述",
            "重量（公斤）", "促销价格", "常规售价", "分类", "图片", "库存",
        ]
        rows = [
            {
                "类型": "variable", "SKU": "TENT-1", "GTIN、UPC、EAN 或 ISBN": "",
                "名称": "Foldable Pet Tent",
                "描述": "A foldable tent with an arched frame and an open front for cats.",
                "重量（公斤）": "", "促销价格": "", "常规售价": "",
                "分类": "Cat Essentials", "图片": "https://example.com/tent.jpg",
                "库存": "100",
            },
            {
                "类型": "variation", "SKU": "TENT-1-GRY",
                "GTIN、UPC、EAN 或 ISBN": "", "名称": "Foldable Pet Tent - Grey",
                "描述": "", "重量（公斤）": "", "促销价格": "44.90",
                "常规售价": "39.90", "分类": "", "图片": "", "库存": "100",
            },
        ]
        report = audit(rows, headers)
        self.assertEqual(report.fields_mapped["price"], "常规售价")
        self.assertEqual(report.fields_mapped["weight"], "重量（公斤）")
        # Variable parent has no price of its own; variation inherits the rest.
        self.assertNotIn("missing_price", codes(report))
        self.assertNotIn("invalid_price", codes(report))
        self.assertNotIn("invalid_weight", codes(report))
        self.assertNotIn("missing_description", codes(report))
        self.assertNotIn("missing_image", codes(report))
        self.assertNotIn("missing_category", codes(report))
        # Sale price above regular price is a fake sale.
        self.assertIn("sale_price_not_lower", codes(report))
        self.assertIn("missing_weight", codes(report))
        self.assertIn("missing_gtin", codes(report))

    def test_treat_noun_is_not_a_medical_claim(self):
        rows = [
            {
                "SKU": "PUZZLE-1",
                "Title": "Rotating Treat Puzzle for Dogs",
                "Description": "Place small dry treats in the compartments and let "
                "your dog explore the layers during supervised play sessions.",
                "Price": "19.90",
                "Image Src": "https://example.com/puzzle.jpg",
                "Weight": "300",
            },
            {
                "SKU": "CALM-1",
                "Title": "Calming Chews for Dogs",
                "Description": "These chews treat anxiety and cure restlessness in "
                "dogs of every size, with results you can see in a week.",
                "Price": "24.90",
                "Image Src": "https://example.com/chews.jpg",
                "Weight": "200",
            },
        ]
        report = audit(rows, HEADERS)
        flagged = {i.sku for i in report.issues if i.code == "risky_claim"}
        self.assertEqual(flagged, {"CALM-1"})

    def test_cli_exit_codes(self):
        self.assertEqual(main([str(ROOT / "examples" / "clean.csv")]), 0)
        self.assertEqual(main([str(ROOT / "examples" / "products.csv")]), 1)
        self.assertEqual(
            main([str(ROOT / "examples" / "products.csv"), "--fail-on", "never"]), 0
        )
        self.assertEqual(main(["/no/such/file.csv"]), 2)


if __name__ == "__main__":
    unittest.main()
