"""SQLite checkpointer factory for LangGraph.

Checkpoints live in their own SQLite file (``CHECKPOINT_DB_PATH``) so the
application database schema stays independent. Each graph invocation opens a
short-lived connection; the file itself persists across process restarts.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver

from app.core.config import get_settings


def checkpoint_path() -> Path:
    return get_settings().resolved_checkpoint_db_path


@contextmanager
def sqlite_checkpointer(path: str | Path | None = None) -> Iterator[SqliteSaver]:
    target = Path(path) if path is not None else checkpoint_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(target), check_same_thread=False)
    try:
        saver = SqliteSaver(connection)
        saver.setup()
        yield saver
    finally:
        connection.close()
