"""Verify the physical dimensions of every PDF page."""

from math import isclose
from typing import Any

from models import Document, VerificationResult, Violation

POINTS_PER_CM = 72 / 2.54


def points_to_cm(points: float) -> float:
    """Convert PDF points to centimeters."""

    return points / POINTS_PER_CM


def verify_page_size(
    document: Document, rule: dict[str, Any]
) -> VerificationResult:
    """Check every page against the configured width and height."""

    violations: list[Violation] = []
    expected_width = float(rule["width"])
    expected_height = float(rule["height"])
    width_tolerance = float(rule["tolerance"]["width"])
    height_tolerance = float(rule["tolerance"]["height"])

    for page in document.pages:
        actual_width = round(points_to_cm(page.width), 2)
        actual_height = round(points_to_cm(page.height), 2)

        width_difference = abs(actual_width - expected_width)
        height_difference = abs(actual_height - expected_height)

        if (
            (width_difference > width_tolerance
             and not isclose(width_difference, width_tolerance, rel_tol=0, abs_tol=1e-9))
            or (height_difference > height_tolerance
                and not isclose(height_difference, height_tolerance, rel_tol=0, abs_tol=1e-9))
        ):
            violations.append(
                Violation(
                    page.number,
                    "page_size",
                    f"El tamaño de la página es {actual_width:.2f} x "
                    f"{actual_height:.2f} cm; se esperaba "
                    f"{expected_width:.2f} ± {width_tolerance:.2f} x "
                    f"{expected_height:.2f} ± {height_tolerance:.2f} cm",
                    violation_id="page_size.not_letter",
                )
            )

    return VerificationResult(violations=violations)
