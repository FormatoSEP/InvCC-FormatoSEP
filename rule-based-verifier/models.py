from dataclasses import dataclass


@dataclass
class TextBlock:
    text: str
    bounding_box: tuple[float, float, float, float]


@dataclass
class Page:
    number: int
    width: float
    height: float
    text_blocks: list[TextBlock]


@dataclass
class Document:
    pages: list[Page]

