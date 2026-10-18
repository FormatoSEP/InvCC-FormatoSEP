"""Verify page-number values, styles, and positions."""

import re
from typing import Any

from models import Document, Page, TextLine, VerificationResult, Violation

POINTS_PER_CM = 72 / 2.54
CENTER_TOLERANCE_CM = 0.5
PAGE_EDGE_REGION_RATIO = 0.25


def points_to_cm(points: float) -> float:
    """Convert PDF points to centimeters."""

    return points / POINTS_PER_CM


def to_roman(number: int) -> str:
    """Convert a positive integer to a lowercase Roman numeral."""

    values = (
        (1000, "m"),
        (900, "cm"),
        (500, "d"),
        (400, "cd"),
        (100, "c"),
        (90, "xc"),
        (50, "l"),
        (40, "xl"),
        (10, "x"),
        (9, "ix"),
        (5, "v"),
        (4, "iv"),
        (1, "i"),
    )
    result = ""

    for value, numeral in values:
        while number >= value:
            result += numeral
            number -= value

    return result


def is_number_text(text: str) -> bool:
    """Return whether text could be an Arabic or Roman page number."""

    text = text.strip()
    return bool(
        re.fullmatch(r"\d+", text)
        or re.fullmatch(r"[ivxlcdm]+", text, re.IGNORECASE)
    )


def find_number_candidates(page: Page) -> list[TextLine]:
    """Find edge numbers, using position when extraction merges text blocks."""

    candidates: list[TextLine] = []

    for block in page.text_blocks:
        for line in block.lines:
            x0, y0, x1, y1 = line.bounding_box
            is_near_top = y0 <= page.height * PAGE_EDGE_REGION_RATIO
            is_near_bottom = y1 >= page.height * (1 - PAGE_EDGE_REGION_RATIO)
            center = (x0 + x1) / 2
            is_centered = points_to_cm(abs(center - page.width / 2)) <= CENTER_TOLERANCE_CM
            is_at_horizontal_edge = (
                center <= page.width * PAGE_EDGE_REGION_RATIO
                or center >= page.width * (1 - PAGE_EDGE_REGION_RATIO)
            )
            # Page numbers may share a block with the last index entries.
            is_isolated_or_in_number_region = (
                len(block.lines) == 1
                or (is_near_top and (is_centered or is_at_horizontal_edge))
                or (is_near_bottom and is_centered)
            )

            if (
                is_number_text(line.text)
                and (is_near_top or is_near_bottom)
                and is_isolated_or_in_number_region
            ):
                candidates.append(line)

    return candidates


def matches_number_style(text: str, style: str) -> bool:
    """Return whether text follows the configured numbering style."""

    text = text.strip()
    if style == "lower_roman":
        return bool(re.fullmatch(r"[ivxlcdm]+", text))
    if style == "arabic":
        return bool(re.fullmatch(r"\d+", text))
    raise ValueError(f"Unsupported page-number style: {style}")


def select_candidate(
    page: Page,
    expected: str | None,
    style: str,
    violations: list[Violation],
    part: str,
) -> TextLine | None:
    """Prefer numbers in the expected region, then check style and value."""

    edge_candidates = find_number_candidates(page)
    positioned_candidates = [
        line
        for line in edge_candidates
        if is_in_number_region(line, page, style)
    ]
    if positioned_candidates:
        edge_candidates = positioned_candidates
    candidates = [
        line
        for line in edge_candidates
        if matches_number_style(line.text, style)
    ]
    exact_matches = [
        line for line in candidates if line.text.strip() == expected
    ]

    if len(exact_matches) == 1:
        return exact_matches[0]

    if len(exact_matches) > 1:
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                f"El número de página {expected!r} aparece más de una vez",
            )
        )
        return exact_matches[0]

    if not candidates:
        if edge_candidates:
            values = ", ".join(repr(line.text.strip()) for line in edge_candidates)
            style_name = (
                "números romanos en minúscula"
                if style == "lower_roman"
                else "números arábigos"
            )
            violations.append(
                Violation(
                    page.number,
                    "page_numbering",
                    f"El número de página usa un estilo incorrecto: {values}; "
                    f"se esperaban {style_name}",
                    violation_id=f"numbering.{part}.wrong_style",
                )
            )
            return None
        violations.append(
            Violation(page.number, "page_numbering", "Falta el número de página")
        )
        return None

    if len(candidates) > 1:
        values = ", ".join(repr(line.text.strip()) for line in candidates)
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                f"Se encontraron varios posibles números de página: {values}",
            )
        )

    candidate = candidates[0]
    actual = candidate.text.strip()

    if expected is not None and actual != expected:
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                f"El número de página es {actual!r}; se esperaba {expected!r}",
            )
        )

    return candidate


def is_in_number_region(line: TextLine, page: Page, style: str) -> bool:
    """Identify the expected number region without depending on its text."""

    x0, y0, x1, y1 = line.bounding_box
    center_x = (x0 + x1) / 2
    if style == "lower_roman":
        return (
            y1 >= page.height * (1 - PAGE_EDGE_REGION_RATIO)
            and points_to_cm(abs(center_x - page.width / 2))
            <= CENTER_TOLERANCE_CM
        )
    if style == "arabic":
        return (
            center_x >= page.width * (1 - PAGE_EDGE_REGION_RATIO)
            and (y0 + y1) / 2 <= page.height * PAGE_EDGE_REGION_RATIO
        )
    raise ValueError(f"Unsupported page-number style: {style}")


