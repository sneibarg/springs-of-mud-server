"""Read selected JSON snapshots for gameplay fixtures without importing CLI code."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence


@dataclass(frozen=True)
class CollectionSnapshot:
    name: str
    path: Path
    documents: list[Any]


def load_collections(collections_dir: Path, selected: Sequence[str]) -> dict[str, CollectionSnapshot]:
    wanted = {name.lower() for name in selected}
    snapshots = {}
    for path in sorted(collections_dir.glob("SOMDB.*.json")):
        name = path.name[len("SOMDB."):-len(".json")].lower()
        if name not in wanted:
            continue
        with path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        documents = payload if isinstance(payload, list) else [payload]
        snapshots[name] = CollectionSnapshot(name, path, documents)
    missing = sorted(wanted - snapshots.keys())
    if missing:
        raise ValueError(f"Missing collection snapshot(s): {', '.join(missing)}")
    return snapshots
