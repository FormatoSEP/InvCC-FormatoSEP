"""Verify the required sections and ordering of a thesis."""

import re
from typing import Any

from models import Document, Page, VerificationResult, Violation
from margin_verifier import is_page_number_line


def page_text(page: Page) -> str:
    """Return all text on a page with whitespace normalized."""

    text = " ".join(block.text for block in page.text_blocks)
    return re.sub(r"\s+", " ", text).strip()


def compile_patterns(patterns: list[str]) -> list[re.Pattern[str]]:
    """Compile case-insensitive regular expressions from the rule file."""

    return [re.compile(pattern, re.IGNORECASE) for pattern in patterns]


def find_section_pages(
    document: Document,
    patterns: list[str],
    start_page: int,
    end_page: int,
) -> list[int]:
    """Find section pages using bookmarks first and visible headings second."""

    compiled = compile_patterns(patterns)
    all_outline_pages = sorted(
        {
            entry.page_number
            for entry in document.outline
            if any(
                pattern.fullmatch(entry.title.strip())
                for pattern in compiled
            )
        }
    )
    if all_outline_pages:
        return [
            page
            for page in all_outline_pages
            if start_page <= page <= end_page
        ]

    return sorted(
        {
            page.number
            for page in document.pages
            if start_page <= page.number <= end_page
            and any(
                pattern.fullmatch(line.text.strip())
                for block in page.text_blocks
                for line in block.lines
                for pattern in compiled
                if line.bounding_box[1] <= page.height * 0.5
            )
        }
    )


def verify_required_text(
    page: Page,
    patterns: list[str],
    section_name: str,
    violations: list[Violation],
) -> bool:
    """Record missing required text and return whether all patterns exist."""

    text = page_text(page)
    missing = [
        pattern
        for pattern in patterns
        if re.search(pattern, text, re.IGNORECASE) is None
    ]
    if missing:
        violations.append(
            Violation(
                page.number,
                "document_structure",
                f"{section_name} is missing required text: {', '.join(missing)}",
            )
        )
    return not missing


def verify_ordered_sections(
    document: Document,
    sections: list[dict[str, Any]],
    start_page: int,
    end_page: int,
    violations: list[Violation],
    content_evidence: dict[str, bool] | None = None,
    part: str = "presentation",
) -> None:
    """Verify that configured sections exist and occur in order."""

    previous_page = start_page - 1

    for section in sections:
        section_id = section["id"]
        requirement = section["required"]
        evidence_exists = (content_evidence or {}).get(section_id, False)
        is_required = requirement is True or (
            requirement == "when_present" and evidence_exists
        )
        pages = find_section_pages(
            document,
            section["patterns"],
            start_page,
            end_page,
        )
        if not pages and section.get("match_by_required_text", False):
            required_patterns = compile_patterns(section["required_text"])
            pages = [
                page.number
                for page in document.pages
                if start_page <= page.number <= end_page
                and all(
                    pattern.search(page_text(page))
                    for pattern in required_patterns
                )
            ]

        if not pages:
            if is_required:
                violations.append(
                    Violation(
                        None,
                        "document_structure",
                        f"Required section {section_id!r} was not found",
                        violation_id=f"structure.{part}.{section_id.replace('acknowledgements', 'acknowledgments')}.missing",
                    )
                )
            continue

        if requirement == "when_present" and not evidence_exists:
            violations.append(
                Violation(
                    pages[0],
                    "document_structure",
                    f"Section {section_id!r} exists but no corresponding content was found",
                )
            )

        if len(pages) > 1 and not section.get("allow_multiple", False):
            violations.append(
                Violation(
                    None,
                    "document_structure",
                    f"Section {section_id!r} appears on multiple pages: {pages}",
                )
            )

        page_number = pages[0]
        if page_number <= previous_page:
            violations.append(
                Violation(
                    page_number,
                    "document_structure",
                    f"Section {section_id!r} is out of order",
                    violation_id=f"structure.{part}.order.wrong",
                )
            )
        previous_page = max(previous_page, pages[-1])

        required_text = section.get("required_text", [])
        if required_text:
            verify_required_text(
                document.pages[page_number - 1],
                required_text,
                section_id,
                violations,
            )


