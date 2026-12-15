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

    def test_cli_exit_codes(self):
        self.assertEqual(main([str(ROOT / "examples" / "clean.csv")]), 0)
        self.assertEqual(main([str(ROOT / "examples" / "products.csv")]), 1)
        self.assertEqual(
            main([str(ROOT / "examples" / "products.csv"), "--fail-on", "never"]), 0
        )
        self.assertEqual(main(["/no/such/file.csv"]), 2)


if __name__ == "__main__":
    unittest.main()
