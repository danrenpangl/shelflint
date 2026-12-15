"""Command line interface for ShelfLint."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checks import Report, audit_file

ICONS = {"error": "✗", "warning": "!", "info": "i"}


def render_text(report: Report) -> str:
    counts = report.counts
    lines = [
        f"ShelfLint: {report.rows_checked} row(s) checked, "
        f"health score {report.score}/100",
        f"  errors: {counts['error']}  warnings: {counts['warning']}  info: {counts['info']}",
        "",
    ]
    if not report.issues:
        lines.append("No issues found. This catalog is ready to publish.")
        return "\n".join(lines)
    for issue in report.issues:
        lines.append(
            f"{ICONS[issue.severity]} line {issue.row} [{issue.sku}] "
            f"{issue.code}: {issue.message}"
        )
        if issue.suggestion:
            lines.append(f"    -> {issue.suggestion}")
    return "\n".join(lines)


def render_markdown(report: Report) -> str:
    counts = report.counts
    lines = [
        "# ShelfLint report",
        "",
        f"- Rows checked: **{report.rows_checked}**",
        f"- Health score: **{report.score}/100**",
        f"- Errors: **{counts['error']}** · Warnings: **{counts['warning']}** "
        f"· Info: **{counts['info']}**",
        "",
    ]
    if not report.issues:
        lines.append("No issues found. This catalog is ready to publish.")
        return "\n".join(lines)
    lines += [
        "| Severity | Line | SKU | Check | Problem | Fix |",
        "| --- | ---: | --- | --- | --- | --- |",
    ]
    for issue in report.issues:
        def esc(text: str) -> str:
            return text.replace("|", "\\|")

        lines.append(
            f"| {issue.severity} | {issue.row} | {esc(issue.sku)} | `{issue.code}` "
            f"| {esc(issue.message)} | {esc(issue.suggestion)} |"
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shelflint",
        description=(
            "Audit a Shopify / WooCommerce / supplier product CSV before "
            "publishing: missing fields, duplicate SKUs, broken prices, "
            "placeholder text, untranslated copy and claims that need evidence."
        ),
    )
    parser.add_argument("csv", help="Path to the product catalog CSV file")
    parser.add_argument(
        "--format",
        choices=("text", "markdown", "json"),
        default="text",
        help="Report format (default: text)",
    )
    parser.add_argument("--output", help="Write the report to this file instead of stdout")
    parser.add_argument(
        "--target-lang",
        choices=("en", "zh", "off"),
        default="en",
        help="Flag leftover Chinese in listings meant for English stores "
        "(default: en; use zh/off to disable)",
    )
    parser.add_argument(
        "--fail-on",
        choices=("error", "warning", "never"),
        default="error",
        help="Exit non-zero when issues at this level exist (default: error)",
    )
    parser.add_argument("--min-description-chars", type=int, default=40)
    parser.add_argument("--max-title-chars", type=int, default=140)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    path = Path(args.csv)
    if not path.is_file():
        print(f"shelflint: file not found: {path}", file=sys.stderr)
        return 2

    report = audit_file(
        path,
        target_lang=args.target_lang,
        min_description_chars=args.min_description_chars,
        max_title_chars=args.max_title_chars,
    )

    if args.format == "json":
        rendered = json.dumps(report.as_dict(), ensure_ascii=False, indent=2)
    elif args.format == "markdown":
        rendered = render_markdown(report)
    else:
        rendered = render_text(report)

    if args.output:
        Path(args.output).write_text(rendered + "\n", encoding="utf-8")
        print(f"Report written to {args.output} (score {report.score}/100)")
    else:
        print(rendered)

    counts = report.counts
    if args.fail_on == "error" and counts["error"]:
        return 1
    if args.fail_on == "warning" and (counts["error"] or counts["warning"]):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
