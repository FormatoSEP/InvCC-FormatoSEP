"""Construct valid layouts and apply one controlled thesis mutation."""

from __future__ import annotations

import random

import document_structure as structure


LAYOUT_MUTATIONS = {
    "page_size.not_letter": ("page", "size", "a4paper"),
    "margin.inner.too_small": ("margins", "inner_cm", 3.0),
    "margin.inner.too_large": ("margins", "inner_cm", 4.0),
    "margin.outer.too_small": ("margins", "outer_cm", 1.5),
    "margin.outer.too_large": ("margins", "outer_cm", 3.1),
    "margin.top.too_small": ("margins", "top_cm", 2.0),
    "margin.top.too_large": ("margins", "top_cm", 3.5),
    "margin.bottom.too_small": ("margins", "bottom_cm", 2.0),
    "margin.bottom.too_large": ("margins", "bottom_cm", 3.5),
    "line_spacing.too_small": ("line_spacing", "factor", 1.0),
    "line_spacing.too_large": ("line_spacing", "factor", 2.25),
    "numbering.title.visible": ("numbering", "title_visible", True),
    "numbering.preliminary.wrong_style": (
        "numbering",
        "preliminary_style",
        "arabic",
    ),
    "numbering.preliminary.wrong_position": (
        "numbering",
        "preliminary_position",
        "top_center",
    ),
    "numbering.main.wrong_position": (
        "numbering",
        "main_position",
        "top_left",
    ),
    "numbering.main.wrong_style": (
        "numbering",
        "main_style",
        "lower_roman",
    ),
}

STRUCTURE_ORDER_TARGETS = {
    "structure.order.wrong": "part_order",
    "structure.presentation.order.wrong": "presentation",
    "structure.body.order.wrong": "body",
    "structure.final.order.wrong": "final",
}

STRUCTURE_REMOVALS = {
    "structure.presentation.title_page.missing": (
        "presentation",
        structure.TITLE_PAGE,
    ),
    "structure.presentation.dedication_acknowledgments.missing": (
        "presentation",
        structure.DEDICATION_ACKNOWLEDGMENTS,
    ),
    "structure.presentation.approval_page.missing": (
        "presentation",
        structure.APPROVAL_PAGE,
    ),
    "structure.presentation.table_of_contents.missing": (
        "presentation",
        structure.TABLE_OF_CONTENTS,
    ),
    "structure.presentation.spanish_abstract.missing": (
        "presentation",
        structure.SPANISH_ABSTRACT,
    ),
    "structure.presentation.list_of_tables.missing": (
        "presentation",
        structure.LIST_OF_TABLES,
    ),
    "structure.presentation.list_of_figures.missing": (
        "presentation",
        structure.LIST_OF_FIGURES,
    ),
    "structure.presentation.list_of_abbreviations.missing": (
        "presentation",
        structure.LIST_OF_ABBREVIATIONS,
    ),
    "structure.body.introduction.missing": ("body", structure.INTRODUCTION),
    "structure.body.development.missing": ("body", structure.DEVELOPMENT),
    "structure.body.conclusions.missing": ("body", structure.CONCLUSIONS),
    "structure.final.bibliography.missing": ("final", structure.BIBLIOGRAPHY),
}

ERROR_NUMERIC_IDS = {
    "page_size.not_letter": 1,
    "margin.inner.too_small": 2,
    "margin.inner.too_large": 3,
    "margin.outer.too_small": 4,
    "margin.outer.too_large": 5,
    "margin.top.too_small": 6,
    "margin.top.too_large": 7,
    "margin.bottom.too_small": 8,
    "margin.bottom.too_large": 9,
    "line_spacing.too_small": 10,
    "line_spacing.too_large": 11,
    "numbering.title.visible": 12,
    "numbering.preliminary.wrong_style": 13,
    "numbering.preliminary.wrong_position": 14,
    "numbering.main.wrong_position": 15,
    "numbering.main.wrong_style": 16,
    "structure.order.wrong": 17,
    "structure.presentation.order.wrong": 18,
    "structure.presentation.title_page.missing": 19,
    "structure.presentation.dedication_acknowledgments.missing": 20,
    "structure.presentation.approval_page.missing": 21,
    "structure.presentation.table_of_contents.missing": 22,
    "structure.presentation.spanish_abstract.missing": 23,
    "structure.presentation.list_of_tables.missing": 24,
    "structure.presentation.list_of_figures.missing": 25,
    "structure.presentation.list_of_abbreviations.missing": 26,
    "structure.body.order.wrong": 27,
    "structure.body.introduction.missing": 28,
    "structure.body.development.missing": 29,
    "structure.body.conclusions.missing": 30,
    "structure.final.order.wrong": 31,
    "structure.final.bibliography.missing": 32,
}
LOW_LEVEL_MUTATION_IDS = tuple(ERROR_NUMERIC_IDS)
GENERATION_CASES = (None, *LOW_LEVEL_MUTATION_IDS)


