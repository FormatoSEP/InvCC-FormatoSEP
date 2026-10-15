"""Select error combinations and apply controlled thesis mutations."""

from __future__ import annotations

import random
from itertools import combinations

import document_structure as structure
from error_catalog import load_error_ids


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
    # Disabled while a missing abbreviation list is not independently required.
    # "structure.presentation.list_of_abbreviations.missing": (
    #     "presentation",
    #     structure.LIST_OF_ABBREVIATIONS,
    # ),
    "structure.body.introduction.missing": ("body", structure.INTRODUCTION),
    "structure.body.development.missing": ("body", structure.DEVELOPMENT),
    "structure.body.conclusions.missing": ("body", structure.CONCLUSIONS),
    "structure.final.bibliography.missing": ("final", structure.BIBLIOGRAPHY),
}

ERROR_NUMERIC_IDS = load_error_ids()
# Only implemented mutations become generation cases. Catalog entries alone do not.
LOW_LEVEL_MUTATION_IDS = tuple(
    sorted(
        {*LAYOUT_MUTATIONS, *STRUCTURE_ORDER_TARGETS, *STRUCTURE_REMOVALS},
        key=ERROR_NUMERIC_IDS.__getitem__,
    )
)
ERROR_GROUPS = ("page_size", "margin", "line_spacing", "numbering", "structure")


def generate_cases(repeat: int, seed: int | None = None) -> list[tuple[str, ...]]:
    """Include every single error, then sample variants for multi-category subsets."""
    if repeat < 1:
        raise ValueError("repeat must be at least 1")
    rng = random.Random(seed)
    variants = {
        group: [identifier for identifier in LOW_LEVEL_MUTATION_IDS
                if identifier.partition(".")[0] == group]
        for group in ERROR_GROUPS
    }
    cases = []
    for _ in range(repeat):
        cases.append(())
        cases.extend((identifier,) for identifier in LOW_LEVEL_MUTATION_IDS)
        for size in range(2, len(ERROR_GROUPS) + 1):
            for groups in combinations(ERROR_GROUPS, size):
                selected = {group: rng.choice(variants[group])
                            for group in groups if group != "numbering"}
                if "numbering" in groups:
                    candidates = variants["numbering"]
                    # A removed title page cannot exhibit a visible page number.
                    if selected.get("structure") == "structure.presentation.title_page.missing":
                        candidates = [identifier for identifier in candidates
                                      if identifier != "numbering.title.visible"]
                    selected["numbering"] = rng.choice(candidates)
                cases.append(tuple(selected[group] for group in groups))
    return cases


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
            "inner_cm": float(margin["inner"]["min"]),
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
