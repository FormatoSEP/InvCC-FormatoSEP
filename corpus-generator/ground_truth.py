"""Separate applied mutations from observable errors using source and render traces."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

from page_annotations import observable_margin_pages, observable_spacing_pages, rendered_lines


class GroundTruthDumper(yaml.SafeDumper):
    """Keep page lists inline without changing the rest of the YAML layout."""

    def represent_mapping(self, tag, mapping, flow_style=None):
        """Use flow style only for sequences stored under the pages key."""

        node = super().represent_mapping(tag, mapping, flow_style)
        for key, value in node.value:
            if key.value == "pages" and isinstance(value, yaml.SequenceNode):
                value.flow_style = True
        return node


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


def record_from_metadata(metadata: dict, build_dir: Path, pdf_path: Path, rules: dict) -> dict:
    """Annotate expected errors independently of the verifier's findings."""
    expected_paragraphs = sum(
        item["type"] == "paragraph"
        for chapter in metadata["chapters"] if chapter["role"] in metadata["structure"]["body"]
        for section in chapter["sections"] for item in section["items"]
    )
    page_kinds, paragraph_pages = read_page_trace(build_dir, expected_paragraphs)
    document_pages = {page for page, kind in page_kinds.items() if kind != "appendix"}
    rendered = rendered_lines(pdf_path, metadata) if any(
        identifier.startswith(("margin.", "line_spacing."))
        for identifier in metadata["violation_ids"]
    ) else {}

    errors = []
    for violation_id in metadata["violation_ids"]:
        group = violation_id.partition(".")[0]
        error = {"id": violation_id}
        if group == "structure":
            error["scope"] = "document"
        else:
            if group in {"page_size", "margin"}:
                pages = document_pages
            elif group == "line_spacing":
                pages = {page for page in paragraph_pages if page_kinds[page] != "appendix"}
            elif group == "numbering":
                kind = {"title": "title", "preliminary": "preliminary", "main": "main"}[violation_id.split(".")[1]]
                pages = {page for page, page_kind in page_kinds.items() if page_kind == kind}
            else:
                raise ValueError(f"Unsupported mutation category: {group}")
            if not pages:
                raise ValueError(f"Mutation {violation_id} has no affected pages")
            if violation_id in {"margin.top.too_large", "margin.bottom.too_large"}:
                # Maximum vertical margins describe the inferred document frame,
                # not every short page or chapter opening individually.
                error["scope"] = "document"
            else:
                if group == "margin":
                    pages = observable_margin_pages(violation_id, pages, rendered, rules)
                elif group == "line_spacing":
                    pages = observable_spacing_pages(pages, rendered, rules)
                if not pages:
                    raise ValueError(f"Mutation {violation_id} has no observable pages")
                if pages == document_pages:
                    error["scope"] = "document"
                else:
                    error.update(scope="page", pages=sorted(pages))
        errors.append(error)
    return {"document_id": metadata["id"], "errors": errors}


def write_yaml(path: Path, records: list[dict]) -> None:
    """Write ground truth with sorted, inline physical-page lists."""
    with path.open("w", encoding="utf-8") as stream:
        yaml.dump(records, stream, Dumper=GroundTruthDumper, allow_unicode=True,
                  sort_keys=False, width=float("inf"))
