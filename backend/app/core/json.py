"""Convert common Python values into JSON-serialisable structures.

SQLite JSON columns and LangGraph checkpoints are happy with plain dicts,
lists, strings, numbers and booleans. Agent proposals may contain ``Decimal``
or date values, so normalise them before persisting snapshots.
"""

from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal
from enum import Enum
from typing import Any


def to_jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {str(key): to_jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [to_jsonable(item) for item in value]
    return value
