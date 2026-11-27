# Contributing

Thanks for taking a look at Memory v2.0.

## Ground rules

- Keep the data local-first. No telemetry, no cloud dependency by default.
- Never commit `.env`, tokens, databases, backups or personal conversation data.
- Discuss large changes in an issue before opening a big pull request.
- Keep the scope small: this project is a memory server, not a general chat UI.

## Development

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r api/requirements.txt
MEMORY_DB="$PWD/data/memory_v2.db" uvicorn app_v2:app --app-dir api --port 8002
```

The API docs are at `http://127.0.0.1:8002/docs`.

## Pull requests

- One focused change per pull request.
- Describe the problem, the change and how you verified it.
- Add or update tests when behavior changes.
- Do not include generated databases or secrets in the diff.

## Security

Do not report security issues in public issues. See `SECURITY.md`.

## Checks before a pull request

```sh
python -m pytest tests/ -q        # if pytest is installed
bash scripts/ci_integration.sh    # MCP integration checks
python scripts/build_extension.py # extension packages still build
```

## Style

- Python 3.12, standard library first; no new heavy dependency without a reason.
- Schema changes stay backwards compatible and are documented in
  `migrations/SCHEMA.md`.
- User-facing strings in the web UI are localised (RU/EN).
- Commit messages: imperative one-line summary, details in the body.

## Reporting a bug

Include the OS and Python version, install method (installer / docker / venv),
steps to reproduce, expected and actual result, and the relevant part of `logs/`
or `/diagnostics`. Redact personal data before posting.

## Language

Issues and pull requests are welcome in English or Russian.
