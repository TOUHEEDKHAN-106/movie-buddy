"""Shared catalog for the health endpoint and recommendation engine."""

import json
from functools import lru_cache
from pathlib import Path

from src.config import CATALOG_PATH


@lru_cache(maxsize=1)
def load_catalog(path: Path = CATALOG_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
