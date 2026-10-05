"""Deterministic thesis-content and layout specification generation."""

from __future__ import annotations

import hashlib
import random

from configuration import GenerationConfig
from mutations import (
    EXHAUSTIVE_COMBINATION_COUNT,
    apply_mutations,
    labels_for,
    make_valid_layout,
    select_mutations,
)


GENERATOR_VERSION = 6

DEVELOPMENT_CHAPTER_TOPICS = (
    "Fundamentos de ejemplo",
    "Método simulado",
    "Desarrollo experimental",
    "Resultados ficticios",
    "Discusión ilustrativa",
    "Trabajo complementario",
)

SECTION_TOPICS = (
    "Contexto",
    "Objetivos",
    "Conceptos principales",
    "Procedimiento",
    "Datos de ejemplo",
    "Análisis ilustrativo",
    "Observaciones",
    "Síntesis",
)


def stable_seed(*parts: object) -> int:
    """Return a stable unsigned 64-bit seed for the supplied values."""
    material = ":".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def local_seed(global_seed: int, corpus_index: int) -> int:
    return stable_seed("thesis", global_seed, corpus_index)


def distributed_slots(
    count: int, section_slots: list[tuple[int, int]], rng: random.Random
) -> list[tuple[int, int]]:
    """Spread assets across sections before reusing a section."""
    result: list[tuple[int, int]] = []
    while len(result) < count:
        cycle = section_slots.copy()
        rng.shuffle(cycle)
        result.extend(cycle[: count - len(result)])
    return result