def document_without_appendices(document: Document, rule: dict[str, Any]) -> Document:
    """Exclude appendix spans, retaining recognized thesis sections after them."""

    last_page = max((page.number for page in document.pages), default=0)
    starts = {section["id"]: find_section_pages(document, section["patterns"], 1, last_page)
              for section in rule["final_sections"]}
    appendix_starts = starts.get("appendices", [])
    if not appendix_starts:
        return document

    boundaries = {page for key, pages in starts.items() if key != "appendices" for page in pages}
    patterns = [section["patterns"] for section in rule["presentation_sections"]]
    patterns.extend([rule["main_content_markers"], rule["body"]["introduction_patterns"],
                     rule["body"]["conclusions_patterns"]])
    for section_patterns in patterns:
        boundaries.update(find_section_pages(document, section_patterns, 1, last_page))
    excluded = set()
    for start in appendix_starts:
        end = min((page for page in boundaries if page > start), default=last_page + 1)
        excluded.update(range(start, end))
    return Document([page for page in document.pages if page.number not in excluded],
                    document.outline, document.page_labels)


def caption_details(text: str) -> tuple[str, str, str] | None:
    """Recognize an initial caption, preserving composite IDs and excluding prose."""

    match = re.match(
        r"^\s*(cuadro|tabla|figura|ilustración)\s+"
        r"([A-Z0-9]+(?:\.\d+)*)\s*[:.]\s+(.+)$", text, re.I,
    )
    return match.groups() if match else None


def detect_conditional_content(
    document: Document,
    sections: list[dict[str, Any]],
    start_page: int,
) -> dict[str, bool]:
    """Detect content that makes a conditional presentation list mandatory."""

    pages = [page for page in document.pages if page.number >= start_page]
    evidence: dict[str, bool] = {}

    for section in sections:
        if section["required"] != "when_present":
            continue

        evidence_rule = section["evidence"]
        line_patterns = compile_patterns(evidence_rule.get("line_patterns", []))
        text_patterns = compile_patterns(evidence_rule.get("text_patterns", []))

        has_matching_line = any(
            pattern.search(line.text.strip())
            for page in pages
            for block in page.text_blocks
            for line in block.lines
            for pattern in line_patterns
            if not section["id"].startswith("list_of_")
            or section["id"] == "list_of_abbreviations"
            or caption_details(line.text) is not None
        )
        has_matching_text = any(
            pattern.search(page_text(page))
            for page in pages
            for pattern in text_patterns
        )
        has_section_content = False
        if evidence_rule.get("section_content", False):
            section_pages = find_section_pages(
                document, section["patterns"], 1, len(document.pages)
            )
            headings = compile_patterns(section["patterns"])
            has_section_content = any(
                line.text.strip()
                and not any(pattern.fullmatch(line.text.strip()) for pattern in headings)
                and not re.fullmatch(r"\d+|[ivxlcdm]+", line.text.strip(), re.IGNORECASE)
                for page_number in section_pages
                for block in document.pages[page_number - 1].text_blocks
                for line in block.lines
            )
        evidence[section["id"]] = bool(
            has_matching_line
            or has_matching_text
            or has_section_content
        )

    return evidence


def verify_body_order(document: Document, rule: dict[str, Any]) -> list[Violation]:
    """Check visible section ordering independently of numbering metadata."""

    introductions = find_section_pages(
        document, rule["body"]["introduction_patterns"], 1, len(document.pages)
    )
    conclusions = find_section_pages(
        document, rule["body"]["conclusions_patterns"], 1, len(document.pages)
    )
    if len(introductions) != 1 or len(conclusions) != 1:
        return []
    introduction, conclusion = introductions[0], conclusions[0]
    presentation_pages = [
        page for section in rule["presentation_sections"]
        for page in find_section_pages(document, section["patterns"], 1, len(document.pages))
    ]
    final_pages = [
        page for section in rule["final_sections"]
        for page in find_section_pages(document, section["patterns"], 1, len(document.pages))
    ]
    lower = max(presentation_pages, default=0)
    upper = min(final_pages, default=len(document.pages) + 1)
    misplaced_development = [
        entry.page_number for entry in document.outline
        if entry.level == 1
        and lower < entry.page_number < upper
        and entry.page_number not in {introduction, conclusion}
        and not introduction < entry.page_number < conclusion
    ]
    if conclusion < introduction or misplaced_development:
        return [Violation(
            conclusion if conclusion < introduction else misplaced_development[0],
            "document_structure",
            f"Body sections are out of order: introduction on page {introduction}, "
            f"conclusions on page {conclusion}; development must occur between them",
            violation_id="structure.body.order.wrong",
        )]
    return []


