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
            f"{entry.title!r} on page {entry.page_number}"
            for entry in bookmark_matches
        )
        return BoundaryResult(
            status="conflict",
            page_number=None,
            sources=["bookmarks"],
            matching_entries=bookmark_matches,
            message=f"Main-content bookmarks point to different pages: {details}",
        )

    if len(page_label_pages) > 1:
        pages = ", ".join(str(page) for page in page_label_pages)
        return BoundaryResult(
            status="conflict",
            page_number=None,
            sources=["page_labels"],
            matching_entries=bookmark_matches,
            message=f"Page labels contain multiple Roman-to-Arabic transitions: {pages}",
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
                "Neither PDF bookmarks nor page labels identify the start "
                "of the main content"
            ),
        )

    if len(detected_pages) > 1:
        return BoundaryResult(
            status="conflict",
            page_number=None,
            sources=sources,
            matching_entries=bookmark_matches,
            message=(
                f"Bookmarks indicate page {bookmark_pages[0]}, but page "
                f"labels indicate page {page_label_pages[0]}"
            ),
        )

    page_number = detected_pages.pop()
    return BoundaryResult(
        status="detected",
        page_number=page_number,
        sources=sources,
        matching_entries=bookmark_matches,
        message=(
            f"Main content begins on physical page {page_number}, "
            f"identified by {', '.join(sources)}"
        ),
    )