def verify_preliminary_position(
    page: Page,
    number: TextLine,
    rule: dict[str, Any],
    violations: list[Violation],
) -> None:
    """Check a preliminary Roman number's centered bottom position."""

    x0, _, x1, y1 = number.bounding_box
    number_center = (x0 + x1) / 2
    center_difference = points_to_cm(abs(number_center - page.width / 2))
    bottom_distance = points_to_cm(page.height - y1)
    is_in_bottom_region = y1 >= page.height * (1 - PAGE_EDGE_REGION_RATIO)

    if (
        round(center_difference, 2) > CENTER_TOLERANCE_CM
        or not is_in_bottom_region
    ):
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                "El número de página romano no está centrado en la parte inferior",
                violation_id="numbering.preliminary.wrong_position",
            )
        )

    minimum = float(rule["minimum_bottom_distance"])
    if round(bottom_distance, 2) < minimum:
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                (
                    f"El número de página está a {bottom_distance:.2f} cm del "
                    f"borde inferior; el mínimo es {minimum:.2f} cm"
                ),
                violation_id="numbering.preliminary.wrong_position",
            )
        )


def verify_main_position(
    page: Page,
    number: TextLine,
    rule: dict[str, Any],
    violations: list[Violation],
) -> None:
    """Check a main-content number's top-right position."""

    x0, y0, x1, y1 = number.bounding_box
    number_center_x = (x0 + x1) / 2
    number_center_y = (y0 + y1) / 2
    top_distance = points_to_cm(y0)
    right_distance = points_to_cm(page.width - x1)
    is_in_top_right = (
        number_center_x >= page.width * (1 - PAGE_EDGE_REGION_RATIO)
        and number_center_y <= page.height * PAGE_EDGE_REGION_RATIO
    )

    if not is_in_top_right:
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                "El número de página arábigo no está en la esquina superior derecha",
                violation_id="numbering.main.wrong_position",
            )
        )

    minimum_top = float(rule["minimum_top_distance"])
    if round(top_distance, 2) < minimum_top:
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                (
                    f"El número de página está a {top_distance:.2f} cm del borde superior; "
                    f"el mínimo es {minimum_top:.2f} cm"
                ),
                violation_id="numbering.main.wrong_position",
            )
        )

    minimum_right = float(rule["minimum_right_distance"])
    if round(right_distance, 2) < minimum_right:
        violations.append(
            Violation(
                page.number,
                "page_numbering",
                (
                    f"El número de página está a {right_distance:.2f} cm del borde derecho; "
                    f"el mínimo es {minimum_right:.2f} cm"
                ),
                violation_id="numbering.main.wrong_position",
            )
        )


def verify_title_number(page: Page, violations: list[Violation]) -> None:
    """Check a recognized cover independently of body boundaries and sequence."""

    if any(line.text.strip().lower() in {"i", "1"} for line in find_number_candidates(page)):
        violations.append(Violation(
            page.number, "page_numbering", "La portada no debe mostrar su número de página",
            violation_id="numbering.title.visible",
        ))


def verify_partial_page_numbering(
    document: Document,
    rule: dict[str, Any],
    title_pages: list[int],
    preliminary_pages: set[int],
    main_pages: set[int],
) -> VerificationResult:
    """Check identified pages without assuming a sequence through misordered parts."""

    violations: list[Violation] = []
    for page in document.pages:
        if page.number in title_pages:
            if len(title_pages) == 1:
                verify_title_number(page, violations)
            continue
        if page.number in preliminary_pages:
            part, position_check = "preliminary", verify_preliminary_position
            part_rule = rule["preliminary_pages"]
        elif page.number in main_pages:
            part, position_check = "main", verify_main_position
            part_rule = rule["main_content"]
        else:
            continue
        number = select_candidate(page, None, part_rule["style"], violations, part)
        if number is not None:
            position_check(page, number, part_rule, violations)
    return VerificationResult(violations)


def verify_page_numbering(
    document: Document,
    rule: dict[str, Any],
    main_content_start_page: int,
    *,
    title_page_identified: bool = True,
) -> VerificationResult:
    """Verify numbering from cover identification, not required-text compliance."""

    violations: list[Violation] = []
    uncertainties: list[Violation] = []
    title_page_rule = rule["title_page"]
    title_page = int(title_page_rule["physical_page"])
    if (
        title_page_rule.get("allow_preceding_blank_page", False)
        and title_page <= len(document.pages)
        and document.pages[title_page - 1].is_blank
    ):
        title_page += 1
    main_start = main_content_start_page
    if not title_page_identified:
        uncertainties.append(Violation(
            None, "page_numbering",
            "No se pudieron verificar la numeración de la portada ni los valores de los números preliminares "
            "porque no se pudo identificar la portada; sí se verificaron los estilos y las posiciones",
        ))

    for page in document.pages:
        if page.number < title_page:
            continue

        if page.number == title_page and title_page_identified:
            verify_title_number(page, violations)
            continue

        if page.number < main_start:
            logical_page_number = page.number - title_page + 1
            expected = to_roman(logical_page_number) if title_page_identified else None
            number = select_candidate(
                page,
                expected,
                rule["preliminary_pages"]["style"],
                violations,
                "preliminary",
            )
            if number is not None:
                verify_preliminary_position(
                    page, number, rule["preliminary_pages"], violations
                )
            continue

        expected_number = (
            int(rule["main_content"]["first_number"])
            + page.number
            - main_start
        )
        number = select_candidate(
            page,
            str(expected_number),
            rule["main_content"]["style"],
            violations,
            "main",
        )
        if number is not None:
            verify_main_position(
                page, number, rule["main_content"], violations
            )

    return VerificationResult(violations=violations, uncertainties=uncertainties)
