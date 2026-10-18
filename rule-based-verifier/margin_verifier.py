"""Measure page margins while excluding page numbers and running headers."""

import re
import statistics
from collections import Counter
from dataclasses import dataclass
from typing import Any

from models import (
    Document,
    Page,
    TextBlock,
    TextLine,
    VerificationResult,
    Violation,
)

POINTS_PER_CM = 72 / 2.54
MARGIN_TOLERANCE_CM = 0.05
MIN_BODY_LINES = 5
MIN_VERTICAL_BODY_LINES = 2
MIN_BODY_LINE_WIDTH_RATIO = 0.45
BODY_FONT_SIZE_TOLERANCE = 0.5
BODY_MINIMUM_GAP_FACTOR = 1.0
BODY_MAXIMUM_GAP_FACTOR = 2.5
BODY_MINIMUM_HORIZONTAL_OVERLAP = 0.5
MAX_RUNNING_HEADER_HEIGHT_CM = 2.0
RUNNING_HEADER_Y_TOLERANCE_POINTS = 3.0
MIN_RUNNING_HEADER_PAGES = 2


@dataclass
class HorizontalLayout:
    """The document's symmetric, fixed, or mirrored horizontal layout."""

    mode: str
    inner_side_by_parity: dict[int, str]


def points_to_cm(points: float) -> float:
    """Convert PDF points to centimeters."""

    return points / POINTS_PER_CM


def is_page_number_at_edge(
    text: str,
    bounding_box: tuple[float, float, float, float],
    page: Page,
) -> bool:
    """Return whether edge text looks like a page number."""

    x0, y0, x1, y1 = bounding_box
    center = (x0 + x1) / 2
    is_number = re.fullmatch(r"\d+|[ivxlcdm]+", text, re.IGNORECASE)
    # A cover year is content, even when centered near the bottom edge.
    if page.number <= 2 and re.fullmatch(r"[1-9]\d{3}", text):
        return False
    is_centered = abs(center - page.width / 2) < page.width * 0.1
    is_near_bottom = y0 > page.height * 0.75
    is_near_top = y1 < page.height * 0.15
    return bool(
        is_number
        and ((is_centered and is_near_bottom) or is_near_top)
    )


def is_page_number(block: TextBlock, page: Page) -> bool:
    """Return whether a complete text block is an edge page number."""

    return is_page_number_at_edge(
        block.text.strip(), block.bounding_box, page
    )


def is_page_number_line(line: TextLine, page: Page) -> bool:
    """Return whether a text line is an edge page number."""

    return is_page_number_at_edge(
        line.text.strip(), line.bounding_box, page
    )


def detect_running_headers(
    document: Document, top_margin_cm: float
) -> set[int]:
    """Find recurring header text, not merely blocks sharing a top position."""

    top_limit = top_margin_cm * POINTS_PER_CM
    max_height = MAX_RUNNING_HEADER_HEIGHT_CM * POINTS_PER_CM
    groups: list[list[tuple[int, TextBlock]]] = []

    for page in document.pages:
        for block in page.text_blocks:
            _, y0, _, y1 = block.bounding_box
            if y0 >= top_limit or y1 - y0 > max_height:
                continue

            for group in groups:
                group_y = group[0][1].bounding_box[1]
                if abs(y0 - group_y) <= RUNNING_HEADER_Y_TOLERANCE_POINTS:
                    group.append((page.number, block))
                    break
            else:
                groups.append([(page.number, block)])

    running_headers: set[int] = set()
    for group in groups:
        text_pages: dict[str, set[int]] = {}
        for page_number, block in group:
            for line in block.lines:
                text = re.sub(r"\d+", "#", line.text.strip().casefold())
                if not re.search(r"[^\W\d_]", text):
                    continue
                text_pages.setdefault(text, set()).add(page_number)
        for _, block in group:
            if any(len(text_pages.get(re.sub(r"\d+", "#", line.text.strip().casefold()), set()))
                   >= MIN_RUNNING_HEADER_PAGES for line in block.lines):
                running_headers.add(id(block))

    return running_headers


def relevant_blocks(
    page: Page, excluded_block_ids: set[int] | None = None
) -> list[TextBlock]:
    """Return blocks after excluding running headers and page numbers."""

    excluded_block_ids = excluded_block_ids or set()
    return [
        block
        for block in page.text_blocks
        if id(block) not in excluded_block_ids
        and not is_page_number(block, page)
    ]


