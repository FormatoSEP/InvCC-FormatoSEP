from typing import Any

from margin_verifier import verify_margins
from models import Document, VerificationResult, Violation
from page_numbering_verifier import verify_page_numbering
from page_size_verifier import verify_page_size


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

    page_numbering_rule = rules.get("page_numbering")
    if page_numbering_rule is not None:
        result = verify_page_numbering(document, page_numbering_rule)
        violations.extend(result.violations)

    return VerificationResult(violations=violations)
