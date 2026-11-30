# Social Listener: learning and operations guide

This guide describes the repository's current implementation. The technical, analysis, and digest design documents describe proposed capabilities, not a deployed service.

## Learning outcomes

- **API integration:** Keep external API behavior distinct from library method signatures; a client initializing successfully does not guarantee requests will work. Log and check failures rather than treating an empty result as success.
- **Database design:** Choose stable IDs for deduplication, separate collected records from analysis results, parameterize SQL, and understand the tradeoffs of denormalized fields and a processed flag.
- **Configuration and privacy:** Load credentials from environment variables, keep secrets out of source control, and account for working-directory-relative paths and local data retention.
- **Reliability and testing:** Validate third-party responses, preserve failed work for retry, update related state atomically, and test with temporary databases before running against persistent data.

## Architecture overview

| Component | Location | Current responsibility |
| --- | --- | --- |
| Configuration | `src/config.py` | Loads `.env` and reads API credentials, database path, and default subreddits. |
| Entry point | `src/main.py` | Initializes components, attempts collection, and processes up to three pending posts in one run. |
| Reddit collector | `src/collectors/reddit_collector.py` | Uses PRAW for top-post listings, searches, and a standalone comment helper. Collection errors propagate to the pipeline. |
| X collector | `src/collectors/x_collector.py` | A stub that logs warnings and returns empty lists; the entry point does not call it. |
| Analyzer | `src/analyzers/claude_analyzer.py` | Sends post title and content to the configured Claude model for sentiment, topics, and a summary. Invalid responses raise errors instead of returning success-shaped fallbacks. |
| Database | `src/database/db_manager.py` | Creates SQLite tables, enables foreign keys, and atomically stores successful analysis with the processed flag. |
| Reports | `src/reporting.py` | Generates a local filterable HTML report or JSON/CSV export from collected posts and their latest analysis. |

The intended flow is:

1. `main.py` loads configuration and creates the SQLite database if needed.
2. It fetches up to five top posts from each of the first two configured subreddits, `programming` and `webdev`, using the requested Reddit time filter.
3. Newly collected posts are inserted with platform-prefixed IDs. Existing IDs are ignored and reported as duplicates rather than refreshed.
4. Up to three rows with `processed = 0` are selected, with no guaranteed ordering. For each, the analyzer makes three separate Claude SDK calls: one each for sentiment, topics, and summary.
5. After valid results are returned, the database inserts the analysis and marks the post processed in one transaction. API, parsing, and database failures are logged; failed posts remain eligible for a later run. A failed subreddit collection or post analysis gives the process a non-zero exit status.

There is no web server, scheduler, digest delivery, or automatic comment storage in this flow. The application exits after one run.

## API integration lessons

### Reddit and PRAW

- PRAW wraps Reddit's API and uses the client ID, client secret, and user agent from configuration. Creating a client does not prove that the credentials or network access work; a request is needed to verify them. Provider access and rate limits are subject to Reddit's current policies.
- The collector converts PRAW objects into dictionaries before storing them. Post IDs are prefixed with `reddit_`, deleted authors become `[deleted]`, and stickied posts are skipped by the listing method after fetching.
- `search_posts` searches a specified subreddit, or all subreddits if none is supplied. The comment helper takes a Reddit submission ID and returns comment dictionaries, but the entry point neither calls it nor saves comments.
- Match parameters to the specific API method. PRAW's `top()` listing accepts `time_filter`; its `hot()` listing does not. The collector uses `top()` because its public method accepts a time filter. Collection errors propagate to the pipeline rather than being presented as empty results.
- There is no application-level retry or backoff policy around collection. Respect provider limits and inspect the logs rather than assuming an empty list means no posts matched.

