"""Main entry point for Social Listener."""

import json
import logging
import sys
from typing import Dict

from src.analyzers.claude_analyzer import ClaudeAnalyzer
from src.collectors.reddit_collector import RedditCollector
from src.config import get_config
from src.database.db_manager import DatabaseManager

logger = logging.getLogger(__name__)


def run_pipeline(config, db, reddit_collector, claude_analyzer) -> int:
    """Collect Reddit posts, analyze pending posts, and persist successful results."""
    failures = 0
    collected = 0

    for subreddit in config.DEFAULT_SUBREDDITS[:2]:
        try:
            posts = reddit_collector.collect_posts(subreddit, limit=5)
        except Exception:
            logger.exception("Collection failed for r/%s", subreddit)
            failures += 1
            continue

        for post in posts:
            try:
                if db.insert_post(post):
                    collected += 1
            except Exception:
                logger.exception("Could not store collected post %s", post.get("id"))
                failures += 1

    logger.info("Collection finished: %d new posts stored", collected)

    try:
        unprocessed_posts = db.get_unprocessed_posts(limit=3)
    except Exception:
        logger.exception("Could not load unprocessed posts")
        return failures + 1

    analyzed = 0
    for post in unprocessed_posts:
        try:
            analysis: Dict = claude_analyzer.analyze_full(post)
            db.save_analysis_and_mark_processed({
                "post_id": post["id"],
                "analysis_type": "full",
                "sentiment": analysis["sentiment"]["sentiment"],
                "topics": ",".join(analysis["topics"]["topics"]),
                "summary": analysis["summary"]["summary"],
                "raw_analysis": json.dumps(analysis),
            })
            analyzed += 1
        except Exception:
            logger.exception("Analysis or persistence failed for post %s", post.get("id"))
            failures += 1

    logger.info(
        "Pipeline finished: %d analyzed, %d failures",
        analyzed,
        failures,
    )
    return 1 if failures else 0


def main() -> int:
    """Load configuration, initialize the pipeline, and return a process status."""
    config = get_config()
    logging.basicConfig(
        level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    missing = [
        name
        for name, value in (
            ("REDDIT_CLIENT_ID", config.REDDIT_CLIENT_ID),
            ("REDDIT_CLIENT_SECRET", config.REDDIT_CLIENT_SECRET),
            ("ANTHROPIC_API_KEY", config.ANTHROPIC_API_KEY),
        )
        if not value
    ]
    if missing:
        logger.error("Missing required configuration: %s", ", ".join(missing))
        return 2

    try:
        db = DatabaseManager(config.DB_PATH)
        reddit_collector = RedditCollector(
            client_id=config.REDDIT_CLIENT_ID,
            client_secret=config.REDDIT_CLIENT_SECRET,
            user_agent=config.REDDIT_USER_AGENT,
        )
        claude_analyzer = ClaudeAnalyzer(
            api_key=config.ANTHROPIC_API_KEY,
            model=config.ANTHROPIC_MODEL,
        )
    except Exception:
        logger.exception("Could not initialize Social Listener")
        return 2

    return run_pipeline(config, db, reddit_collector, claude_analyzer)


if __name__ == "__main__":
    sys.exit(main())
