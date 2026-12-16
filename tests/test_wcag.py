# -*- coding: utf-8 -*-
"""Tests for WCAGAuditBaran - pure functions, no browser."""
import contextlib
import io
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import dedupe  # noqa: E402
import wcagaudit_baran as wcag  # noqa: E402

AXE = {"violations": [
    {"id": "image-alt", "impact": "critical", "help": "Images must have alternate text",
     "helpUrl": "https://dequeuniversity.com/rules/axe/4/image-alt",
     "description": "Ensure img elements have alternate text",
     "tags": ["wcag2a", "wcag111", "cat.text-alternatives"],
     "nodes": [
         {"target": ["header > img:nth-child(1)"], "html": '<img src="logo.png">',
          "failureSummary": "Fix any of the following"},
         {"target": ["footer > img:nth-child(2)"], "html": '<img src="x.png">',
          "failureSummary": "Fix any of the following"}]},
    {"id": "color-contrast", "impact": "serious", "help": "Contrast must be sufficient",
     "helpUrl": "https://dequeuniversity.com/rules/axe/4/color-contrast",
     "description": "Elements must meet contrast ratios",
     "tags": ["wcag2aa", "wcag143"],
     "nodes": [{"target": ["p:nth-child(3)"], "html": "<p>text</p>",
                "failureSummary": "Increase the contrast"}]},
]}


class DedupeTests(unittest.TestCase):
    def test_normalize_selector(self):
        self.assertEqual(dedupe.normalize_selector(["main > div:nth-child(3) > a"]),
                         "main > div:nth-child(*) > a")

    def test_normalize_html(self):
        normalized = dedupe.normalize_html('<img id="123" src="x.png">')
        self.assertIn("id=*", normalized)
        self.assertNotIn("123", normalized)
        self.assertIn("#", dedupe.normalize_html("<p>page 42</p>"))

    def test_wcag_tags(self):
        self.assertEqual(dedupe.wcag_tags(["wcag2a", "wcag111", "best-practice"]),
                         ["WCAG111", "WCAG2A"])

    def test_violation_records(self):
        records = dedupe.violation_records("https://a/", AXE)
        self.assertEqual(len(records), 3)
        self.assertEqual(records[0]["rule"], "image-alt")
        self.assertEqual(records[-1]["impact"], "serious")

    def test_dedupe_groups_across_pages(self):
        records = (dedupe.violation_records("https://a/", AXE) +
                   dedupe.violation_records("https://b/", AXE))
        grouped = dedupe.dedupe(records)
        self.assertEqual(len(grouped), 3)
        self.assertTrue(all(item["page_count"] == 2 for item in grouped))
        self.assertTrue(all(item["occurrences"] == 2 for item in grouped))

    def test_score_and_grade(self):
        self.assertEqual(dedupe.score([]), (100, "A"))
        value, _letter = dedupe.score([{"rule": "x", "impact": "critical"},
                                       {"rule": "x", "impact": "critical"}])
        self.assertLess(value, 100)
        self.assertEqual(dedupe.grade(95), "A")
        self.assertEqual(dedupe.grade(80), "B")
        self.assertEqual(dedupe.grade(65), "C")
        self.assertEqual(dedupe.grade(45), "D")
        self.assertEqual(dedupe.grade(10), "F")

    def test_parse_sitemap(self):
        xml = ("<urlset><url><loc>https://a/</loc></url>"
               "<url><loc> https://b/x </loc></url></urlset>")
        self.assertEqual(dedupe.parse_sitemap(xml), ["https://a/", "https://b/x"])

    def test_custom_records(self):
        records = dedupe.custom_records(
            "u", [{"selector": "button", "html": "<button>x</button>", "size": "12x12"}],
            [{"selector": "div", "html": "<div>", "reason": "Tab key handler"}])
        self.assertEqual(records[0]["rule"], "target-size")
        self.assertEqual(records[1]["rule"], "keyboard-trap-heuristic")

    def test_count_by_impact(self):
        self.assertEqual(dedupe.count_by_impact(
            [{"impact": "critical"}, {"impact": "critical"}, {"impact": "minor"}]),
            {"critical": 2, "minor": 1})


class ReportTests(unittest.TestCase):
    def test_build_report_escapes_and_fills(self):
        issues = dedupe.dedupe(dedupe.violation_records("https://a/", AXE))
        page = wcag.build_report("<script>Agency</script>", "Client", "https://x/",
                                 issues, [{"url": "https://a/", "issues": 3, "critical": 1}],
                                 62, "C", "4.14.1")
        self.assertIn("62", page)
        self.assertNotIn("<script>Agency</script>", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("color-contrast", page.replace("-", "-"))
        self.assertIn("image-alt", page)

    def test_axe_version(self):
        self.assertRegex(wcag.axe_version(), r"^\d+\.\d+\.\d+$")

    def test_normalize_url(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.html")
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("<html></html>")
            self.assertTrue(wcag.normalize_url(path).startswith("file://"))
        self.assertEqual(wcag.normalize_url("example.com"), "https://example.com")

    def test_main_requires_a_target(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(wcag.main([]), 2)

    def test_main_missing_session(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(wcag.main(["--url", "https://x", "--session", "/nope.json"]), 2)


if __name__ == "__main__":
    unittest.main()
