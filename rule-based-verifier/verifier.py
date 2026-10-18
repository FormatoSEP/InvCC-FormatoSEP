"""Coordinate all configured checks for one extracted document."""

from typing import Any

from document_structure_verifier import (
    find_section_pages,
    verify_body_order,
    verify_thesis_structure,
    verify_structure_properties,
    section_ranges,
    document_without_appendices,
    expected_title_page,
    find_title_pages,
)
from line_spacing_verifier import verify_line_spacing, verify_document_spacing
from typography_verifier import verify_typography
from margin_verifier import verify_margins
from models import Document, VerificationResult, Violation
from page_numbering_verifier import verify_page_numbering, verify_partial_page_numbering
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
    title_pages = []
    structure_violations: list[Violation] = []
    if structure_rule is not None:
        title_pages = find_title_pages(document, structure_rule["title_page"])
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
                title_pages,
            )
            structure_violations.extend(result.violations)
            uncertainties.extend(result.uncertainties)
        violations.extend(structure_violations)

        result = verify_structure_properties(document, structure_rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)

    format_document = document_without_appendices(document, structure_rule) if structure_rule else document
    body_start = boundary.page_number if boundary is not None and boundary.status == "detected" else None
    if body_start is not None and any(
        violation.violation_id == "structure.body.order.wrong" for violation in structure_violations
    ):
        # Misordered chapters still belong to the body, even before Introduction.
        preliminary_pages = [
            page for section in structure_rule["presentation_sections"]
            for page in find_section_pages(document, section["patterns"], 1, len(document.pages))
        ]
        chapter_pages = [entry.page_number for entry in document.outline
                         if entry.level == 1 and entry.page_number > max(preliminary_pages, default=0)]
        body_start = min(chapter_pages, default=body_start)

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
        body_structure_is_usable = (
            boundary is not None
            and boundary.status == "detected"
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
                    "La verificación de la numeración requiere una regla de estructura del documento",
                )
            )
        else:
            title_page_identified = title_pages == [
                expected_title_page(document, structure_rule["title_page"])
            ]
            title_page_ambiguous = len(title_pages) > 1
            parts_out_of_order = any(
                violation.violation_id == "structure.order.wrong"
                for violation in structure_violations
            )
            if (boundary.status == "detected" and not title_page_ambiguous
                    and not (not title_page_identified and parts_out_of_order)):
                result = verify_page_numbering(
                    format_document,
                    page_numbering_rule,
                    body_start,
                    title_page_identified=title_page_identified,
                )
                violations.extend(result.violations)
                uncertainties.extend(result.uncertainties)
            else:
                ranges = section_ranges(document, structure_rule)
                preliminary_pages = {number for spans in ranges.values()
                                     for start, end in spans for number in range(start, end + 1)}
                main_pages = {page.number for page in format_document.pages
                              if body_start is not None and page.number >= body_start
                              and page.number not in preliminary_pages and page.number not in title_pages}
                result = verify_partial_page_numbering(
                    format_document, page_numbering_rule, title_pages, preliminary_pages, main_pages,
                )
                violations.extend(result.violations)
                reason = ("hay varias posibles portadas" if title_page_ambiguous else
                          "las partes de la tesis están fuera de orden" if parts_out_of_order else
                          "no se identificó de forma inequívoca el inicio del cuerpo")
                uncertainties.append(Violation(
                    None, "page_numbering",
                    f"No se pudo verificar toda la secuencia de numeración porque {reason}; "
                    "se mantuvieron las comprobaciones independientes con evidencia suficiente",
                ))

    line_spacing_rule = rules.get("line_spacing")
    if line_spacing_rule is not None and line_spacing_rule.get("scope") == "whole_document":
        ranges = section_ranges(document, structure_rule) if structure_rule else {}
        if structure_rule:
            title_rule = structure_rule["title_page"]
            title_page = title_rule["physical_page"]
            if (title_page <= len(document.pages) and title_rule.get("allow_preceding_blank_page")
                    and document.pages[title_page - 1].is_blank):
                title_page += 1
            ranges["title_page"] = [(number, number) for number in title_pages] or [(title_page, title_page)]
        result = verify_document_spacing(format_document, ranges, line_spacing_rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)
        line_spacing_rule = None
    if line_spacing_rule is not None and structure_rule is None:
        uncertainties.append(
            Violation(
                None,
                "line_spacing",
                "La verificación del interlineado requiere una regla de estructura del documento",
            )
        )
    elif line_spacing_rule is not None:
        line_spacing_start_page = None
        if boundary is not None and boundary.status == "detected":
            line_spacing_start_page = body_start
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
                        "No se pudo determinar el interlineado porque "
                        "se desconoce el inicio del cuerpo del trabajo"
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
        # A recognized cover is not body prose, even when displaced into its range.
        spacing_document = Document(
            [page for page in format_document.pages if page.number not in title_pages],
            format_document.outline, format_document.page_labels,
        )
        result = verify_line_spacing(
            spacing_document,
            line_spacing_rule,
            line_spacing_start_page,
            body_end_page,
        )
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)

    return VerificationResult(violations=violations, uncertainties=uncertainties)