def measure_minimum_margins(
    page: Page, excluded_block_ids: set[int] | None = None
) -> dict[str, float] | None:
    """Measure the closest relevant content to each page edge."""

    blocks = relevant_blocks(page, excluded_block_ids)
    content_lines = [
        line
        for block in blocks
        for line in block.lines
        if not is_page_number_line(line, page)
    ]
    if not content_lines:
        return None

    left_edge = min(block.bounding_box[0] for block in blocks)
    top_edge = min(block.bounding_box[1] for block in blocks)
    right_edge = max(block.bounding_box[2] for block in blocks)
    bottom_edge = max(line.bounding_box[3] for line in content_lines)

    return {
        "left": points_to_cm(left_edge),
        "top": points_to_cm(top_edge),
        "right": points_to_cm(page.width - right_edge),
        "bottom": points_to_cm(page.height - bottom_edge),
    }


def percentile(values: list[float], position: float) -> float:
    """Return a nearest-rank value at a zero-to-one position."""

    ordered = sorted(values)
    index = round((len(ordered) - 1) * position)
    return ordered[index]


def horizontal_overlap_ratio(first: TextLine, second: TextLine) -> float:
    """Return horizontal overlap relative to the shorter text line."""

    first_x0, _, first_x1, _ = first.bounding_box
    second_x0, _, second_x1, _ = second.bounding_box
    overlap = max(0.0, min(first_x1, second_x1) - max(first_x0, second_x0))
    smaller_width = min(first_x1 - first_x0, second_x1 - second_x0)
    return overlap / smaller_width if smaller_width > 0 else 0.0


def are_consecutive_body_lines(first: TextLine, second: TextLine) -> bool:
    """Return whether two lines plausibly belong to one body paragraph."""

    if (
        first.font_size is None
        or second.font_size is None
        or first.baseline_y is None
        or second.baseline_y is None
    ):
        return False
    if abs(first.font_size - second.font_size) > BODY_FONT_SIZE_TOLERANCE:
        return False
    if horizontal_overlap_ratio(first, second) < BODY_MINIMUM_HORIZONTAL_OVERLAP:
        return False

    average_size = (first.font_size + second.font_size) / 2
    if average_size <= 0:
        return False
    gap_factor = (second.baseline_y - first.baseline_y) / average_size
    return BODY_MINIMUM_GAP_FACTOR <= gap_factor <= BODY_MAXIMUM_GAP_FACTOR


def body_text_lines(
    page: Page, excluded_block_ids: set[int] | None = None,
    minimum_group_lines: int = MIN_BODY_LINES,
) -> list[TextLine]:
    """Return long lines belonging to groups of continuous body text."""

    candidate_lines: list[TextLine] = []

    for block in relevant_blocks(page, excluded_block_ids):
        if re.match(r"^\s*\d+[.)]\s", block.text):
            continue

        for line in block.lines:
            if is_page_number_line(line, page):
                continue
            x0, _, x1, _ = line.bounding_box
            is_long = x1 - x0 >= page.width * MIN_BODY_LINE_WIDTH_RATIO
            is_table_of_contents = line.text.count(".") >= 4
            if is_long and not is_table_of_contents:
                candidate_lines.append(line)

    candidate_lines.sort(
        key=lambda line: (
            line.baseline_y if line.baseline_y is not None else 0,
            line.bounding_box[0],
        )
    )
    groups: list[list[TextLine]] = []
    current_group: list[TextLine] = []
    for line in candidate_lines:
        if current_group and are_consecutive_body_lines(
            current_group[-1], line
        ):
            current_group.append(line)
            continue

        if len(current_group) >= minimum_group_lines:
            groups.append(current_group)
        current_group = [line]

    if len(current_group) >= minimum_group_lines:
        groups.append(current_group)

    return [line for group in groups for line in group]


def estimate_body_horizontal_margins(
    page: Page, excluded_block_ids: set[int] | None = None
) -> dict[str, float] | None:
    """Estimate left and right margins from body-text line edges."""

    body_lines = body_text_lines(page, excluded_block_ids)

    if len(body_lines) < MIN_BODY_LINES:
        return None

    left_edges = [line.bounding_box[0] for line in body_lines]
    right_edges = [line.bounding_box[2] for line in body_lines]

    return {
        "left": points_to_cm(percentile(left_edges, 0.10)),
        "right": points_to_cm(
            page.width - percentile(right_edges, 0.90)
        ),
    }


def estimate_fragmented_body_margins(
    page: Page,
    reference_frames: list[tuple[dict[str, float], float]],
    excluded_block_ids: set[int] | None = None,
) -> dict[str, float] | None:
    """Pool short prose groups only when they corroborate an established page frame."""

    lines = body_text_lines(page, excluded_block_ids, minimum_group_lines=2)
    if len(lines) < MIN_BODY_LINES:
        return None
    margins = {
        "left": points_to_cm(percentile([line.bounding_box[0] for line in lines], 0.10)),
        "right": points_to_cm(page.width - percentile([line.bounding_box[2] for line in lines], 0.90)),
    }
    for frame, font_size in reference_frames:
        if not all(abs(margins[side] - frame[side]) <= MARGIN_TOLERANCE_CM
                   for side in ("left", "right")):
            continue
        if not all(line.font_size is not None
                   and abs(line.font_size - font_size) <= BODY_FONT_SIZE_TOLERANCE for line in lines):
            continue
        # Short paragraph endings may stop early, but most lines must reach
        # the same right edge as already identified body prose.
        aligned = sum(abs(points_to_cm(page.width - line.bounding_box[2]) - frame["right"])
                      <= MARGIN_TOLERANCE_CM for line in lines)
        if aligned / len(lines) >= 0.8:
            return margins
    return None


