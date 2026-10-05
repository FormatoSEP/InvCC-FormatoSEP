"""Valid layout construction and controlled formatting mutations."""

from __future__ import annotations

from copy import deepcopy
import random

import document_structure as structure


MUTATIONS_BY_GROUP = {
    "margin": (
        "margin.inner.too_small",
        "margin.outer.too_small",
    ),
    "numbering": (
        "numbering.title.visible",
        "numbering.preliminary.wrong_style",
        "numbering.main.wrong_position",
    ),
    "structure": (
        "structure.order.wrong",
        "structure.presentation.order.wrong",
        "structure.body.order.wrong",
        "structure.final.order.wrong",
        "structure.presentation.title_page.missing",
        "structure.presentation.dedication_acknowledgments.missing",
        "structure.presentation.approval_page.missing",
        "structure.presentation.table_of_contents.missing",
        "structure.presentation.spanish_abstract.missing",
        "structure.presentation.foreign_abstract.missing",
        "structure.presentation.list_of_tables.missing",
        "structure.presentation.list_of_figures.missing",
        "structure.presentation.list_of_abbreviations.missing",
        "structure.body.introduction.missing",
        "structure.body.development.missing",
        "structure.body.conclusions.missing",
        "structure.final.bibliography.missing",
    ),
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
    "structure.presentation.foreign_abstract.missing": (
        "presentation",
        structure.FOREIGN_ABSTRACT,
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

STRUCTURE_ORDER_TARGETS = {
    "structure.order.wrong": "part_order",
    "structure.presentation.order.wrong": "presentation",
    "structure.body.order.wrong": "body",
    "structure.final.order.wrong": "final",
}

ERROR_GROUPS = tuple(MUTATIONS_BY_GROUP)
GROUP_COMBINATIONS = tuple(
    tuple(
        group
        for bit, group in enumerate(ERROR_GROUPS)
        if mask & (1 << bit)
    )
    for mask in range(1 << len(ERROR_GROUPS))
)
EXHAUSTIVE_COMBINATION_COUNT = len(GROUP_COMBINATIONS)


def midpoint(bounds: dict) -> float:
    return round((float(bounds["min"]) + float(bounds["max"])) / 2, 2)


def make_valid_layout(rules: dict) -> dict:
    margin = rules["margin"]
    numbering = rules["page_numbering"]
    preliminary = numbering["preliminary_pages"]
    main = numbering["main_content"]

    return {
        "margins": {
            "inner_cm": float(margin["inner"]),
            "top_cm": midpoint(margin["top"]),
            "outer_cm": midpoint(margin["outer"]),
            "bottom_cm": midpoint(margin["bottom"]),
        },
        "numbering": {
            "title_visible": bool(numbering["title_page"]["visible_number"]),
            "preliminary_style": preliminary["style"],
            "preliminary_position": preliminary["position"],
            "preliminary_bottom_distance_cm": max(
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


def group_combination(corpus_index: int) -> tuple[str, ...]:
    """Return the exhaustive top-level error combination for an index."""
    return GROUP_COMBINATIONS[(corpus_index - 1) % EXHAUSTIVE_COMBINATION_COUNT]


def select_group_manifestation(
    group: str,
    selection_seed: int,
    corpus_index: int,
    document_structure: dict,
) -> str:
    """Select a reproducible random manifestation for one document."""
    options = tuple(
        mutation_id
        for mutation_id in MUTATIONS_BY_GROUP[group]
        if mutation_is_applicable(mutation_id, document_structure)
    )
    if not options:
        raise ValueError(f"No applicable mutations for group: {group}")
    rng = random.Random(f"{selection_seed}:{corpus_index}:{group}")
    return rng.choice(options)


def mutation_is_applicable(
    mutation_id: str, document_structure: dict
) -> bool:
    removal = STRUCTURE_REMOVALS.get(mutation_id)
    if removal is not None:
        section, block_id = removal
        return block_id in document_structure[section]
    target = STRUCTURE_ORDER_TARGETS.get(mutation_id)
    return target is None or len(document_structure[target]) > 1


def select_mutations(
    selection_seed: int,
    corpus_index: int,
    document_structure: dict,
) -> tuple[str, ...]:
    return tuple(
        select_group_manifestation(
            group,
            selection_seed,
            corpus_index,
            document_structure,
        )
        for group in group_combination(corpus_index)
    )


def shuffled_order(
    values: list[str], selection_seed: int, corpus_index: int, mutation_id: str
) -> list[str]:
    """Return a deterministic permutation that differs from the input."""
    if len(values) < 2:
        raise ValueError(f"Cannot reorder fewer than two blocks: {mutation_id}")
    shuffled = values.copy()
    rng = random.Random(
        f"{selection_seed}:{corpus_index}:{mutation_id}:block-order"
    )
    while shuffled == values:
        rng.shuffle(shuffled)
    return shuffled


def apply_mutations(
    layout: dict,
    document_structure: dict,
    mutation_ids: tuple[str, ...],
    *,
    selection_seed: int,
    corpus_index: int,
) -> tuple[dict, dict, list[dict]]:
    mutated_layout = deepcopy(layout)
    mutated_structure = deepcopy(document_structure)
    records: list[dict] = []

    for mutation_id in mutation_ids:
        margins = mutated_layout["margins"]
        numbering = mutated_layout["numbering"]

        if mutation_id == "margin.inner.too_small":
            expected = margins["inner_cm"]
            margins["inner_cm"] = 2.5
            record = {
                "id": mutation_id,
                "rule": "margin",
                "subrule": "inner",
                "scope": "all_pages",
                "expected": {"cm": expected},
                "actual": {"cm": margins["inner_cm"]},
            }
        elif mutation_id == "margin.outer.too_small":
            expected = margins["outer_cm"]
            margins["outer_cm"] = 1.5
            record = {
                "id": mutation_id,
                "rule": "margin",
                "subrule": "outer",
                "scope": "all_pages",
                "expected": {"cm": expected},
                "actual": {"cm": margins["outer_cm"]},
            }
        elif mutation_id == "numbering.title.visible":
            numbering["title_visible"] = True
            record = {
                "id": mutation_id,
                "rule": "page_numbering",
                "subrule": "title_page_visibility",
                "scope": "title_page",
                "expected": {"visible": False},
                "actual": {"visible": True},
            }
        elif mutation_id == "numbering.preliminary.wrong_style":
            expected = numbering["preliminary_style"]
            numbering["preliminary_style"] = "arabic"
            record = {
                "id": mutation_id,
                "rule": "page_numbering",
                "subrule": "preliminary_style",
                "scope": "preliminary_pages",
                "expected": {"style": expected},
                "actual": {"style": numbering["preliminary_style"]},
            }
        elif mutation_id == "numbering.main.wrong_position":
            expected = numbering["main_position"]
            numbering["main_position"] = "top_left"
            record = {
                "id": mutation_id,
                "rule": "page_numbering",
                "subrule": "main_position",
                "scope": "main_content",
                "expected": {"position": expected},
                "actual": {"position": numbering["main_position"]},
            }
        elif mutation_id in STRUCTURE_REMOVALS:
            section, block_id = STRUCTURE_REMOVALS[mutation_id]
            if block_id not in mutated_structure[section]:
                raise ValueError(
                    f"Cannot remove absent structure block: {block_id}"
                )
            mutated_structure[section].remove(block_id)
            record = {
                "id": mutation_id,
                "rule": "structure",
                "subrule": f"{section}.{block_id}",
                "scope": section,
                "expected": {"present": True},
                "actual": {"present": False},
            }
        elif mutation_id in STRUCTURE_ORDER_TARGETS:
            target = STRUCTURE_ORDER_TARGETS[mutation_id]
            expected = mutated_structure[target].copy()
            mutated_structure[target] = shuffled_order(
                expected,
                selection_seed,
                corpus_index,
                mutation_id,
            )
            scope = "document" if target == "part_order" else target
            subrule = "order" if target == "part_order" else f"{target}.order"
            record = {
                "id": mutation_id,
                "rule": "structure",
                "subrule": subrule,
                "scope": scope,
                "expected": {"order": expected},
                "actual": {"order": mutated_structure[target].copy()},
            }
        else:
            raise ValueError(f"Unknown mutation: {mutation_id}")

        records.append(record)

    return mutated_layout, mutated_structure, records


def labels_for(mutations: list[dict]) -> dict[str, int]:
    violated_rules = {mutation["rule"] for mutation in mutations}
    return {
        "margin": int("margin" in violated_rules),
        "page_numbering": int("page_numbering" in violated_rules),
        "structure": int("structure" in violated_rules),
    }
