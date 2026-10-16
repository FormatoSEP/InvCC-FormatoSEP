"""Locate the deterministic boundary between preliminary and main pages."""

import re
from dataclasses import dataclass
from typing import Any

from models import Document, OutlineEntry


@dataclass
class BoundaryResult:
    """The detected main-content boundary and supporting PDF metadata."""

    status: str
    page_number: int | None
    sources: list[str]
    matching_entries: list[OutlineEntry]
    message: str


def find_bookmark_candidates(
    document: Document, patterns: list[re.Pattern[str]]
) -> list[OutlineEntry]:
    """Return outline entries whose titles mark the main content."""

    return [
        entry
        for entry in document.outline
        if any(pattern.fullmatch(entry.title.strip()) for pattern in patterns)
    ]


def find_page_label_candidates(document: Document) -> list[int]:
    """Return pages where an Arabic page-label range begins at one."""

    candidates: list[int] = []
    labels = sorted(document.page_labels, key=lambda label: label.start_page)

    for previous, current in zip(labels, labels[1:]):
        changes_from_roman = previous.style in {"r", "R"} or (
            not previous.style and bool(re.fullmatch(r"[ivxlcdm]+", previous.prefix, re.I))
        )
        restarts_in_arabic = (
            current.style == "D" and current.first_page_number == 1
        )
        if changes_from_roman and restarts_in_arabic:
            candidates.append(current.start_page)

    return candidates


def detect_main_content_start(
    document: Document, rule: dict[str, Any]
) -> BoundaryResult:
    """Reconcile bookmark and page-label evidence for the body start."""

    patterns = [
        re.compile(pattern, re.IGNORECASE)
        for pattern in rule["main_content_markers"]
    ]
    bookmark_matches = find_bookmark_candidates(document, patterns)
    bookmark_pages = sorted(
        {entry.page_number for entry in bookmark_matches}
    )
    page_label_pages = sorted(set(find_page_label_candidates(document)))

    if len(bookmark_pages) > 1:
        details = ", ".join(
            f"{entry.title!r} en la página {entry.page_number}"
            for entry in bookmark_matches
        )
        return BoundaryResult(
            status="conflict",
            page_number=None,
            sources=["bookmarks"],
            matching_entries=bookmark_matches,
            message=f"Los marcadores del inicio del cuerpo apuntan a páginas diferentes: {details}",
        )

    if len(page_label_pages) > 1:
        pages = ", ".join(str(page) for page in page_label_pages)
        return BoundaryResult(
            status="conflict",
            page_number=None,
            sources=["page_labels"],
            matching_entries=bookmark_matches,
            message=f"Las etiquetas de página contienen varias transiciones de números romanos a arábigos: {pages}",
        )

    detected_pages = set(bookmark_pages + page_label_pages)
    sources = []
    if bookmark_pages:
        sources.append("bookmarks")
    if page_label_pages:
        sources.append("page_labels")

    if not detected_pages:
        return BoundaryResult(
            status="undetermined",
            page_number=None,
            sources=[],
            matching_entries=[],
            message=(
                "Ni los marcadores ni las etiquetas de página del PDF permiten identificar "
                "el inicio del cuerpo del trabajo"
            ),
        )

    if len(detected_pages) > 1:
        return BoundaryResult(
            status="conflict",
            page_number=None,
            sources=sources,
            matching_entries=bookmark_matches,
            message=(
                f"Los marcadores indican la página {bookmark_pages[0]}, pero las "
                f"etiquetas de página indican la página {page_label_pages[0]}"
            ),
        )

    page_number = detected_pages.pop()
    return BoundaryResult(
        status="detected",
        page_number=page_number,
        sources=sources,
        matching_entries=bookmark_matches,
        message=(
            f"El cuerpo del trabajo comienza en la página física {page_number}, "
            f"identificada mediante {', '.join(sources)}"
        ),
    )
