"""Ground-truth serialization for generated corpora."""

from __future__ import annotations

from pathlib import Path

import yaml


def record_from_metadata(metadata: dict) -> dict:
    """Convert one thesis specification into a ground-truth record."""
    return {
        "document_id": metadata["id"],
        "errors": list(metadata["violation_ids"]),
    }


def write_yaml(path: Path, records: list[dict]) -> None:
    """Write an ordered YAML list, preserving ground-truth fields and values."""
    with path.open("w", encoding="utf-8") as stream:
        yaml.safe_dump(records, stream, allow_unicode=True, sort_keys=False)
