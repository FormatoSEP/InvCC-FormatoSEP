"""Data objects shared by PDF extraction and verification."""

from dataclasses import dataclass, field


@dataclass
class TextLine:
    """A line of extracted text and its position and typography."""

    text: str
    bounding_box: tuple[float, float, float, float]
    font_size: float | None = None
    baseline_y: float | None = None
    font_names: tuple[str, ...] = ()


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
    logical_label: str | None = None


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
    violation_id: str | None = None


@dataclass
class VerificationResult:
    """Confirmed violations and inconclusive checks for one document."""

    violations: list[Violation]
    uncertainties: list[Violation] = field(default_factory=list)

    @property
    def decision(self) -> str:
        """Give confirmed failures priority while retaining uncertainty."""

        if self.violations:
            return "FAIL"
        return "UNCERTAIN" if self.uncertainties else "PASS"

    @property
    def passed(self) -> bool:
        """Return whether verification completed without findings."""

        return self.decision == "PASS"
