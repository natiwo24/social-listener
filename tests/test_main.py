import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from src.main import run_pipeline


class TestPipeline(unittest.TestCase):
    def setUp(self):
        self.config = SimpleNamespace(DEFAULT_SUBREDDITS=["python"])
        self.post = {"id": "reddit_1", "title": "Python"}
        self.collector = Mock()
        self.collector.collect_posts.return_value = [self.post]
        self.db = Mock()
        self.db.insert_post.return_value = True
        self.db.get_unprocessed_posts.return_value = [self.post]
        self.db.save_analysis_and_mark_processed.return_value = None
        self.analyzer = Mock()
        self.analyzer.analyze_full.return_value = {
            "post_id": "reddit_1",
            "sentiment": {"sentiment": "positive", "confidence": 0.9},
            "topics": {"topics": ["python"]},
            "summary": {"summary": "Python discussion"},
        }

    def test_successful_pipeline_saves_analysis_atomically(self):
        result = run_pipeline(self.config, self.db, self.collector, self.analyzer)

        self.assertEqual(result, 0)
        self.db.save_analysis_and_mark_processed.assert_called_once()

    def test_failed_analysis_leaves_post_unprocessed(self):
        self.analyzer.analyze_full.side_effect = RuntimeError("API unavailable")

        result = run_pipeline(self.config, self.db, self.collector, self.analyzer)

        self.assertEqual(result, 1)
        self.db.save_analysis_and_mark_processed.assert_not_called()

    def test_collection_failure_is_reported_but_pending_posts_are_processed(self):
        self.collector.collect_posts.side_effect = RuntimeError("Reddit unavailable")

        result = run_pipeline(self.config, self.db, self.collector, self.analyzer)

        self.assertEqual(result, 1)
        self.db.save_analysis_and_mark_processed.assert_called_once()


if __name__ == "__main__":
    unittest.main()
