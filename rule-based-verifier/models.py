from dataclasses import dataclass, field


@dataclass
class TextLine:
    text: str
    bounding_box: tuple[float, float, float, float]
    font_size: float | None = None
    baseline_y: float | None = None


@dataclass
class TextBlock:
    text: str
    bounding_box: tuple[float, float, float, float]
    lines: list[TextLine]


@dataclass
class Page:
    number: int
    width: float
    height: float
    text_blocks: list[TextBlock]
    is_blank: bool = False


@dataclass
class OutlineEntry:
    level: int
    title: str
    page_number: int


@dataclass
class PageLabel:
    start_page: int
    style: str
    first_page_number: int
    prefix: str


@dataclass
class Document:
    pages: list[Page]
    outline: list[OutlineEntry] = field(default_factory=list)
    page_labels: list[PageLabel] = field(default_factory=list)


@dataclass
class Violation:
    page_number: int | None
    rule: str
    message: str


@dataclass
class VerificationResult:
    violations: list[Violation]

    @property
    def passed(self) -> bool:
        return not self.violations
