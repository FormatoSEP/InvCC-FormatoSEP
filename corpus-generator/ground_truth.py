"""Ground-truth serialization for generated corpora."""

from __future__ import annotations

import csv
import json
from pathlib import Path


SCHEMA_VERSION = 1
CSV_FIELDS = (
    "document_id",
    "pdf_path",
    "has_any_violation",
    "violates_margin",
    "violates_page_numbering",
    "mutation_ids",
    "compile_status",
)


def row_from_metadata(metadata: dict) -> dict:
    labels = metadata["labels"]
    mutation_ids = ";".join(item["id"] for item in metadata["mutations"])
    return {
        "document_id": metadata["id"],
        "pdf_path": f"{metadata['id']}/thesis.pdf",
        "has_any_violation": int(any(labels.values())),
        "violates_margin": labels["margin"],
        "violates_page_numbering": labels["page_numbering"],
        "mutation_ids": mutation_ids,
        "compile_status": metadata["compile"]["status"],
    }


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def write_details(path: Path, documents: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as stream:
        for metadata in documents:
            for mutation in metadata["mutations"]:
                record = {
                    "document_id": metadata["id"],
                    "mutation_seed": metadata["mutation_seed"],
                    **mutation,
                }
                stream.write(
                    json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
                )
