from __future__ import annotations
from pathlib import Path
from core.utils import load_json

BASE = Path(__file__).resolve().parent
SCHEMA = load_json(BASE / 'schema_catalog.json')
KNOWLEDGE = load_json(BASE / 'knowledge_pack.json')
CITY_CATALOG = load_json(BASE / 'city_catalog.json')
