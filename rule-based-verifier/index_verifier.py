"""Check contents and illustration-list references against logical page numbers."""

import re

from document_structure_verifier import (
    caption_details, document_without_appendices, find_section_pages, section_name,
)
from models import Document, VerificationResult, Violation
from page_numbering_verifier import find_number_candidates, is_in_number_region, to_roman


def logical_page_label(document: Document, number: int, structure: dict) -> str | None:
    """Read PDF labels or visible numbers, respecting the hidden Roman title page."""

    title = structure["title_page"]["physical_page"]
    if (title <= len(document.pages) and structure["title_page"].get("allow_preceding_blank_page")
            and document.pages[title - 1].is_blank):
        title += 1
    if number == title:
        return "i"
    labels = [item for item in document.page_labels if item.start_page <= number]
    if labels:
        item = max(labels, key=lambda item: item.start_page)
        value = item.first_page_number + number - item.start_page
        if item.style == "D":
            return item.prefix + str(value)
        if item.style in ("r", "R"):
            text = to_roman(value)
            return item.prefix + (text.upper() if item.style == "R" else text)
        if not item.style and item.prefix:
            return item.prefix
    page = document.pages[number - 1]
    candidates = [line.text.strip() for line in find_number_candidates(page)
                  if is_in_number_region(line, page, "lower_roman")
                  or is_in_number_region(line, page, "arabic")]
    return candidates[0] if len(candidates) == 1 else None


def index_entries(document: Document, start: int, end: int, patterns: list[str]) -> list[tuple[str, str]]:
    """Reconstruct index rows by coordinates, joining wrapped titles."""

    entries = []
    pending = []
    for page in document.pages:
        if not start <= page.number <= end:
            continue
        rows: list[list] = []
        lines = sorted((line for block in page.text_blocks for line in block.lines),
                       key=lambda line: (line.bounding_box[1], line.bounding_box[0]))
        for line in lines:
            if rows and abs(rows[-1][0] - line.bounding_box[1]) <= 3:
                rows[-1][1].append(line)
            else:
                rows.append([line.bounding_box[1], [line]])
        for _, row in rows:
            text = " ".join(line.text.strip() for line in sorted(row, key=lambda line: line.bounding_box[0]))
            if any(re.fullmatch(pattern, text, re.I) for pattern in patterns):
                continue
            # A running page number is not an index entry.
            if re.fullmatch(r"[ivxlcdm]+|\d+", text, re.I):
                continue
            match = re.fullmatch(r"(.+?)(?:\s+|\.+\s*)([ivxlcdm]+|\d+)", text, re.I)
            if match:
                title = " ".join([*pending, match[1]])
                title = re.sub(r"\s*(?:\.\s*)+$", "", title).strip()
                entries.append((title, match[2]))
                pending = []
            else:
                pending.append(text)
    return entries


def section_titles(document: Document, section: dict, number: int) -> list[str]:
    """Find visible section titles even if the PDF has no corresponding bookmarks."""

    if section["id"] == "appendices":
        lines = [line.text.strip() for block in document.pages[number - 1].text_blocks for line in block.lines]
        for i, text in enumerate(lines):
            match = re.fullmatch(r"(?:apéndice|anexo)\s+([A-Z])", text, re.I)
            if match:
                names = [entry.title for entry in document.outline if entry.page_number == number
                         and not re.fullmatch(r"(?:apéndice|anexo)\s+[A-Z]", entry.title, re.I)]
                if not names and i + 1 < len(lines):
                    names = [lines[i + 1]]
                if names:
                    return [f"{match[1]}. {names[0]}"]
    titles = [entry.title for entry in document.outline if entry.page_number == number
              and any(re.fullmatch(pattern, entry.title, re.I) for pattern in section["patterns"])]
    if titles:
        return titles
    titles = [line.text.strip() for block in document.pages[number - 1].text_blocks for line in block.lines
              if any(re.fullmatch(pattern, line.text.strip(), re.I) for pattern in section["patterns"])]
    if not titles and section.get("match_by_required_text"):
        # A deliberately untitled approval page still has a conventional index name.
        titles = [pattern.strip("^$") for pattern in section["patterns"]
                  if not re.search(r"[\\()\[\]|?*+{}]", pattern.strip("^$"))]
    return list(dict.fromkeys(titles))


def verify_indexes(document: Document, ranges: dict, structure: dict) -> VerificationResult:
    """Check enabled section references without mistaking prose for captions."""

    violations, uncertainties = [], []
    sections = structure["presentation_sections"] + structure["final_sections"]
    contents = next((s for s in sections if s["id"] == "table_of_contents"), {})
    for start, end in ranges.get("table_of_contents", []) if contents.get("page_references") else []:
        rule = contents["page_references"]
        entries = index_entries(document, start, end, contents["patterns"])
        if rule.get("include_title_page"):
            if not any(any(re.fullmatch(pattern, title, re.I) for pattern in rule["title_entry_patterns"])
                       and label.casefold() == "i" for title, label in entries):
                violations.append(Violation(start, "document_structure", "El índice debe incluir la portada con la página lógica i"))
        for section in sections:
            if section["id"] == "table_of_contents":
                continue
            pages = [n for n, _ in ranges.get(section["id"], [])]
            if not pages:
                pages = find_section_pages(document, section["patterns"], 1, len(document.pages))
            if not pages:
                continue
            for page_number in pages:
                titles = section_titles(document, section, page_number)
                number = logical_page_label(document, page_number, structure)
                if not titles or number is None:
                    uncertainties.append(Violation(start, "document_structure", f"No se pudo identificar el título o la etiqueta de página de la entrada del índice {section_name(section['id'])!r}"))
                    continue
                for title in titles:
                    if not any(re.sub(r"\s+", "", title).casefold() == re.sub(r"\s+", "", entry).casefold()
                               and number.casefold() == label.casefold() for entry, label in entries):
                        violations.append(Violation(start, "document_structure", f"El índice debe incluir {title!r} con la página {number}"))

    caption_document = document_without_appendices(document, structure)
    for section in structure["presentation_sections"]:
        if not section.get("page_references") or not section["id"].startswith("list_of_"):
            continue
        patterns = section.get("evidence", {}).get("line_patterns", [])
        for start, end in ranges.get(section["id"], []):
            entries = index_entries(document, start, end, section["patterns"])
            seen = set()
            for page in caption_document.pages:
                if page.number <= end:
                    continue
                for block in page.text_blocks:
                    for line in block.lines:
                        details = caption_details(line.text)
                        if not details or not any(re.search(pattern, line.text, re.I) for pattern in patterns):
                            continue
                        kind, identifier, _ = details
                        identity = (kind.casefold(), identifier.casefold())
                        if identity in seen:
                            continue
                        seen.add(identity)
                        number = logical_page_label(document, page.number, structure)
                        if number is None:
                            uncertainties.append(Violation(start, "document_structure", f"No se pudo identificar la etiqueta de página de {kind} {identifier}"))
                            continue
                        found = False
                        for title, label in entries:
                            match = re.match(r"([A-Z0-9]+(?:\.\d+)*)(?:\.)?(?:\s|$)", title, re.I)
                            if match and match[1].casefold() == identifier.casefold() and label.casefold() == number.casefold():
                                found = True
                                break
                        if not found:
                            violations.append(Violation(start, "document_structure", f"La lista debe referenciar {kind} {identifier} en la página {number}"))
    return VerificationResult(violations, uncertainties)