def verify_thesis_structure(
    document: Document,
    rule: dict[str, Any],
    main_content_start_page: int,
) -> VerificationResult:
    """Check title, presentation, body, and final thesis sections."""

    violations: list[Violation] = []
    if not document.pages:
        return VerificationResult(
            [Violation(None, "document_structure", "Document has no pages")]
        )

    title_rule = rule["title_page"]
    title_page_number = int(title_rule["physical_page"])
    if (
        title_rule.get("allow_preceding_blank_page", False)
        and document.pages[title_page_number - 1].is_blank
    ):
        title_page_number += 1
    if title_page_number > len(document.pages):
        violations.append(
            Violation(
                None, "document_structure", "Title page is missing",
                violation_id="structure.presentation.title_page.missing",
            )
        )
        title_page_is_valid = False
    else:
        title_page = document.pages[title_page_number - 1]
        text = page_text(title_page)
        has_title_text = any(
            re.search(pattern, text, re.IGNORECASE)
            for pattern in title_rule["required_text"]
        )
        other_patterns = [
            pattern
            for section in rule["presentation_sections"] + rule["final_sections"]
            for pattern in section["patterns"]
        ] + rule["body"]["introduction_patterns"] + rule["body"]["conclusions_patterns"]
        has_other_heading = any(
            pattern.fullmatch(line.text.strip())
            for pattern in compile_patterns(other_patterns)
            for block in title_page.text_blocks
            for line in block.lines
            if line.bounding_box[1] <= title_page.height * 0.5
        )
        has_title_elsewhere = any(
            all(
                re.search(pattern, page_text(page), re.IGNORECASE)
                for pattern in title_rule["required_text"]
            )
            for page in document.pages
            if page.number != title_page_number
        )
        if not has_title_text and has_other_heading and has_title_elsewhere:
            violations.append(Violation(
                title_page_number, "document_structure",
                "Title page is present elsewhere rather than at its expected position",
                violation_id="structure.order.wrong",
            ))
            title_page_is_valid = False
        elif not has_title_text and has_other_heading:
            violations.append(Violation(
                title_page_number, "document_structure",
                "Title page is missing: another thesis section occupies its expected page",
                violation_id="structure.presentation.title_page.missing",
            ))
            title_page_is_valid = False
        else:
            title_page_is_valid = verify_required_text(
                title_page, title_rule["required_text"], "title_page", violations
            )

    presentation_start = title_page_number + int(title_page_is_valid)
    presentation_end = main_content_start_page - 1
    content_evidence = detect_conditional_content(
        document_without_appendices(document, rule),
        rule["presentation_sections"],
        main_content_start_page,
    )
    if presentation_start > presentation_end:
        violations.append(
            Violation(
                None,
                "document_structure",
                "Presentation sections must appear before the main content",
                violation_id="structure.order.wrong",
            )
        )
    else:
        verify_ordered_sections(
            document,
            rule["presentation_sections"],
            presentation_start,
            presentation_end,
            violations,
            content_evidence,
        )

    introduction_pages = find_section_pages(
        document,
        rule["body"]["introduction_patterns"],
        1,
        len(document.pages),
    )
    if not introduction_pages:
        violations.append(
            Violation(
                None,
                "document_structure",
                "Required section 'introduction' was not found",
                violation_id="structure.body.introduction.missing",
            )
        )
    elif len(introduction_pages) > 1:
        violations.append(
            Violation(
                None,
                "document_structure",
                f"Section 'introduction' appears on multiple pages: {introduction_pages}",
            )
        )

    conclusions_pages = find_section_pages(
        document,
        rule["body"]["conclusions_patterns"],
        1,
        len(document.pages),
    )
    conclusions_page = conclusions_pages[0] if conclusions_pages else None
    if not conclusions_pages:
        violations.append(
            Violation(
                None,
                "document_structure",
                "Required section 'conclusions' was not found",
                violation_id="structure.body.conclusions.missing",
            )
        )
    elif len(conclusions_pages) > 1:
        violations.append(
            Violation(
                None,
                "document_structure",
                f"Section 'conclusions' appears on multiple pages: {conclusions_pages}",
            )
        )

    if conclusions_page is not None and introduction_pages:
        introduction_page = introduction_pages[0]
        development_sections = {
            entry.page_number
            for entry in document.outline
            if entry.level == 1
            and introduction_page < entry.page_number < conclusions_page
        }
        minimum = int(rule["body"]["minimum_development_sections"])
        if len(development_sections) < minimum and not verify_body_order(document, rule):
            violations.append(
                Violation(
                    None,
                    "document_structure",
                    (
                        "The body does not contain enough development "
                        "sections between introduction and conclusions"
                    ),
                    violation_id=(
                        "structure.body.development.missing"
                        if not development_sections else None
                    ),
                )
            )

    final_start = (conclusions_page + 1) if conclusions_page else main_content_start_page
    verify_ordered_sections(
        document,
        rule["final_sections"],
        final_start,
        len(document.pages),
        violations,
        part="final",
    )

    return VerificationResult(violations)


