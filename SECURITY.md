# Security

Memory v2.0 stores conversation history and durable facts. Treat the database
as sensitive data.

## Defaults

- Docker publishes the API on `127.0.0.1` only.
- Without `MEMORY_API_TOKEN`, protected routes are open to local callers.
- Set `MEMORY_API_TOKEN` before exposing the API to a LAN or the internet.
- Do not commit `.env`, tokens, databases or backups.

## Secrets

Connectors redact common key/token/password patterns before archiving, but this
is best-effort. Do not paste real credentials into conversations if you can
avoid it.

## Reporting

Please report vulnerabilities privately to the project maintainers. Do not open
a public issue with exploit details or real user data.