See the [PRAW listing methods](https://github.com/praw-dev/praw/blob/main/praw/models/listing/mixins/base.py), [listing generator](https://github.com/praw-dev/praw/blob/main/praw/models/listing/generator.py), and [subreddit search](https://github.com/praw-dev/praw/blob/main/praw/models/reddit/subreddit.py) for the argument behavior.

### Claude

- `analyze_full` concatenates a post's title and content and makes three separate SDK calls. This sends that text to Anthropic and can incur usage charges; use small samples and do not send content you are not permitted to share.
- Each prompt asks for JSON. The code parses the response with `json.loads` and checks the expected sentiment, confidence, topics, technologies, and summary fields. These checks do not guarantee that the model's judgments are correct; review results rather than treating sentiment or summaries as facts.
- The default model is configured as `claude-sonnet-5-5` and can be overridden with `ANTHROPIC_MODEL`. Anthropic model availability changes; check its [model documentation](https://platform.claude.com/docs/en/models/overview) and set a currently available model.
- API errors, malformed JSON, and invalid sentiment/topics/summary shapes are not converted into `unknown` or other fallback data. The pipeline logs the failure and leaves that post unprocessed for a later retry. The SDK may retry individual HTTP requests.

## Database design decisions

SQLite provides a local, single-file database without a separate server. `DatabaseManager` creates its parent directory and tables on initialization.

| Table | Contents and role |
| --- | --- |
| `posts` | Text primary key, source/platform, post metadata, timestamps, and a `processed` flag used to find pending work. |
| `comments` | Comment fields and a declared reference to `posts`; there is currently no database method or pipeline step to insert comments. |
| `analysis_results` | Auto-incrementing ID, a declared post reference, analysis type, sentiment, comma-separated topics, summary, and raw analysis. Multiple rows can refer to one post. |

The post ID allows `INSERT OR IGNORE` to avoid duplicate rows on repeated collection. It does not update existing scores or text; `insert_post` returns `False` when a duplicate is ignored. Queries use SQL parameters instead of interpolating values.

Important prototype tradeoffs:

- Connections enable `PRAGMA foreign_keys = ON`, so declared relationships are enforced.
- Analysis insertion and the processed-state update occur in one transaction. If either fails, neither change is committed.
- Topics remain stored as a comma-separated string for convenient reading; `raw_analysis` is serialized as JSON. There is no schema migration system.
- Reddit creation times are converted to naive local timestamps, while SQLite's default `collected_at` and analysis `created_at` timestamps use UTC. Compare them carefully.
- The database can contain authors, post text, and analysis. Keep the `.db` file and backups private; `.gitignore` excludes database files but does not protect copies stored elsewhere.

## Local deployment guide

The supported deployment described here is a local, manually started process. There is no container, cloud deployment configuration, or scheduler in this repository. The draft technical design discusses a possible hosted architecture, not steps that can be run today.

From the repository root, create a virtual environment using Python 3.10 or later with SQLite available:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

On macOS or Linux, activate it with `source venv/bin/activate` instead. Install the dependencies:

```text
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` (`Copy-Item .env.example .env` on Windows, or `cp .env.example .env` on macOS/Linux). Add `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, and a descriptive `REDDIT_USER_AGENT` for collection. Set `ANTHROPIC_API_KEY` before attempting analysis. The existing environment takes precedence over `.env`; do not commit or share credentials. X credentials are unused by the current entry point.

Leave `DB_PATH=./data/social_listener.db` for the default location, or set it to an absolute path for a consistent location across working directories. Relative paths resolve against the directory from which Python is started, not the location of `.env`.

Use the search example below to try collection independently. Run `python -m src.main` from the repository root to collect and analyze posts. Failed API requests or invalid model output are logged, and the affected posts remain unprocessed. Back up any existing database before experimenting.

Generate a local filterable HTML report, or choose `csv` or `json` to export:

```text
python -m src.reporting --format html --days 30 --output report.html
```

The report includes sentiment counts and daily collection volume. Search, platform, and sentiment filters run locally in the generated HTML file.

### Try Reddit search

With the virtual environment active and Reddit credentials configured, start `python` from the repository root and enter:

```python
import sys
sys.path.insert(0, "src")

from config import get_config
from collectors.reddit_collector import RedditCollector
from database.db_manager import DatabaseManager

config = get_config()
collector = RedditCollector(
    config.REDDIT_CLIENT_ID, config.REDDIT_CLIENT_SECRET, config.REDDIT_USER_AGENT
)
db = DatabaseManager(config.DB_PATH)
posts = collector.search_posts("python", subreddit="python", limit=5)
print(f"Returned {len(posts)} posts")
for post in posts:
    if not db.insert_post(post):
        print(f"Could not store {post['id']}; check the logs")
```

This uses Reddit but does not call Claude. Check logs if the result is empty; duplicates may already exist in the database. Exit the Python shell when finished.

### Inspect the database

From the repository root, start `python` and use the following for the default `DB_PATH`. If you configured another path, use that path instead. The existence check avoids accidentally creating an empty database during inspection.

```python
import sqlite3
from pathlib import Path

path = Path("data") / "social_listener.db"
if not path.is_file():
    raise FileNotFoundError(path)

connection = sqlite3.connect(path)
for row in connection.execute(
    "SELECT p.id, p.processed, a.sentiment, a.summary "
    "FROM posts AS p LEFT JOIN analysis_results AS a ON p.id = a.post_id "
    "LIMIT 10"
):
    print(row)
connection.close()
```

An unprocessed post has `processed = 0`. A processed flag or an analysis row alone does not establish that the Claude calls succeeded; inspect the logs and results. For a local backup, stop the application first and copy the configured database file to a private location. Preserve it when moving the application: without persistent storage, the next run starts with a new database.

## Troubleshooting

| Symptom | Cause and next step |
| --- | --- |
| `pip install -r requirements.txt` fails | Use Python 3.10 or later, activate the intended virtual environment, and install with the same `python -m pip` used to run the application. SQLite is part of Python's standard library and is not installed from pip. |
| `ModuleNotFoundError` | Activate the intended virtual environment, install with `python -m pip install -r requirements.txt`, and run commands from the repository root. |
| Reddit collection fails | Check the exception in the logs, credentials, user agent, network access, and Reddit's access/rate limits. |
| Claude logs model-not-found errors or invalid response errors | Check that `ANTHROPIC_MODEL` names a currently available model, and verify credentials, network access, provider limits, and usage. Failed posts stay unprocessed. |
| The database appears empty or is in an unexpected place | Run from the repository root, check `DB_PATH` and its working-directory-relative resolution, and inspect collection errors. Repeated post IDs are ignored rather than updated. |
| X results, comments, or an email digest are missing | X is a stub; comments are not stored by the pipeline; email digest delivery is not implemented. Use `python -m src.reporting` for local HTML/CSV/JSON reporting. |

There is no built-in requeue command for failed analyses. Back up the database before any manual edits; reprocessing can create additional analysis rows and incur further API charges.

The tests use mocks and temporary SQLite databases and do not call external APIs: `python -m unittest discover -s tests -v`.

## Future enhancements

- Add bounded application-level retries and monitoring; test against the configured Reddit and Claude accounts.
- Add explicit failure states and a schema migration system; store topics in a structured format rather than comma-separated text.
- Implement X collection, comment persistence, scheduling, and digest delivery if those features remain desired.
- Add rate-limit and cost monitoring, retention controls, and an intentional hosted deployment with persistent storage and secure secrets.