"""Data objects shared by PDF extraction and verification."""

from dataclasses import dataclass, field


@dataclass
class TextLine:
    """A line of extracted text and its position and typography."""

    text: str
    bounding_box: tuple[float, float, float, float]
    font_size: float | None = None
    baseline_y: float | None = None


@dataclass
class TextBlock:
    """A PyMuPDF text block represented as text and individual lines."""

    text: str
    bounding_box: tuple[float, float, float, float]
    lines: list[TextLine]


@dataclass
class Page:
    """The extracted properties and text content of one PDF page."""

    number: int
    width: float
    height: float
    text_blocks: list[TextBlock]
    is_blank: bool = False


@dataclass
class OutlineEntry:
    """A bookmark from the PDF outline."""

    level: int
    title: str
    page_number: int


@dataclass
class PageLabel:
    """A PDF page-label range and its numbering style."""

    start_page: int
    style: str
    first_page_number: int
    prefix: str


@dataclass
class Document:
    """An extracted PDF with pages, bookmarks, and page labels."""

    pages: list[Page]
    outline: list[OutlineEntry] = field(default_factory=list)
    page_labels: list[PageLabel] = field(default_factory=list)


@dataclass
class Violation:
    """One deterministic rule failure, optionally tied to a page."""

    page_number: int | None
    rule: str
    message: str


@dataclass
class VerificationResult:
    """The violations produced while checking a document."""

    violations: list[Violation]

    @property
    def passed(self) -> bool:
        """Return whether the verification found no violations."""

        return not self.violations