def generate_spec(
    config: GenerationConfig, corpus_index: int, rules: dict
) -> dict:
    thesis_seed = local_seed(config.seed, corpus_index)
    content_index = (
        (corpus_index - 1) // EXHAUSTIVE_COMBINATION_COUNT
    ) + 1
    content_seed = stable_seed(
        local_seed(config.seed, content_index), "content"
    )
    mutation_seed = stable_seed(config.seed, "mutation-selection")
    structure_rng = random.Random(stable_seed(content_seed, "structure"))
    optional_structure_rng = random.Random(
        stable_seed(content_seed, "optional-structure")
    )
    include_foreign_abstract = optional_structure_rng.random() < 0.5
    include_appendices = optional_structure_rng.random() < 0.5

    chapter_count = structure_rng.randint(
        config.min_chapters, config.max_chapters
    )
    chapters: list[dict] = []
    section_slots: list[tuple[int, int]] = []

    for chapter_number in range(1, chapter_count + 1):
        section_count = structure_rng.randint(
            config.min_sections, config.max_sections
        )
        if chapter_number == 1:
            chapter_role = "introduction"
            chapter_title = "Introducción"
        elif chapter_number == chapter_count:
            chapter_role = "conclusions"
            chapter_title = "Conclusiones"
        else:
            chapter_role = "development"
            chapter_title = DEVELOPMENT_CHAPTER_TOPICS[
                (chapter_number - 2) % len(DEVELOPMENT_CHAPTER_TOPICS)
            ]

        chapter = {
            "number": chapter_number,
            "role": chapter_role,
            "title": chapter_title,
            "sections": [],
        }
        for section_number in range(1, section_count + 1):
            paragraph_count = structure_rng.randint(
                config.min_paragraphs, config.max_paragraphs
            )
            paragraph_items = [
                {
                    "type": "paragraph",
                    "number": paragraph_number,
                    "seed": stable_seed(
                        content_seed,
                        "paragraph",
                        chapter_number,
                        section_number,
                        paragraph_number,
                    ),
                    "citation": (
                        chapter_number == 1
                        and section_number == 1
                        and paragraph_number == 1
                    ),
                }
                for paragraph_number in range(1, paragraph_count + 1)
            ]
            chapter["sections"].append(
                {
                    "number": section_number,
                    "title": SECTION_TOPICS[
                        (chapter_number + section_number - 2)
                        % len(SECTION_TOPICS)
                    ],
                    "paragraphs": paragraph_count,
                    "items": paragraph_items,
                }
            )
            section_slots.append((chapter_number, section_number))
        chapters.append(chapter)

    figure_count = structure_rng.randint(
        config.min_figures, config.max_figures
    )
    table_count = structure_rng.randint(config.min_tables, config.max_tables)

    placement_rng = random.Random(stable_seed(content_seed, "placement"))
    figure_slots = distributed_slots(figure_count, section_slots, placement_rng)
    table_slots = distributed_slots(table_count, section_slots, placement_rng)

    figures: list[dict] = []
    for number, (chapter_number, section_number) in enumerate(figure_slots, 1):
        figure = {
            "id": f"figure_{number:03d}",
            "seed": stable_seed(content_seed, "figure", number),
            "file": f"figures/figure_{number:03d}.png",
            "caption": f"Figura sintética de ejemplo {number}",
            "label": f"fig:synthetic-{number:03d}",
            "chapter": chapter_number,
            "section": section_number,
            "width_fraction": round(placement_rng.uniform(0.58, 0.82), 2),
        }
        figures.append(figure)
        chapters[chapter_number - 1]["sections"][section_number - 1][
            "items"
        ].append({"type": "figure", "id": figure["id"]})

    tables: list[dict] = []
    for number, (chapter_number, section_number) in enumerate(table_slots, 1):
        table_rng = random.Random(stable_seed(content_seed, "table", number))
        table = {
            "id": f"table_{number:03d}",
            "seed": stable_seed(content_seed, "table", number),
            "caption": f"Datos sintéticos del cuadro {number}",
            "label": f"tab:synthetic-{number:03d}",
            "chapter": chapter_number,
            "section": section_number,
            "rows": table_rng.randint(3, 7),
            "columns": table_rng.randint(3, 5),
        }
        tables.append(table)
        chapters[chapter_number - 1]["sections"][section_number - 1][
            "items"
        ].append({"type": "table", "id": table["id"]})

    for chapter in chapters:
        for section in chapter["sections"]:
            order_rng = random.Random(
                stable_seed(
                    content_seed,
                    "order",
                    chapter["number"],
                    section["number"],
                )
            )
            order_rng.shuffle(section["items"])

    base_layout = make_valid_layout(rules)
    mutation_ids = select_mutations(
        mutation_seed,
        corpus_index,
    )
    layout, mutations = apply_mutations(base_layout, mutation_ids)

    structure = {
        "presentation": {
            "initial_blank": False,
            "title_page": True,
            "dedication_acknowledgments": True,
            "approval_page": True,
            "table_of_contents": True,
            "spanish_abstract": True,
            "foreign_abstract": include_foreign_abstract,
            "list_of_tables": table_count > 0,
            "list_of_figures": figure_count > 0,
            "list_of_abbreviations": True,
        },
        "body": {
            "chapter_roles": [chapter["role"] for chapter in chapters],
        },
        "final": {
            "bibliography": True,
            "appendices": include_appendices,
            "final_blank": False,
        },
    }

    thesis_id = f"thesis_{corpus_index:04d}"
    return {
        "generator_version": GENERATOR_VERSION,
        "id": thesis_id,
        "corpus_index": corpus_index,
        "seed": thesis_seed,
        "content_seed": content_seed,
        "mutation_seed": mutation_seed,
        "title": f"Tesis sintética reproducible {corpus_index:04d}",
        "author": f"Autor Sintético {corpus_index:04d}",
        "year": config.year,
        "chapter_count": chapter_count,
        "sections_per_chapter": [
            len(chapter["sections"]) for chapter in chapters
        ],
        "paragraphs_per_section": [
            [section["paragraphs"] for section in chapter["sections"]]
            for chapter in chapters
        ],
        "figure_count": figure_count,
        "table_count": table_count,
        "chapters": chapters,
        "figures": figures,
        "tables": tables,
        "structure": structure,
        "layout": layout,
        "mutations": mutations,
        "labels": labels_for(mutations),
    }
