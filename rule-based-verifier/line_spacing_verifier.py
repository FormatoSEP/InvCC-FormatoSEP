"""Measure body-text line spacing from extracted PDF baselines."""

import statistics
import re
from typing import Any

from models import Document, Page, TextBlock, TextLine, VerificationResult, Violation
from margin_verifier import body_text_lines


def horizontal_overlap_ratio(first: TextLine, second: TextLine) -> float:
    """Return horizontal overlap relative to the shorter text line."""

    first_x0, _, first_x1, _ = first.bounding_box
    second_x0, _, second_x1, _ = second.bounding_box
    overlap = max(0.0, min(first_x1, second_x1) - max(first_x0, second_x0))
    smaller_width = min(first_x1 - first_x0, second_x1 - second_x0)
    return overlap / smaller_width if smaller_width > 0 else 0.0


def spacing_ratio(
    first: TextLine,
    second: TextLine,
    page: Page,
    rule: dict[str, Any],
) -> float | None:
    """Return baseline distance as a font-size factor for comparable lines."""

    if (
        first.font_size is None
        or second.font_size is None
        or first.baseline_y is None
        or second.baseline_y is None
    ):
        return None

    font_tolerance = float(rule["font_size_tolerance"])
    if abs(first.font_size - second.font_size) > font_tolerance:
        return None

    first_width = first.bounding_box[2] - first.bounding_box[0]
    second_width = second.bounding_box[2] - second.bounding_box[0]
    minimum_width = page.width * float(rule["minimum_line_width_ratio"])
    if max(first_width, second_width) < minimum_width:
        return None

    minimum_overlap = float(rule["minimum_horizontal_overlap_ratio"])
    if horizontal_overlap_ratio(first, second) < minimum_overlap:
        return None

    average_size = (first.font_size + second.font_size) / 2
    baseline_distance = second.baseline_y - first.baseline_y
    if average_size <= 0 or baseline_distance <= 0:
        return None

    ratio = baseline_distance / average_size
    minimum_gap = float(rule["minimum_gap_factor"])
    maximum_gap = float(rule["maximum_gap_factor"])
    if not minimum_gap <= ratio <= maximum_gap:
        return None

    return ratio


def page_spacing_groups(
    page: Page,
    rule: dict[str, Any],
) -> list[list[float]]:
    """Group consecutive, comparable line-spacing ratios on one page."""

    lines = sorted(
        (
            line
            for block in page.text_blocks
            for line in block.lines
            if line.baseline_y is not None
        ),
        key=lambda line: (line.baseline_y, line.bounding_box[0]),
    )
    minimum_pairs = int(rule["minimum_pairs_per_group"])
    groups: list[list[float]] = []
    current_group: list[float] = []

    for first, second in zip(lines, lines[1:]):
        ratio = spacing_ratio(first, second, page, rule)
        if ratio is not None:
            current_group.append(ratio)
            continue

        if len(current_group) >= minimum_pairs:
            groups.append(current_group)
        current_group = []

    if len(current_group) >= minimum_pairs:
        groups.append(current_group)

    return groups


def is_allowed_spacing(
    ratio: float,
    allowed_factors: list[float],
    tolerance: float,
) -> bool:
    """Return whether a spacing factor is within an allowed tolerance."""

    return any(
        abs(ratio - allowed) <= tolerance
        for allowed in allowed_factors
    )