def estimate_body_vertical_margins(
    page: Page, excluded_block_ids: set[int] | None = None
) -> dict[str, float] | None:
    """Estimate top and bottom margins from body-text line edges."""

    # Short paragraph continuations can establish a page's vertical text edges.
    body_lines = body_text_lines(page, excluded_block_ids, MIN_VERTICAL_BODY_LINES)
    if len(body_lines) < MIN_VERTICAL_BODY_LINES:
        return None

    # Once prose is identified, even a one-line continuation can reach the frame.
    sizes = Counter(round(line.font_size, 1) for line in body_lines)
    body_size = max(sizes, key=lambda size: (sizes[size], -size))
    edge_lines = [line for line in body_text_lines(page, excluded_block_ids, 1)
                  if line.font_size is not None
                  and abs(line.font_size - body_size) <= BODY_FONT_SIZE_TOLERANCE]
    top_edge = min(line.bounding_box[1] for line in edge_lines)
    bottom_edge = max(line.bounding_box[3] for line in edge_lines)
    return {
        "top": points_to_cm(top_edge),
        "bottom": points_to_cm(page.height - bottom_edge),
    }


def classify_horizontal_layout(
    page_margins: dict[int, dict[str, float]],
    symmetry_tolerance: float,
) -> HorizontalLayout:
    """Classify horizontal margins as symmetric, fixed, or mirrored."""

    directional_sides: dict[int, str] = {}

    for page_number, margins in page_margins.items():
        difference = margins["left"] - margins["right"]
        if abs(difference) <= symmetry_tolerance:
            continue
        directional_sides[page_number] = "left" if difference > 0 else "right"

    if not page_margins:
        return HorizontalLayout("undetermined", {})
    if not directional_sides:
        return HorizontalLayout("symmetric", {})

    observed_sides = set(directional_sides.values())
    if observed_sides == {"left"}:
        return HorizontalLayout("left_inner", {})
    if observed_sides == {"right"}:
        return HorizontalLayout("right_only", {})

    sides_by_parity = {
        parity: {
            side
            for page_number, side in directional_sides.items()
            if page_number % 2 == parity
        }
        for parity in (0, 1)
    }
    alternates_by_parity = (
        len(sides_by_parity[0]) == 1
        and len(sides_by_parity[1]) == 1
        and sides_by_parity[0] != sides_by_parity[1]
    )

    if not alternates_by_parity:
        return HorizontalLayout("inconsistent", {})

    return HorizontalLayout(
        "mirrored",
        {
            parity: next(iter(sides))
            for parity, sides in sides_by_parity.items()
        },
    )


def horizontal_roles(
    layout: HorizontalLayout, page_number: int
) -> dict[str, str]:
    """Map left and right to their inner or outer role for one page."""

    if layout.mode == "left_inner":
        return {"left": "inner", "right": "outer"}
    if layout.mode == "mirrored":
        inner_side = layout.inner_side_by_parity[page_number % 2]
        outer_side = "right" if inner_side == "left" else "left"
        return {inner_side: "inner", outer_side: "outer"}
    return {"left": "outer", "right": "outer"}


