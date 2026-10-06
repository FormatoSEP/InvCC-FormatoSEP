"""Ground-truth serialization for generated corpora."""

from __future__ import annotations

import csv
from pathlib import Path

from mutations import ERROR_NUMERIC_IDS


CSV_FIELDS = (
    "document_id",
    "violates_page_size",
    "violates_margin",
    "violates_line_spacing",
    "violates_page_numbering",
    "violates_structure",
    "violation_ids",
    "violation_numeric_ids",
)


def row_from_metadata(metadata: dict) -> dict:
    """Convert one thesis specification into a ground-truth CSV row."""
    violation_id = metadata["violation_id"] or ""
    group = violation_id.partition(".")[0]
    return {
        "document_id": metadata["id"],
        "violates_page_size": int(group == "page_size"),
        "violates_margin": int(group == "margin"),
        "violates_line_spacing": int(group == "line_spacing"),
        "violates_page_numbering": int(group == "numbering"),
        "violates_structure": int(group == "structure"),
        "violation_ids": violation_id,
        "violation_numeric_ids": (
            ERROR_NUMERIC_IDS[violation_id] if violation_id else ""
        ),
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    """Write all ground-truth rows using the stable public column order."""
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
