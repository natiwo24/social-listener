import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.analyzers.claude_analyzer import ClaudeAnalyzer


class TestClaudeAnalyzer(unittest.TestCase):
    def setUp(self):
        self.analyzer = ClaudeAnalyzer.__new__(ClaudeAnalyzer)
        self.analyzer.model = "claude-sonnet-5-5"
        self.analyzer.client = Mock()

    def test_analyze_full_uses_configured_model_and_parses_all_results(self):
        responses = [
            {"sentiment": "neutral", "confidence": 0.9},
            {"topics": ["python"], "technologies": ["sqlite"]},
            {"summary": "A Python discussion."},
        ]
        self.analyzer.client.messages.create.side_effect = [
            SimpleNamespace(content=[SimpleNamespace(text=json.dumps(data))])
            for data in responses
        ]

        result = self.analyzer.analyze_full({"id": "post1", "title": "Python", "content": "SQLite"})

        self.assertEqual(result["post_id"], "post1")
        self.assertEqual(result["topics"]["topics"], ["python"])
        self.assertEqual(self.analyzer.client.messages.create.call_count, 3)
        self.assertTrue(all(
            call.kwargs["model"] == "claude-sonnet-5-5"
            for call in self.analyzer.client.messages.create.call_args_list
        ))

    def test_invalid_json_is_not_replaced_with_success_shaped_fallback(self):
        self.analyzer.client.messages.create.return_value = SimpleNamespace(
            content=[SimpleNamespace(text="not json")]
        )

        with self.assertRaises(json.JSONDecodeError):
            self.analyzer.analyze_sentiment("text")

    def test_invalid_sentiment_is_rejected(self):
        self.analyzer.client.messages.create.return_value = SimpleNamespace(
            content=[SimpleNamespace(text='{"sentiment":"unknown","confidence":0}')]
        )

        with self.assertRaisesRegex(ValueError, "invalid sentiment"):
            self.analyzer.analyze_sentiment("text")


if __name__ == "__main__":
    unittest.main()
