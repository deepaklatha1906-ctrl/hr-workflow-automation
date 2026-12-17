# Alembic migrations

Run from the `backend/` directory:

```bash
alembic upgrade head
alembic downgrade -1
alembic revision --autogenerate -m "describe change"
```

The database URL is read from `.env` via `app.core.config`; `alembic.ini` is
only a fallback. SQLite batch mode is enabled for future column changes.
