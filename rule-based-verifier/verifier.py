from typing import Any

from document_structure_verifier import verify_thesis_structure
from margin_verifier import verify_margins
from models import Document, VerificationResult, Violation
from page_numbering_verifier import verify_page_numbering
from page_size_verifier import verify_page_size
from structure_detector import detect_main_content_start


def verify_document(
    document: Document, rules: dict[str, Any]
) -> VerificationResult:
    violations: list[Violation] = []

    margin_rule = rules.get("margin")
    if margin_rule is not None:
        result = verify_margins(document, margin_rule)
        violations.extend(result.violations)

    page_size_rule = rules.get("page_size")
    if page_size_rule is not None:
        result = verify_page_size(document, page_size_rule)
        violations.extend(result.violations)

    structure_rule = rules.get("document_structure")
    boundary = None
    structure_violations: list[Violation] = []
    if structure_rule is not None:
        boundary = detect_main_content_start(document, structure_rule)
        if boundary.status != "detected":
            structure_violations.append(
                Violation(None, "document_structure", boundary.message)
            )
        else:
            result = verify_thesis_structure(
                document,
                structure_rule,
                boundary.page_number,
            )
            structure_violations.extend(result.violations)
        violations.extend(structure_violations)

    page_numbering_rule = rules.get("page_numbering")
    if page_numbering_rule is not None:
        if boundary is None:
            violations.append(
                Violation(
                    None,
                    "document_structure",
                    "Page numbering requires a document-structure rule",
                )
            )
        elif (
            boundary.status == "detected"
            and not any(
                "title_page" in violation.message
                or "Title page" in violation.message
                for violation in structure_violations
            )
        ):
            result = verify_page_numbering(
                document,
                page_numbering_rule,
                boundary.page_number,
            )
            violations.extend(result.violations)

    return VerificationResult(violations=violations)