def section_ranges(document: Document, structure: dict[str, Any]) -> dict[str, list[tuple[int, int]]]:
    """Find preliminary section spans using the next section or body boundary."""

    starts = {
        section["id"]: find_section_pages(document, section["patterns"], 1, len(document.pages))
        for section in structure["presentation_sections"]
    }
    # Approval pages without titles are located by their required text.
    for section in structure["presentation_sections"]:
        if not starts[section["id"]] and section.get("match_by_required_text"):
            starts[section["id"]] = [
                page.number for page in document.pages
                if all(re.search(pattern, page_text(page), re.I) for pattern in section["required_text"])
            ]
    boundaries = {n for pages in starts.values() for n in pages}
    boundaries.update(find_section_pages(document, structure["main_content_markers"], 1, len(document.pages)))
    boundaries.update(entry.page_number for entry in document.outline)
    return {
        key: [(start, min((n for n in boundaries if n > start), default=len(document.pages) + 1) - 1)
              for start in pages]
        for key, pages in starts.items()
    }


def verify_structure_properties(document: Document, rule: dict[str, Any]) -> VerificationResult:
    """Apply optional properties of existing title, section, and body rules."""

    violations, uncertainties = [], []
    title_rule = rule["title_page"]
    sections = rule["presentation_sections"]
    section_fields = ("maximum_pages", "required_heading", "forbidden_headings",
                      "required_roles", "heading_order", "page_references")
    has_section_checks = any(section.get(key) is not None for section in sections for key in section_fields)
    chapter_rule = rule["body"].get("chapter_start")
    if not (title_rule.get("text_order") or has_section_checks
            or rule.get("additional_preliminary_sections") or chapter_rule):
        return VerificationResult([])

    if title_rule.get("text_order") == "prescribed":
        number = int(title_rule["physical_page"])
        if (number <= len(document.pages) and title_rule.get("allow_preceding_blank_page")
                and document.pages[number - 1].is_blank):
            number += 1
        if number > len(document.pages):
            uncertainties.append(Violation(None, "document_structure", "Title page unavailable for text-order checks"))
        else:
            text = page_text(document.pages[number - 1])
            position = 0
            for pattern in title_rule["required_text"]:
                match = re.search(pattern, text[position:], re.I)
                if match is None:
                    violations.append(Violation(number, "document_structure", f"Title-page text is missing or out of order: {pattern}"))
                    break
                position += match.end()

    ranges = section_ranges(document, rule)
    for section in sections:
        key = section["id"]
        for start, end in ranges[key]:
            page = document.pages[start - 1]
            lines = [line for block in page.text_blocks for line in block.lines]
            for line in lines:
                if any(re.fullmatch(pattern, line.text.strip(), re.I)
                       for pattern in section.get("forbidden_headings", [])):
                    violations.append(Violation(start, "document_structure", f"Section {key!r} must not have heading {line.text.strip()!r}"))
            for pattern in section.get("required_roles", []):
                if not re.search(pattern, page_text(page), re.I):
                    violations.append(Violation(start, "document_structure", f"Section {key!r} is missing a required tribunal role: {pattern}"))
            if section.get("required_heading") and not any(
                    re.fullmatch(section["required_heading"], line.text.strip(), re.I) for line in lines):
                violations.append(Violation(start, "document_structure", f"Section {key!r} must use its prescribed heading"))
            if section.get("maximum_pages") is not None:
                occupied = [p for p in document.pages if start <= p.number <= end
                            and any(not is_page_number_line(line, p) for block in p.text_blocks for line in block.lines)]
                if len(occupied) > section["maximum_pages"]:
                    violations.append(Violation(start, "document_structure", f"Section {key!r} occupies {len(occupied)} pages; maximum is {section['maximum_pages']}"))

        previous = 0
        for pattern in section.get("heading_order", []):
            pages = find_section_pages(document, [pattern], 1, len(document.pages))
            if pages:
                if min(pages) < previous:
                    violations.append(Violation(min(pages), "document_structure", f"Headings in section {key!r} are out of order"))
                previous = max(previous, min(pages))

    if rule.get("additional_preliminary_sections") == "after_prescribed":
        known_pages = {start for spans in ranges.values() for start, _ in spans}
        last = max(known_pages, default=0)
        for entry in document.outline:
            if entry.page_number < last and entry.page_number not in known_pages:
                violations.append(Violation(entry.page_number, "document_structure", f"Additional preliminary section {entry.title!r} must follow the prescribed sections"))

    if chapter_rule and chapter_rule.get("position") == "new_page":
        result = verify_chapter_starts(document, rule, chapter_rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)
    if any(section.get("page_references") for section in sections):
        # Import only here: index helpers also use the section-location functions.
        from index_verifier import verify_indexes
        result = verify_indexes(document, ranges, rule)
        violations.extend(result.violations)
        uncertainties.extend(result.uncertainties)
    return VerificationResult(violations, uncertainties)


