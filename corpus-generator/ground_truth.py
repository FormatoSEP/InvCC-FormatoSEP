"""Ground-truth serialization for generated corpora."""

from __future__ import annotations

from pathlib import Path

import yaml

from mutations import ERROR_NUMERIC_IDS


def record_from_metadata(metadata: dict) -> dict:
    """Convert one thesis specification into a ground-truth record."""
    violation_id = metadata["violation_id"]
    return {
        "document_id": metadata["id"],
        "errors": [
            {"id": violation_id, "numeric_id": ERROR_NUMERIC_IDS[violation_id]}
        ] if violation_id else [],
    }


def write_yaml(path: Path, records: list[dict]) -> None:
    """Write an ordered YAML list, preserving ground-truth fields and values."""
    with path.open("w", encoding="utf-8") as stream:
        yaml.safe_dump(records, stream, allow_unicode=True, sort_keys=False)
