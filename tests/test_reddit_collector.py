import unittest
from unittest.mock import Mock

from src.collectors.reddit_collector import RedditCollector


class TestRedditCollector(unittest.TestCase):
    def setUp(self):
        self.collector = RedditCollector.__new__(RedditCollector)
        self.collector.reddit = Mock()

    def test_collect_posts_uses_time_filtered_top_listing(self):
        submission = Mock(
            stickied=False,
            id="post1",
            title="Python",
            selftext="A post",
            author=Mock(name="author"),
            url="https://reddit.example/post1",
            score=4,
            created_utc=1_700_000_000,
        )
        subreddit = self.collector.reddit.subreddit.return_value
        subreddit.top.return_value = [submission]

        posts = self.collector.collect_posts("python", limit=4, time_filter="week")

        subreddit.top.assert_called_once_with(time_filter="week", limit=4)
        self.assertEqual(len(posts), 1)
        self.assertEqual(posts[0]["id"], "reddit_post1")

    def test_collection_errors_are_propagated(self):
        subreddit = self.collector.reddit.subreddit.return_value
        subreddit.top.side_effect = RuntimeError("request failed")

        with self.assertRaisesRegex(RuntimeError, "request failed"):
            self.collector.collect_posts("python")


if __name__ == "__main__":
    unittest.main()
