"""Annotate observable mutation pages from known synthetic content, not verifier output."""

import re
import unicodedata
from pathlib import Path

import pymupdf

from latex_renderer import make_paragraph

POINTS_PER_CM = 72 / 2.54
EDGE_TOLERANCE_CM = 0.05
MINIMUM_FRAME_LINES = 5


def normalized_letters(text: str) -> str:
    """Ignore PDF ligatures, word spacing and line-end hyphenation for source matching."""

    return "".join(character for character in unicodedata.normalize("NFKD", text).casefold()
                   if character.isalpha())


def rendered_lines(pdf_path: Path, metadata: dict) -> dict[int, list[dict]]:
    """Read rendered text, omitting page numbers at their generator-defined positions."""

    numbering = metadata["layout"]["numbering"]
    number_baselines_cm = (numbering["preliminary_edge_distance_cm"],
                           numbering["main_top_distance_cm"])
    paragraphs = [normalized_letters(make_paragraph(item))
                  for chapter in metadata["chapters"]
                  for section in chapter["sections"] for item in section["items"]
                  if item["type"] == "paragraph"]
    pages = {}
    with pymupdf.open(pdf_path) as pdf:
        for page in pdf:
            lines = []
            for block in page.get_text("dict")["blocks"]:
                if block["type"] != 0:
                    continue
                for line in block["lines"]:
                    spans = [span for span in line["spans"] if span["text"].strip()]
                    if not spans:
                        continue
                    text = "".join(span["text"] for span in spans).strip()
                    baseline = spans[0]["origin"][1]
                    edge_distance = min(baseline, page.rect.height - baseline) / POINTS_PER_CM
                    if (re.fullmatch(r"\d+|[ivxlcdm]+", text, re.I)
                            and any(abs(edge_distance - distance) < 0.01
                                    for distance in number_baselines_cm)):
                        continue
                    letters = normalized_letters(text)
                    # Exact source matching identifies synthetic prose directly;
                    # headings, captions, indexes and tables use different text.
                    is_prose = len(letters) >= 10 and any(letters in paragraph for paragraph in paragraphs)
                    lines.append({"bbox": line["bbox"], "prose": is_prose,
                                  "width": page.rect.width,
                                  "height": page.rect.height})
            pages[page.number + 1] = lines
    return pages


def observable_margin_pages(identifier: str, applied_pages: set[int], pages: dict, rules: dict) -> set[int]:
    """Locate encroaching text or enough justified prose to expose a wide frame."""

    _, side, direction = identifier.split(".")
    edge = {"inner": "left", "outer": "right"}.get(side, side)
    bound = rules["margin"][side]["min" if direction == "too_small" else "max"]
    observable = set()
    for page_number in applied_pages:
        lines = pages[page_number]
        if not lines:
            continue
        if direction == "too_large":
            lines = [line for line in lines if line["prose"]
                     and line["bbox"][2] - line["bbox"][0] >= line["width"] * 0.45]
            if len(lines) < MINIMUM_FRAME_LINES:
                continue
        distances = {
            "left": min(line["bbox"][0] for line in lines),
            "right": min(line["width"] - line["bbox"][2] for line in lines),
            "top": min(line["bbox"][1] for line in lines),
            "bottom": min(line["height"] - line["bbox"][3] for line in lines),
        }
        measured = distances[edge] / POINTS_PER_CM
        if direction == "too_small" and measured < bound - EDGE_TOLERANCE_CM:
            observable.add(page_number)
        elif direction == "too_large" and measured > bound + EDGE_TOLERANCE_CM:
            observable.add(page_number)
    return observable


def observable_spacing_pages(applied_pages: set[int], pages: dict, rules: dict) -> set[int]:
    """Require enough source-prose lines on a page to measure paragraph leading."""

    minimum_lines = int(rules["line_spacing"]["minimum_pairs_per_group"]) + 1
    return {number for number in applied_pages
            if sum(line["prose"] for line in pages[number]) >= minimum_lines}
