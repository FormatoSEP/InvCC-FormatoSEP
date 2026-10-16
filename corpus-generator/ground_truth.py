"""Locate applied mutations using LaTeX's final physical-page trace."""

from __future__ import annotations

import re
from pathlib import Path

import yaml


def read_page_trace(build_dir: Path, expected_paragraphs: int) -> tuple[dict[int, str], set[int]]:
    """Read shipout kinds and paragraph spans from the completed LaTeX build."""
    page_kinds = {}
    for line in (build_dir / "thesis.gt").read_text(encoding="utf-8").splitlines():
        number, kind = line.split("|", 1)
        page = int(number)
        kind = kind.strip()
        if page != len(page_kinds) + 1 or kind not in {"title", "preliminary", "main", "appendix"}:
            raise ValueError(f"Invalid physical-page trace: {line!r}")
        page_kinds[page] = kind
    if not page_kinds:
        raise ValueError("The compilation produced no physical-page trace")

    labels = {}
    pattern = re.compile(
        r"\\zref@newlabel\{gt:prose:(\d+):(start|end)\}"
        r"\{[^\n]*?\\abspage\{(\d+)\}"
    )
    for identifier, edge, page in pattern.findall((build_dir / "thesis.aux").read_text(encoding="utf-8")):
        labels.setdefault(int(identifier), {})[edge] = int(page)
    if set(labels) != set(range(1, expected_paragraphs + 1)):
        raise ValueError("The compilation produced incomplete paragraph page markers")
    paragraph_pages = set()
    for identifier, edges in labels.items():
        if set(edges) != {"start", "end"} or not 1 <= edges["start"] <= edges["end"] <= len(page_kinds):
            raise ValueError(f"Invalid page markers for paragraph {identifier}")
        paragraph_pages.update(range(edges["start"], edges["end"] + 1))
    return page_kinds, paragraph_pages


def record_from_metadata(metadata: dict, build_dir: Path) -> dict:
    """Annotate mutations with their applied pages, not verifier detections."""
    expected_paragraphs = sum(
        item["type"] == "paragraph"
        for chapter in metadata["chapters"] if chapter["role"] in metadata["structure"]["body"]
        for section in chapter["sections"] for item in section["items"]
    )
    page_kinds, paragraph_pages = read_page_trace(build_dir, expected_paragraphs)

    errors = []
    violation_id = metadata["violation_id"]
    if violation_id:
        group = violation_id.partition(".")[0]
        error = {"id": violation_id}
        if group == "structure":
            error["scope"] = "document"
        else:
            if group in {"page_size", "margin"}:
                pages = {page for page, kind in page_kinds.items() if kind != "appendix"}
            elif group == "line_spacing":
                pages = {page for page in paragraph_pages if page_kinds[page] != "appendix"}
            elif group == "numbering":
                kind = {"title": "title", "preliminary": "preliminary", "main": "main"}[violation_id.split(".")[1]]
                pages = {page for page, page_kind in page_kinds.items() if page_kind == kind}
            else:
                raise ValueError(f"Unsupported mutation category: {group}")
            if not pages:
                raise ValueError(f"Mutation {violation_id} has no affected pages")
            error.update(scope="page", pages=sorted(pages))
        errors.append(error)
    return {"document_id": metadata["id"], "errors": errors}


def write_yaml(path: Path, records: list[dict]) -> None:
    """Write ground truth in generation order with sorted physical-page lists."""
    with path.open("w", encoding="utf-8") as stream:
        yaml.safe_dump(records, stream, allow_unicode=True, sort_keys=False)
