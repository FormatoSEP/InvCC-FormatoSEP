"""Coordinate all configured checks for one extracted document."""

from typing import Any

from document_structure_verifier import (
    find_section_pages,
    verify_body_order,
    verify_thesis_structure,
    verify_structure_properties,
    section_ranges,
)
from line_spacing_verifier import verify_line_spacing, verify_document_spacing
from typography_verifier import verify_typography
from margin_verifier import verify_margins
from models import Document, VerificationResult, Violation
from page_numbering_verifier import verify_page_numbering
from page_size_verifier import verify_page_size
from structure_detector import detect_main_content_start




def verify_document(
    document: Document, rules: dict[str, Any]
) -> VerificationResult:
    """Run enabled rules and return their combined violations."""

    violations: list[Violation] = []
    uncertainties: list[Violation] = []

    structure_rule = rules.get("document_structure")
    boundary = None
    structure_violations: list[Violation] = []
    if structure_rule is not None:
        structure_violations.extend(verify_body_order(document, structure_rule))
        boundary = detect_main_content_start(document, structure_rule)
        if boundary.status != "detected":
            uncertainties.append(
                Violation(None, "document_structure", boundary.message)
            )
        else:
            result = verify_thesis_structure(
                document,
                structure_rule,
                boundary.page_number,
            )
            structure_violations.extend(result.violations)
            uncertainties.extend(result.uncertainties)
        violations.extend(structure_violations)

        result = verify_structure_properties(document, structure_rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)

    format_document = document
    if structure_rule is not None and structure_rule.get("final_sections_format") != "same_as_body":
        appendices_rule = next(
            (
                section
                for section in structure_rule["final_sections"]
                if section["id"] == "appendices"
            ),
            None,
        )
        if appendices_rule is not None:
            appendices_pages = find_section_pages(
                document,
                appendices_rule["patterns"],
                1,
                len(document.pages),
            )
            if appendices_pages:
                # Check structure on the full PDF, but stop format checks
                # at the first appendix, including its opening page.
                format_document = Document(
                    pages=[
                        page for page in document.pages
                        if page.number < appendices_pages[0]
                    ],
                    outline=document.outline,
                    page_labels=document.page_labels,
                )

    page_size_rule = rules.get("page_size")
    if page_size_rule is not None:
        result = verify_page_size(format_document, page_size_rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)

    typography_rule = rules.get("typography")
    if typography_rule is not None:
        result = verify_typography(format_document, typography_rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)

    margin_rule = rules.get("margin")
    if margin_rule is not None:
        body_structure_problems = (
            "introduction",
            "conclusions",
            "development sections",
        )
        body_structure_is_usable = (
            boundary is not None
            and boundary.status == "detected"
            and not any(
                problem in violation.message.lower()
                for violation in structure_violations
                for problem in body_structure_problems
            )
        )
        result = verify_margins(
            format_document,
            margin_rule,
            verify_vertical_maximums=body_structure_is_usable,
        )
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)

    page_numbering_rule = rules.get("page_numbering")
    if page_numbering_rule is not None:
        if boundary is None:
            uncertainties.append(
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
                format_document,
                page_numbering_rule,
                boundary.page_number,
            )
            violations.extend(result.violations)
            uncertainties.extend(result.uncertainties)

        else:
            uncertainties.append(
                Violation(
                    None,
                    "page_numbering",
                    "Page numbering could not be verified because the body start or title page is unavailable",
                )
            )

    line_spacing_rule = rules.get("line_spacing")
    if line_spacing_rule is not None and line_spacing_rule.get("scope") == "whole_document":
        ranges = section_ranges(document, structure_rule) if structure_rule else {}
        if structure_rule:
            title_rule = structure_rule["title_page"]
            title_page = title_rule["physical_page"]
            if (title_page <= len(document.pages) and title_rule.get("allow_preceding_blank_page")
                    and document.pages[title_page - 1].is_blank):
                title_page += 1
            ranges["title_page"] = [(title_page, title_page)]
        result = verify_document_spacing(format_document, ranges, line_spacing_rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)
        line_spacing_rule = None
    if line_spacing_rule is not None and structure_rule is None:
        uncertainties.append(
            Violation(
                None,
                "line_spacing",
                "Line-spacing verification requires a document-structure rule",
            )
        )
    elif line_spacing_rule is not None:
        line_spacing_start_page = None
        if boundary is not None and boundary.status == "detected":
            line_spacing_start_page = boundary.page_number
        elif boundary is not None and boundary.matching_entries:
            bookmark_pages = {
                entry.page_number
                for entry in boundary.matching_entries
            }
            if len(bookmark_pages) == 1:
                line_spacing_start_page = bookmark_pages.pop()

        if line_spacing_start_page is None:
            uncertainties.append(
                Violation(
                    None,
                    "line_spacing",
                    (
                        "Line spacing could not be determined because the "
                        "start of the main content is unknown"
                    ),
                )
            )
            return VerificationResult(violations=violations, uncertainties=uncertainties)

        bibliography_rule = next(
            section
            for section in structure_rule["final_sections"]
            if section["id"] == "bibliography"
        )
        bibliography_pages = find_section_pages(
            document,
            bibliography_rule["patterns"],
            line_spacing_start_page,
            len(document.pages),
        )
        body_end_page = (
            bibliography_pages[0] - 1
            if bibliography_pages
            else len(document.pages)
        )
        misplaced_presentation_pages = [
            page
            for section in structure_rule["presentation_sections"]
            for page in find_section_pages(
                document,
                section["patterns"],
                line_spacing_start_page,
                len(document.pages),
            )
        ]
        if misplaced_presentation_pages:
            body_end_page = min(
                body_end_page,
                min(misplaced_presentation_pages) - 1,
            )
        result = verify_line_spacing(
            format_document,
            line_spacing_rule,
            line_spacing_start_page,
            body_end_page,
        )
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)

    return VerificationResult(violations=violations, uncertainties=uncertainties)
