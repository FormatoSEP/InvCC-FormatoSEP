"""Explicit text geometry and a small thesis for independent verifier tests."""

from pathlib import Path

import pymupdf

from models import Document, OutlineEntry, Page, PageLabel, TextBlock, TextLine
from rules_reader import load_rules

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CM = 72 / 2.54


def write_pdf(path: Path, sizes: tuple = ((612, 792),), text: str = "Texto de prueba.") -> None:
    """Create a temporary PDF with known dimensions, without the corpus generator."""

    with pymupdf.open() as pdf:
        for width, height in sizes:
            page = pdf.new_page(width=width, height=height)
            if text:
                page.insert_text((100, 100), text, fontsize=12)
        pdf.save(path)


def rules(profile: str = "sep-regulation") -> dict:
    """Return a fresh copy of a real profile for each test."""

    return load_rules(PROJECT_ROOT / (profile + ".yaml"))


def line(text: str = "Texto corrido para una comprobación independiente.",
         x: float = 100, y: float = 100, right: float = 500,
         size: float = 12, font: str = "Times-Roman") -> TextLine:
    """Build one line with an explicit twelve-point box and ten-point ascender."""

    return TextLine(text, (x, y, right, y + 12), size, y + 10, (font,))


def block(*lines: TextLine) -> TextBlock:
    """Wrap lines in their enclosing rectangle without measuring margins or spacing."""

    return TextBlock("\n".join(item.text for item in lines),
                     (min(item.bounding_box[0] for item in lines),
                      min(item.bounding_box[1] for item in lines),
                      max(item.bounding_box[2] for item in lines),
                      max(item.bounding_box[3] for item in lines)), list(lines))


def prose_page(number: int = 1, factor: float = 1.5, count: int = 12,
               font: str = "Times-Roman", top: float = 100) -> Page:
    """Place consecutive lines at an explicitly chosen baseline-to-font-size ratio."""

    lines = [line(f"Texto corrido de la página {number}, renglón {index}.",
                  y=top + index * 12 * factor, font=font) for index in range(count)]
    return Page(number, 612, 792, [block(*lines)])


def frame_page(number: int = 1, left: float = 3.5, right: float = 2.5,
               top: float = 2.75, bottom: float = 2.75) -> Page:
    """Fill a known centimeter frame with enough prose to expose all its edges."""

    span = 792 - (top + bottom) * CM - 12
    count = int(span / 18) + 1
    lines = [line(f"Texto corrido de la página {number}, renglón {index}.",
                  x=left * CM, right=612 - right * CM,
                  y=top * CM + span * index / (count - 1)) for index in range(count)]
    return Page(number, 612, 792, [block(*lines)])


def numbered_page(number: int, text: str | None, position: str = "bottom_center",
                  top: float = 2.5, right: float = 2.5, bottom: float = 2.5) -> Page:
    """Position a visible number using its bounding-box distances in centimeters."""

    blocks = []
    if text is not None:
        x = 300 if position == "bottom_center" else 612 - right * CM - 12
        y = 792 - bottom * CM - 12 if position == "bottom_center" else top * CM
        if position == "top_left":
            x = 70
        blocks.append(block(line(text, x=x, y=y, right=x + 12)))
    return Page(number, 612, 792, blocks)


def thesis_document(complete_cover: bool = True, appendix: bool = False) -> Document:
    """Provide a hand-written regulation thesis with known physical/logical numbering."""

    cover = ["Universidad de Costa Rica", "Sistema de Estudios de Posgrado",
             "Tesis de prueba", "Tesis sometida a la consideración de la Comisión del Programa de Estudios de Posgrado",
             "para optar al grado y título de Maestría Académica" if complete_cover
             else "para optar al grado de Maestría Académica",
             "Ciudad Universitaria Rodrigo Facio", "Costa Rica", "2026"]
    pages = [Page(1, 612, 792, [block(*(line(text, y=100 + index * 30)
                                      for index, text in enumerate(cover)))])]
    titles = ["Dedicatoria y agradecimientos", "Hoja de aprobación", "Índice", "Resumen",
              "Introducción", "Desarrollo", "Conclusiones", "Bibliografía"]
    numbers = ["ii", "iii", "iv", "v", "1", "2", "3", "4"]
    outline = []
    for physical, (title, value) in enumerate(zip(titles, numbers), 2):
        page = numbered_page(physical, value, "bottom_center" if physical < 6 else "top_right")
        page.text_blocks.insert(0, block(line(title, y=100, size=18)))
        if physical == 3:
            page.text_blocks.append(block(line(
                "Esta tesis fue aceptada por el Programa de Estudios de Posgrado de la Universidad de Costa Rica "
                "como requisito parcial para optar al grado y título de Maestría Académica", y=180)))
        if 6 <= physical <= 8:
            page.text_blocks.extend(prose_page(physical, top=200).text_blocks)
        pages.append(page)
        outline.append(OutlineEntry(1, title, physical))
    if appendix:
        pages.append(Page(10, 300, 400, [block(line("Anexos", y=100))]))
        outline.append(OutlineEntry(1, "Anexos", 10))
    return Document(pages, outline, [PageLabel(1, "r", 1, ""), PageLabel(6, "D", 1, "")])
