"""Ground-truth serialization for generated corpora."""

from __future__ import annotations

import csv
from pathlib import Path


CSV_FIELDS = (
    "document_id",
    "violates_margin",
    "violates_page_numbering",
    "violates_structure",
    "violation_ids",
)


def row_from_metadata(metadata: dict) -> dict:
    """Convert one thesis specification into a ground-truth CSV row."""
    labels = metadata["labels"]
    violation_ids = ";".join(item["id"] for item in metadata["mutations"])
    return {
        "document_id": metadata["id"],
        "violates_margin": labels["margin"],
        "violates_page_numbering": labels["page_numbering"],
        "violates_structure": labels["structure"],
        "violation_ids": violation_ids,
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    """Write all ground-truth rows using the stable public column order."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
