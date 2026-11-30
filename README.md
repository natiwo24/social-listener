# Social Listener

Social Listener is a learning project for collecting developer conversations from Reddit, storing them in SQLite, and analyzing post text with the Claude API.

## Current status

This repository contains a single-run Python prototype, not a deployed service. Reddit search and SQLite storage are implemented; X/Twitter collection, scheduling, dashboards, and email digests are not.

The local pipeline collects top Reddit posts, analyzes pending posts, and stores successful results in SQLite. Reddit collection and Claude analysis require API credentials. Failed collection or analysis is reported; posts are marked processed only when both the analysis and its database update succeed. X collection remains a stub.

## Local setup

Use Python 3.10 or later, with SQLite available in the Python installation. From the repository root, create and activate a virtual environment:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

On macOS or Linux, activate it with `source venv/bin/activate` instead.

Install the project dependencies:

```powershell
python -m pip install -r requirements.txt
```

Copy `.env.example` to `.env` (`Copy-Item .env.example .env` on Windows, or `cp .env.example .env` on macOS/Linux). Set `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET`, and a descriptive `REDDIT_USER_AGENT` for Reddit. Set `ANTHROPIC_API_KEY` before attempting analysis. Keep `.env` private; the repository ignores it. The X credentials are unused by the current entry point.

The default database is `data/social_listener.db`, relative to the working directory. Running from a different directory changes that location unless `DB_PATH` is set to an absolute path.

The [guide](docs/LEARNING_GUIDE.md#try-reddit-search) shows how to collect and inspect posts using the Reddit search method.

Run the pipeline from the repository root:

```powershell
python -m src.main
```

Use the same module command on macOS and Linux.

The configured Claude model defaults to `claude-sonnet-5-5`; override it with `ANTHROPIC_MODEL` if needed. The pipeline processes at most five posts from each of the first two configured subreddits and analyzes at most three pending posts per run.

Generate a local HTML dashboard for the most recent 30 days:

```powershell
python -m src.reporting --format html --days 30 --output report.html
```

Use `--format csv` or `--format json` to export the same date-filtered records instead. The report is local and contains collected post text and model-generated analysis; protect exports accordingly.

## Documentation

- [Learning and operations guide](docs/LEARNING_GUIDE.md): architecture, API integration, database design, local deployment, troubleshooting, and future work.
- [Technical design](docs/TECHNICAL_DESIGN.md), [analysis design](docs/ANALYSIS_DESIGN.md), and [digest design](docs/DIGEST_DESIGN.md): drafts describing proposed capabilities, not the current deployment.

## Tests

The automated tests use mocks and temporary SQLite databases; they do not call external APIs:

```text
python -m unittest discover -s tests -v
```

## References

- [PRAW documentation](https://praw.readthedocs.io/)
- [Claude API documentation](https://platform.claude.com/docs/)
- [SQLite documentation](https://www.sqlite.org/docs.html)
