import csv
import json
import unittest
from io import StringIO

from src.reporting import export_rows, render_html_report


class TestReporting(unittest.TestCase):
    def setUp(self):
        self.rows = [{
            "id": "reddit_1",
            "platform": "reddit",
            "source": "python",
            "title": '<script>alert("x")</script>',
            "url": "https://reddit.example/post",
            "score": 5,
            "collected_at": "2026-11-30 10:00:00",
            "sentiment": "positive",
            "summary": "A useful post",
            "processed": 1,
        }]

    def test_json_export_is_valid(self):
        self.assertEqual(json.loads(export_rows(self.rows, "json")), self.rows)

    def test_csv_export_escapes_cells(self):
        formula_row = dict(self.rows[0], title="=1+1")
        result = list(csv.DictReader(StringIO(export_rows([formula_row], "csv"))))
        self.assertEqual(result[0]["title"], "'=1+1")

    def test_html_report_rejects_non_http_links(self):
        malicious_row = dict(self.rows[0], url='javascript:alert("x")')
        report = render_html_report([malicious_row])

        self.assertNotIn('href="javascript:', report)

    def test_csv_export_preserves_normal_cells(self):
        result = list(csv.DictReader(StringIO(export_rows(self.rows, "csv"))))
        self.assertEqual(result[0]["title"], self.rows[0]["title"])

    def test_html_report_escapes_untrusted_content_and_shows_metrics(self):
        report = render_html_report(self.rows)
        self.assertIn("Posts collected", report)
        self.assertIn("Positive", report)
        self.assertIn("&lt;script&gt;", report)
        self.assertNotIn('<script>alert("x")</script>', report)


if __name__ == "__main__":
    unittest.main()
