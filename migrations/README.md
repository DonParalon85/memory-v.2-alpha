# Migrations

`schema.sql` is the baseline schema for a fresh Memory v2 database. It includes
tables, indexes, FTS5 virtual tables and triggers.

For now, apply it once when creating a new database. A proper migration history
(Alembic) is on the roadmap; do not hand-edit production schemas without a
reviewed migration and a backup.
