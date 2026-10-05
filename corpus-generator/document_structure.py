"""Canonical ordered blocks for a valid synthetic thesis."""

from __future__ import annotations


TITLE_PAGE = "title_page"
DEDICATION_ACKNOWLEDGMENTS = "dedication_acknowledgments"
APPROVAL_PAGE = "approval_page"
TABLE_OF_CONTENTS = "table_of_contents"
SPANISH_ABSTRACT = "spanish_abstract"
FOREIGN_ABSTRACT = "foreign_abstract"
LIST_OF_TABLES = "list_of_tables"
LIST_OF_FIGURES = "list_of_figures"
LIST_OF_ABBREVIATIONS = "list_of_abbreviations"

INTRODUCTION = "introduction"
DEVELOPMENT = "development"
CONCLUSIONS = "conclusions"

BIBLIOGRAPHY = "bibliography"
APPENDICES = "appendices"

PART_ORDER = ("presentation", "body", "final")


def make_valid_structure(
    *,
    foreign_abstract_required: bool,
    has_tables: bool,
    has_figures: bool,
    include_appendices: bool,
) -> dict[str, list[str]]:
    """Build the ordered blocks for a valid thesis and its optional content."""
    presentation = [
        TITLE_PAGE,
        DEDICATION_ACKNOWLEDGMENTS,
        APPROVAL_PAGE,
        TABLE_OF_CONTENTS,
        SPANISH_ABSTRACT,
    ]
    if foreign_abstract_required:
        presentation.append(FOREIGN_ABSTRACT)
    if has_tables:
        presentation.append(LIST_OF_TABLES)
    if has_figures:
        presentation.append(LIST_OF_FIGURES)
    presentation.append(LIST_OF_ABBREVIATIONS)

    final = [BIBLIOGRAPHY]
    if include_appendices:
        final.append(APPENDICES)

    return {
        "part_order": list(PART_ORDER),
        "presentation": presentation,
        "body": [INTRODUCTION, DEVELOPMENT, CONCLUSIONS],
        "final": final,
    }
