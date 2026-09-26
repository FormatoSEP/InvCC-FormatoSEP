from dataclasses import dataclass


@dataclass
class TextLine:
    text: str
    bounding_box: tuple[float, float, float, float]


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


@dataclass
class Document:
    pages: list[Page]


@dataclass
class Violation:
    page_number: int
    rule: str
    message: str


@dataclass
class VerificationResult:
    violations: list[Violation]

    @property
    def passed(self) -> bool:
        return not self.violations
