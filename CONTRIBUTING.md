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
