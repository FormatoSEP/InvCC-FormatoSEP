import re
from dataclasses import dataclass
from typing import Any

from models import Document, OutlineEntry


@dataclass
class BoundaryResult:
    status: str
    page_number: int | None
    matching_entries: list[OutlineEntry]
    message: str


def detect_main_content_start(
    document: Document, rule: dict[str, Any]
) -> BoundaryResult:
    patterns = [
        re.compile(pattern, re.IGNORECASE)
        for pattern in rule["main_content_markers"]
    ]
    matches = [
        entry
        for entry in document.outline
        if any(pattern.fullmatch(entry.title.strip()) for pattern in patterns)
    ]
    page_numbers = sorted({entry.page_number for entry in matches})

    if not page_numbers:
        return BoundaryResult(
            status="undetermined",
            page_number=None,
            matching_entries=[],
            message="No PDF bookmark identifies the start of the main content",
        )

    if len(page_numbers) > 1:
        details = ", ".join(
            f"{entry.title!r} on page {entry.page_number}"
            for entry in matches
        )
        return BoundaryResult(
            status="conflict",
            page_number=None,
            matching_entries=matches,
            message=f"Main-content bookmarks point to different pages: {details}",
        )

    page_number = page_numbers[0]
    titles = ", ".join(repr(entry.title) for entry in matches)
    return BoundaryResult(
        status="detected",
        page_number=page_number,
        matching_entries=matches,
        message=(
            f"Main content begins on physical page {page_number}, "
            f"identified by bookmark {titles}"
        ),
    )
