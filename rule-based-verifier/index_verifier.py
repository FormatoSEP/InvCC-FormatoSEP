"""Check contents and illustration-list references against PDF page labels."""

import re

from document_structure_verifier import find_section_pages, page_text
from models import Document, VerificationResult, Violation


def verify_indexes(document: Document, ranges: dict, structure: dict) -> VerificationResult:
    """Check index entries against PDF page labels and visible captions."""

    violations, uncertainties = [], []
    # PDF labels give logical page values without guessing physical offsets.
    from page_numbering_verifier import to_roman
    def label(number: int) -> str | None:
        """Return a logical label when the PDF defines one."""
        labels = [item for item in document.page_labels if item.start_page <= number]
        if not labels:
            return None
        item = max(labels, key=lambda item: item.start_page)
        value = item.first_page_number + number - item.start_page
        if item.style == "D":
            return item.prefix + str(value)
        if item.style in ("r", "R"):
            text = to_roman(value)
            return item.prefix + (text.upper() if item.style == "R" else text)
        return None

    sections = structure["presentation_sections"] + structure["final_sections"]
    contents_rule = next((section.get("page_references") for section in sections
                          if section["id"] == "table_of_contents"), None)
    for start, end in ranges.get("table_of_contents", []) if contents_rule else []:
        rule = contents_rule
        index_text = " ".join(page_text(page) for page in document.pages if start <= page.number <= end).casefold()
        if rule.get("include_title_page"):
            title_page = structure["title_page"]["physical_page"]
            if structure["title_page"].get("allow_preceding_blank_page") and document.pages[title_page - 1].is_blank:
                title_page += 1
            number = label(title_page)
            if number is None:
                uncertainties.append(Violation(start, "document_structure", "Title-page label unavailable for contents checks"))
            elif not any(re.search(pattern + r"[\s.]*" + re.escape(number.casefold()) + r"\b", index_text, re.I)
                         for pattern in rule["title_entry_patterns"]):
                violations.append(Violation(start, "document_structure", f"Contents must include the title page with logical page {number}"))
        for section in sections:
            if section["id"] == "table_of_contents":
                continue
            pages = find_section_pages(document, section["patterns"], 1, len(document.pages))
            if not pages:
                continue
            titles = [entry.title for entry in document.outline if entry.page_number == pages[0]
                      and any(re.fullmatch(pattern, entry.title, re.I) for pattern in section["patterns"])]
            if not titles:
                uncertainties.append(Violation(start, "document_structure", f"No stable title found for index entry {section['id']}"))
                continue
            title = titles[0].casefold()
            number = label(pages[0])
            if number is None:
                uncertainties.append(Violation(start, "document_structure", "PDF page labels unavailable for checking index page references"))
                break
            if not re.search(re.escape(title) + r"[\s.]*" + re.escape(number.casefold()) + r"\b", index_text):
                violations.append(Violation(start, "document_structure", f"Contents must list {titles[0]!r} with page {number}"))
    for section in structure["presentation_sections"]:
        if not section.get("page_references") or section["id"] not in ranges or not section["id"].startswith("list_of_"):
            continue
        patterns = section.get("evidence", {}).get("line_patterns", [])
        for start, end in ranges[section["id"]]:
            index_text = " ".join(page_text(page) for page in document.pages if start <= page.number <= end)
            for page in document.pages:
                if page.number <= end:
                    continue
                for block in page.text_blocks:
                    for line in block.lines:
                        if not any(re.search(pattern, line.text, re.I) for pattern in patterns):
                            continue
                        number = label(page.number)
                        match = re.match(r"\s*(\S+\s+[A-Z0-9IVX]+)\b", line.text, re.I)
                        if match and number is not None and not re.search(re.escape(match[1]) + r"\b.*?\b" + re.escape(number) + r"\b", index_text, re.I):
                            violations.append(Violation(start, "document_structure", f"List must reference {match[1]!r} on page {number}"))
                        elif number is None:
                            uncertainties.append(Violation(start, "document_structure", "PDF page labels unavailable for list page references"))
    return VerificationResult(violations, uncertainties)
