from __future__ import annotations
import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parent.parent


def load_json(path: Path):
    return json.loads(path.read_text(encoding='utf-8'))


def normalize_text(text: str) -> str:
    text = (text or '').lower().replace('ё', 'е')
    text = re.sub(r'[^\w\s\-]+', ' ', text, flags=re.UNICODE)
    text = re.sub(r'\s+', ' ', text).strip()
    return text


def squeeze_repeats(text: str) -> str:
    text = normalize_text(text)
    return re.sub(r'(.){1,}', r'', text)


def fuzzy_ratio(a: str, b: str) -> float:
    return SequenceMatcher(None, normalize_text(a), normalize_text(b)).ratio()


def uniq_keep_order(items: Iterable[str]) -> list[str]:
    result = []
    for item in items:
        if item not in result:
            result.append(item)
    return result
