"""Loads and validates the golden dataset."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Item:
    id: str
    category: str
    difficulty: str
    question: str
    context: str
    reference: str
    keywords: list[str]               # each entry = one required fact; "a|b" means a OR b
    max_words: int | None = None      # optional instruction-following limit
    extra: dict = field(default_factory=dict)


def load_dataset(path: Path | str) -> list[Item]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    items, seen = [], set()
    for r in raw:
        for k in ("id", "category", "question", "context", "reference", "keywords"):
            if k not in r:
                raise ValueError(f"golden dataset item {r.get('id')} is missing '{k}'")
        if r["id"] in seen:
            raise ValueError(f"duplicate id {r['id']}")
        seen.add(r["id"])
        items.append(Item(
            id=r["id"], category=r["category"], difficulty=r.get("difficulty", "medium"),
            question=r["question"], context=r["context"], reference=r["reference"],
            keywords=list(r["keywords"]), max_words=r.get("max_words"),
        ))
    return items


def select(items: list[Item], categories: list[str] | None = None, limit: int | None = None) -> list[Item]:
    out = [i for i in items if not categories or i.category in categories]
    return out[:limit] if limit else out
