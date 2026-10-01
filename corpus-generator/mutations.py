"""Valid layout construction and controlled formatting mutations."""

from __future__ import annotations

from copy import deepcopy
import random


MUTATION_IDS = (
    "margin.inner.too_small",
    "margin.outer.too_small",
    "numbering.title.visible",
    "numbering.preliminary.wrong_style",
    "numbering.main.wrong_position",
)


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


def select_mutation(
    profile: str,
    valid_ratio: float,
    forced_mutation: str | None,
    mutation_seed: int,
) -> str | None:
    if forced_mutation is not None:
        return None if forced_mutation == "none" else forced_mutation
    if profile == "valid":
        return None

    rng = random.Random(mutation_seed)
    if rng.random() < valid_ratio:
        return None
    return MUTATION_IDS[rng.randrange(len(MUTATION_IDS))]


def apply_mutation(layout: dict, mutation_id: str | None) -> tuple[dict, list[dict]]:
    mutated = deepcopy(layout)
    if mutation_id is None:
        return mutated, []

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

    return mutated, [record]


def labels_for(mutations: list[dict]) -> dict[str, int]:
    violated_rules = {mutation["rule"] for mutation in mutations}
    return {
        "margin": int("margin" in violated_rules),
        "page_numbering": int("page_numbering" in violated_rules),
    }
