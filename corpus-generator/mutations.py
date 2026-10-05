"""Valid layout construction and controlled formatting mutations."""

from __future__ import annotations

from copy import deepcopy
import random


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


def group_occurrence_index(group: str, corpus_index: int) -> int:
    """Count earlier active occurrences of a group in the exhaustive sequence."""
    completed_cycles, position = divmod(
        corpus_index - 1, EXHAUSTIVE_COMBINATION_COUNT
    )
    occurrences_per_cycle = sum(
        group in combination for combination in GROUP_COMBINATIONS
    )
    occurrences_before_position = sum(
        group in combination for combination in GROUP_COMBINATIONS[:position]
    )
    return (
        completed_cycles * occurrences_per_cycle
        + occurrences_before_position
    )


def select_group_manifestation(
    group: str, selection_seed: int, corpus_index: int
) -> str:
    """Select a reproducible, balanced manifestation for an active group."""
    options = MUTATIONS_BY_GROUP[group]
    occurrence = group_occurrence_index(group, corpus_index)
    block, position = divmod(occurrence, len(options))
    shuffled = list(options)
    random.Random(f"{selection_seed}:{group}:{block}").shuffle(shuffled)
    return shuffled[position]


def select_mutations(
    selection_seed: int,
    corpus_index: int,
) -> tuple[str, ...]:
    return tuple(
        select_group_manifestation(group, selection_seed, corpus_index)
        for group in group_combination(corpus_index)
    )


def apply_mutations(
    layout: dict, mutation_ids: tuple[str, ...]
) -> tuple[dict, list[dict]]:
    mutated = deepcopy(layout)
    records: list[dict] = []

    for mutation_id in mutation_ids:
        margins = mutated["margins"]
        numbering = mutated["numbering"]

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
        else:
            raise ValueError(f"Unknown mutation: {mutation_id}")

        records.append(record)

    return mutated, records


def labels_for(mutations: list[dict]) -> dict[str, int]:
    violated_rules = {mutation["rule"] for mutation in mutations}
    return {
        "margin": int("margin" in violated_rules),
        "page_numbering": int("page_numbering" in violated_rules),
    }