def midpoint(bounds: dict) -> float:
    """Return the rounded midpoint of numeric minimum and maximum bounds."""
    return round((float(bounds["min"]) + float(bounds["max"])) / 2, 2)


def make_valid_layout(rules: dict, *, seed: int) -> dict:
    """Create a seeded valid layout from the rule configuration."""
    margin = rules["margin"]
    line_spacing = rules["line_spacing"]
    numbering = rules["page_numbering"]
    preliminary = numbering["preliminary_pages"]
    main = numbering["main_content"]
    line_spacing_rng = random.Random(f"{seed}:line-spacing")

    return {
        "page": {
            "size": (
                f"paperwidth={rules['page_size']['width']}{rules['page_size']['unit']},"
                f"paperheight={rules['page_size']['height']}{rules['page_size']['unit']}"
            )
        },
        "margins": {
            "inner_cm": float(margin["inner"]),
            "top_cm": midpoint(margin["top"]),
            "outer_cm": float(margin["outer"]["min"]),
            "bottom_cm": midpoint(margin["bottom"]),
        },
        "line_spacing": {
            "factor": float(
                line_spacing_rng.choice(line_spacing["allowed_factors"])
            ),
        },
        "numbering": {
            "title_visible": bool(numbering["title_page"]["visible_number"]),
            "preliminary_style": preliminary["style"],
            "preliminary_position": preliminary["position"],
            "preliminary_edge_distance_cm": max(
                2.5, float(preliminary["minimum_bottom_distance"])
            ),
            "main_style": main["style"],
            "main_first_number": int(main["first_number"]),
            "main_position": main["position"],
            "main_top_distance_cm": max(
                2.5, float(main["minimum_top_distance"])
            ),
            "main_right_distance_cm": max(
                2.5, float(main["minimum_right_distance"])
            ),
        },
    }


def shuffled_order(values: list[str], seed: int, mutation_id: str) -> list[str]:
    """Return a deterministic permutation that differs from the input."""
    if len(values) < 2:
        raise ValueError(f"Cannot reorder fewer than two blocks: {mutation_id}")
    shuffled = values.copy()
    rng = random.Random(f"{seed}:{mutation_id}:block-order")
    while shuffled == values:
        rng.shuffle(shuffled)
    return shuffled


def apply_mutation(
    layout: dict,
    document_structure: dict,
    mutation_id: str,
    *,
    seed: int,
) -> None:
    """Apply one low-level mutation to a valid layout or structure in place."""
    layout_mutation = LAYOUT_MUTATIONS.get(mutation_id)
    if layout_mutation is not None:
        section, key, value = layout_mutation
        layout[section][key] = value
        return

    removal = STRUCTURE_REMOVALS.get(mutation_id)
    if removal is not None:
        section, block_id = removal
        if block_id not in document_structure[section]:
            raise ValueError(f"Cannot remove absent structure block: {block_id}")
        document_structure[section].remove(block_id)
        return

    order_target = STRUCTURE_ORDER_TARGETS.get(mutation_id)
    if order_target is not None:
        values = document_structure[order_target]
        if order_target == "part_order":
            document_structure[order_target] = [
                "body",
                "presentation",
                "final",
            ]
        elif order_target == "presentation":
            document_structure[order_target] = [
                values[0],
                *shuffled_order(values[1:], seed, mutation_id),
            ]
        else:
            document_structure[order_target] = shuffled_order(
                values, seed, mutation_id
            )
        return

    raise ValueError(f"Unknown mutation: {mutation_id}")
