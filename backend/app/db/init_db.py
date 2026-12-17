"""Development helpers to create/drop the schema.

Alembic is the source of truth for real databases; these helpers are used by
tests and by the optional local bootstrap path.
"""

from __future__ import annotations

from app.db.base import Base
from app.db.session import engine

# Importing the package registers every model on Base.metadata.
import app.models  # noqa: F401,E402


def create_all() -> None:
    Base.metadata.create_all(bind=engine)


def drop_all() -> None:
    Base.metadata.drop_all(bind=engine)