def heading_text(text: str) -> str:
    """Normalize visible chapter numbering for comparison with bookmarks."""

    return re.sub(r"^(?:capítulo\s+)?(?:\d+(?:\.\d+)*|[ivxlcdm]+)[.:\s]+", "", text.strip(), flags=re.I).casefold()


def verify_chapter_starts(document: Document, structure: dict, rule: dict) -> VerificationResult:
    """Check visible bookmarked chapter starts for preceding body text."""

    violations, uncertainties = [], []
    starts = find_section_pages(document, structure["main_content_markers"], 1, len(document.pages))
    if not starts:
        return VerificationResult([], [Violation(None, "document_structure", "Main-content start unavailable for chapter checks")])
    finals = {n for section in structure["final_sections"]
              for n in find_section_pages(document, section["patterns"], starts[0], len(document.pages))}
    end = min(finals, default=len(document.pages) + 1)
    entries = [entry for entry in document.outline if entry.level == rule["outline_level"] and starts[0] <= entry.page_number < end]
    if not entries:
        uncertainties.append(Violation(None, "document_structure", "No chapter bookmarks available to identify chapter starts"))
    for entry in entries:
        page = document.pages[entry.page_number - 1]
        headings = [line for block in page.text_blocks for line in block.lines
                    if heading_text(line.text) == heading_text(entry.title)]
        if not headings:
            uncertainties.append(Violation(page.number, "document_structure", f"Visible heading for chapter {entry.title!r} could not be located"))
            continue
        largest_size = max((line.font_size or 0) for line in headings)
        heading_y = min(line.bounding_box[1] for line in headings if (line.font_size or 0) == largest_size)
        preceding_prose = [line for block in page.text_blocks for line in block.lines
                           if line.bounding_box[3] < heading_y
                           and line.bounding_box[1] >= rule["header_region_cm"] * 72 / 2.54
                           and line.bounding_box[2] - line.bounding_box[0] >= page.width * rule["minimum_prose_width_ratio"]
                           and len(line.text.strip()) >= 40]
        if preceding_prose:
            violations.append(Violation(page.number, "document_structure", f"Chapter {entry.title!r} begins after body text on the same page"))
    return VerificationResult(violations, uncertainties)