def verify_margins(
    document: Document,
    rule: dict[str, Any],
    verify_vertical_maximums: bool = True,
) -> VerificationResult:
    """Verify minimum margins and infer maximum body-text margins."""

    violations: list[Violation] = []
    uncertainties: list[Violation] = []
    top_minimum = float(rule["top"]["min"])
    running_headers = detect_running_headers(document, top_minimum)
    body_margins = {
        page.number: margins
        for page in document.pages
        if (
            margins := estimate_body_horizontal_margins(
                page, running_headers
            )
        )
        is not None
    }
    body_vertical_margins = {
        page.number: margins
        for page in document.pages
        if (
            margins := estimate_body_vertical_margins(
                page, running_headers
            )
        )
        is not None
    }
    layout_rule = rule["horizontal_layout"]
    layout = classify_horizontal_layout(
        body_margins,
        float(layout_rule["symmetry_tolerance"]),
    )
    # Only original long-group pages establish references; short groups cannot
    # bootstrap one another or alter the inferred binding layout.
    reference_frames = [
        (body_margins[page.number], statistics.median(
            line.font_size for line in body_text_lines(page, running_headers)
            if line.font_size is not None))
        for page in document.pages if page.number in body_margins
    ]
    for page in document.pages:
        if page.number not in body_margins:
            margins = estimate_fragmented_body_margins(page, reference_frames, running_headers)
            if margins is not None:
                body_margins[page.number] = margins
    allowed_modes = set(layout_rule["allowed_modes"])

    if layout.mode not in allowed_modes:
        messages = {
            "right_only": (
                "El margen horizontal mayor aparece solo a la derecha; "
                "un margen interno derecho debe alternarse con el izquierdo"
            ),
            "inconsistent": (
                "Los márgenes horizontales asimétricos no se alternan de forma "
                "consistente entre páginas"
            ),
            "undetermined": (
                "No se pudo determinar la disposición de los márgenes horizontales "
                "porque no hay suficiente texto corrido"
            ),
        }
        findings = uncertainties if layout.mode == "undetermined" else violations
        findings.append(Violation(None, "margin", messages[layout.mode]))

    if not verify_vertical_maximums or len(body_vertical_margins) < 3:
        uncertainties.append(
            Violation(
                None,
                "margin",
                "No se pudieron verificar los márgenes verticales máximos porque no se conoce la estructura del cuerpo o no hay suficiente texto corrido",
            )
        )

    if verify_vertical_maximums and len(body_vertical_margins) >= 3:
        for side in ("top", "bottom"):
            maximum_tolerance = float(
                rule["vertical_maximum_tolerance"][side]
            )
            observed = min(
                margins[side]
                for margins in body_vertical_margins.values()
            )
            maximum = float(rule[side]["max"])
            if observed > maximum + maximum_tolerance:
                violations.append(
                    Violation(
                        None,
                        "margin",
                        (
                            f"El margen {'superior' if side == 'top' else 'inferior'} del texto corrido es de al menos "
                            f"{observed:.2f} cm; el máximo es {maximum:.2f} cm"
                        ),
                        violation_id=f"margin.{side}.too_large",
                    )
                )

    for page in document.pages:
        minimum_margins = measure_minimum_margins(page, running_headers)

        if minimum_margins is None:
            continue

        expected_inner = float(rule["inner"]["min"])
        expected_outer_minimum = float(rule["outer"]["min"])
        roles = horizontal_roles(layout, page.number)

        for side in ("left", "right"):
            role = roles[side]
            minimum = (
                expected_inner
                if role == "inner"
                else expected_outer_minimum
            )
            actual = round(minimum_margins[side], 2)
            if actual + MARGIN_TOLERANCE_CM < minimum:
                violations.append(
                    Violation(
                        page.number,
                        "margin",
                        (
                            f"El margen {'izquierdo' if side == 'left' else 'derecho'} "
                            f"({'interno' if role == 'inner' else 'externo'}) es de "
                            f"{actual:.2f} cm; el mínimo es {minimum:.2f} cm"
                        ),
                        violation_id=f"margin.{role}.too_small",
                    )
                )

        for side in ("top", "bottom"):
            minimum = float(rule[side]["min"])
            actual = round(minimum_margins[side], 2)

            if actual + MARGIN_TOLERANCE_CM < minimum:
                violations.append(
                    Violation(
                        page.number,
                        "margin",
                        (
                            f"El margen {'superior' if side == 'top' else 'inferior'} es de {actual:.2f} cm; "
                            f"el mínimo es {minimum:.2f} cm"
                        ),
                        violation_id=f"margin.{side}.too_small",
                    )
                )

        page_body_margins = body_margins.get(page.number)
        if page_body_margins is None or layout.mode not in allowed_modes:
            continue

        maximum_outer = float(rule["outer"]["max"])
        for side in ("left", "right"):
            role = roles[side]
            maximum = (
                float(rule["inner"]["max"])
                if role == "inner"
                else maximum_outer
            )
            actual = round(page_body_margins[side], 2)
            # A caption or other text reaching the permitted edge provides
            # evidence that a narrower body group is indented, not the frame.
            if minimum_margins[side] <= maximum + MARGIN_TOLERANCE_CM:
                continue
            if actual > maximum + MARGIN_TOLERANCE_CM:
                violations.append(
                    Violation(
                        page.number,
                        "margin",
                        (
                            f"El margen {'izquierdo' if side == 'left' else 'derecho'} "
                            f"({'interno' if role == 'inner' else 'externo'}) del texto corrido es de {actual:.2f} cm; "
                            f"el máximo es {maximum:.2f} cm"
                        ),
                        violation_id=f"margin.{role}.too_large",
                    )
                )

    return VerificationResult(violations=violations, uncertainties=uncertainties)