def verify_line_spacing(
    document: Document,
    rule: dict[str, Any],
    start_page: int,
    end_page: int,
) -> VerificationResult:
    """Assess body spacing globally and localize failing groups by page."""

    page_ratios: dict[int, list[float]] = {}
    total_line_pairs = 0

    for page in document.pages:
        if not start_page <= page.number <= end_page:
            continue

        for group in page_spacing_groups(page, rule):
            total_line_pairs += len(group)
            page_ratios.setdefault(page.number, []).append(statistics.median(group))

    minimum_line_pairs = int(rule["minimum_line_pairs"])
    if total_line_pairs < minimum_line_pairs:
        return VerificationResult(
            violations=[],
            uncertainties=[
                Violation(
                    None,
                    "line_spacing",
                    "No se pudo determinar el interlineado porque no hay suficiente texto corrido",
                )
            ]
        )

    allowed_factors = [float(value) for value in rule["allowed_factors"]]
    tolerance = float(rule["tolerance"])
    group_ratios = [ratio for ratios in page_ratios.values() for ratio in ratios]
    compliant_groups = sum(
        is_allowed_spacing(ratio, allowed_factors, tolerance)
        for ratio in group_ratios
    )
    compliance_ratio = compliant_groups / len(group_ratios)
    minimum_compliance = float(rule["minimum_compliance_ratio"])

    if compliance_ratio >= minimum_compliance:
        return VerificationResult([])

    allowed_text = " o ".join(f"{value:.1f}" for value in allowed_factors)
    violations = []
    for page_number, ratios in page_ratios.items():
        noncompliant = [ratio for ratio in ratios
                        if not is_allowed_spacing(ratio, allowed_factors, tolerance)]
        if not noncompliant:
            continue
        violation_id = spacing_violation_id(noncompliant, allowed_factors, tolerance)
        violations.append(Violation(
            page_number, "line_spacing",
            f"El texto corrido de esta página tiene un interlineado no permitido "
            f"(factor mediano {statistics.median(noncompliant):.2f}); se esperaba {allowed_text}. "
            f"El cumplimiento del documento es {compliance_ratio:.0%}; el mínimo es {minimum_compliance:.0%}",
            violation_id=violation_id,
        ))
    return VerificationResult(violations)


def spacing_violation_id(ratios: list[float], allowed: list[float], tolerance: float) -> str | None:
    """Classify measured noncompliant spacing without inventing a mixed-error ID."""

    if all(ratio < min(allowed) - tolerance for ratio in ratios):
        return "line_spacing.too_small"
    if all(ratio > max(allowed) + tolerance for ratio in ratios):
        return "line_spacing.too_large"
    return None


def verify_document_spacing(document: Document, ranges: dict, rule: dict) -> VerificationResult:
    """Check prose spacing across the PDF, allowing single-spaced abstracts."""

    abstract_pages = {n for key in ("spanish_abstract", "other_language_abstract")
                      for start, end in ranges.get(key, []) for n in range(start, end + 1)}
    excluded_pages = {n for key in rule.get("excluded_sections", [])
                      for start, end in ranges.get(key, []) for n in range(start, end + 1)}
    violations, uncertainties, factors = [], [], []
    pair_count = 0
    for page in document.pages:
        if page.number in excluded_pages:
            continue
        lines = [line for line in body_text_lines(page)
                 if not any(re.search(pattern, font)
                            for pattern in rule.get("excluded_font_patterns", [])
                            for font in line.font_names)
                 and not any(re.search(pattern, line.text)
                             for pattern in rule.get("excluded_line_patterns", []))]
        if not lines:
            continue
        # Measure prose only; headings, table rows and signature lines do not
        # describe paragraph leading even when PyMuPDF groups them together.
        prose_page = Page(page.number, page.width, page.height,
                          [TextBlock("", (0, 0, page.width, page.height), lines)])
        groups = page_spacing_groups(prose_page, rule)
        allowed = rule["abstract_allowed_factors"] if page.number in abstract_pages else rule["allowed_factors"]
        for group in groups:
            pair_count += len(group)
            factor = statistics.median(group)
            is_single = (1.0 in allowed and abs(factor - 1.0)
                         <= rule.get("single_spacing_tolerance", rule["tolerance"]))
            if not is_single and not is_allowed_spacing(factor, allowed, rule["tolerance"]):
                violations.append(Violation(
                    page.number, "line_spacing",
                    f"El factor de interlineado medido es {factor:.2f}; los factores permitidos son {allowed}",
                    violation_id=spacing_violation_id([factor], allowed, rule["tolerance"]),
                ))
            elif page.number not in abstract_pages:
                factors.append(min(allowed, key=lambda value: abs(value - factor)))
    if pair_count < rule["minimum_line_pairs"]:
        uncertainties.append(Violation(None, "line_spacing", "No hay suficientes líneas de texto comparables para verificar el interlineado del documento"))
    if rule.get("consistent") and len(set(factors)) > 1:
        violations.append(Violation(None, "line_spacing", "El texto corrido mezcla espacio y medio y doble espacio fuera de la excepción del resumen"))
    return VerificationResult(violations, uncertainties)
