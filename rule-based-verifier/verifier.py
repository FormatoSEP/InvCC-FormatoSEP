import re
from typing import Any

from models import Document, Page, TextBlock, VerificationResult, Violation

POINTS_PER_CM = 72 / 2.54
MARGIN_TOLERANCE_CM = 0.05
MIN_BODY_LINES = 5
MIN_BODY_LINE_WIDTH_RATIO = 0.45
MAX_RUNNING_HEADER_HEIGHT_CM = 2.0
RUNNING_HEADER_Y_TOLERANCE_POINTS = 3.0
MIN_RUNNING_HEADER_PAGES = 2


def points_to_cm(points: float) -> float:
    return points / POINTS_PER_CM


def is_page_number(block: TextBlock, page: Page) -> bool:
    text = block.text.strip()
    center = (block.bounding_box[0] + block.bounding_box[2]) / 2
    is_number = re.fullmatch(r"\d+|[ivxlcdm]+", text, re.IGNORECASE)
    is_centered = abs(center - page.width / 2) < page.width * 0.1
    is_near_bottom = block.bounding_box[1] > page.height * 0.8
    return bool(is_number and is_centered and is_near_bottom)


def detect_running_headers(
    document: Document, top_margin_cm: float
) -> set[int]:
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
        page_numbers = {page_number for page_number, _ in group}
        if len(page_numbers) >= MIN_RUNNING_HEADER_PAGES:
            running_headers.update(id(block) for _, block in group)

    return running_headers


def relevant_blocks(
    page: Page, excluded_block_ids: set[int] | None = None
) -> list[TextBlock]:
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
    blocks = relevant_blocks(page, excluded_block_ids)
    if not blocks:
        return None

    left_edge = min(block.bounding_box[0] for block in blocks)
    top_edge = min(block.bounding_box[1] for block in blocks)
    right_edge = max(block.bounding_box[2] for block in blocks)
    bottom_edge = max(block.bounding_box[3] for block in blocks)

    return {
        "inner": points_to_cm(left_edge),
        "top": points_to_cm(top_edge),
        "outer": points_to_cm(page.width - right_edge),
        "bottom": points_to_cm(page.height - bottom_edge),
    }


def percentile(values: list[float], position: float) -> float:
    ordered = sorted(values)
    index = round((len(ordered) - 1) * position)
    return ordered[index]


def estimate_body_horizontal_margins(
    page: Page, excluded_block_ids: set[int] | None = None
) -> dict[str, float] | None:
    body_lines = []

    for block in relevant_blocks(page, excluded_block_ids):
        if len(block.lines) < 3:
            continue
        if re.match(r"^\s*\d+[.)]\s", block.text):
            continue

        for line in block.lines:
            x0, _, x1, _ = line.bounding_box
            is_long = x1 - x0 >= page.width * MIN_BODY_LINE_WIDTH_RATIO
            is_table_of_contents = line.text.count(".") >= 4
            if is_long and not is_table_of_contents:
                body_lines.append(line)

    if len(body_lines) < MIN_BODY_LINES:
        return None

    left_edges = [line.bounding_box[0] for line in body_lines]
    right_edges = [line.bounding_box[2] for line in body_lines]

    return {
        "inner": points_to_cm(percentile(left_edges, 0.10)),
        "outer": points_to_cm(
            page.width - percentile(right_edges, 0.90)
        ),
    }


def verify_document(
    document: Document, rules: dict[str, Any]
) -> VerificationResult:
    violations: list[Violation] = []
    margin_rule = rules.get("margin")

    if margin_rule is None:
        return VerificationResult(violations=[])

    top_minimum = float(margin_rule["top"]["min"])
    running_headers = detect_running_headers(document, top_minimum)

    for page in document.pages:
        minimum_margins = measure_minimum_margins(page, running_headers)

        if minimum_margins is None:
            violations.append(
                Violation(page.number, "margin", "No text blocks were found")
            )
            continue

        expected_inner = float(margin_rule["inner"])
        actual_inner = round(minimum_margins["inner"], 2)
        if actual_inner + MARGIN_TOLERANCE_CM < expected_inner:
            violations.append(
                Violation(
                    page.number,
                    "margin",
                    f"Inner margin is {actual_inner:.2f} cm; minimum is {expected_inner:.2f} cm",
                )
            )

        for side in ("top", "outer", "bottom"):
            minimum = float(margin_rule[side]["min"])
            actual = round(minimum_margins[side], 2)

            if actual + MARGIN_TOLERANCE_CM < minimum:
                violations.append(
                    Violation(
                        page.number,
                        "margin",
                        f"{side.capitalize()} margin is {actual:.2f} cm; minimum is {minimum:.2f} cm",
                    )
                )

        body_margins = estimate_body_horizontal_margins(
            page, running_headers
        )
        if body_margins is None:
            continue

        if (
            round(body_margins["inner"], 2)
            > expected_inner + MARGIN_TOLERANCE_CM
        ):
            violations.append(
                Violation(
                    page.number,
                    "margin",
                    f"Body inner margin is {body_margins['inner']:.2f} cm; maximum is {expected_inner:.2f} cm",
                )
            )

        maximum_outer = float(margin_rule["outer"]["max"])
        if (
            round(body_margins["outer"], 2)
            > maximum_outer + MARGIN_TOLERANCE_CM
        ):
            violations.append(
                Violation(
                    page.number,
                    "margin",
                    f"Body outer margin is {body_margins['outer']:.2f} cm; maximum is {maximum_outer:.2f} cm",
                )
            )

    return VerificationResult(violations=violations)
