"""Deterministic thesis-content and layout specification generation."""

from __future__ import annotations

import hashlib
import random

import document_structure as structure
from document_structure import make_valid_structure
from mutations import (
    STRUCTURE_ORDER_TARGETS,
    STRUCTURE_REMOVALS,
    apply_mutation,
    make_valid_layout,
)

YEAR = 2026
CHAPTER_RANGE = (3, 5)
SECTION_RANGE = (2, 4)
PARAGRAPH_RANGE = (2, 5)
FIGURE_RANGE = (0, 4)
TABLE_RANGE = (0, 4)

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


def remove_empty_content_lists(
    document_structure: dict,
    chapters: list[dict],
    tables: list[dict],
    figures: list[dict],
) -> None:
    """Omit table and figure lists when no corresponding content is rendered."""
    visible_roles = set(document_structure["body"])
    presentation = document_structure["presentation"]
    conditional_lists = (
        (structure.LIST_OF_TABLES, tables),
        (structure.LIST_OF_FIGURES, figures),
    )
    for block_id, items in conditional_lists:
        has_visible_items = any(
            chapters[item["chapter"] - 1]["role"] in visible_roles
            for item in items
        )
        if not has_visible_items and block_id in presentation:
            presentation.remove(block_id)


def generate_spec(
    corpus_index: int,
    rules: dict,
    mutation_ids: tuple[str, ...] = (),
    *,
    seed: int = 0,
) -> dict:
    """Build reproducible thesis content and apply the supplied error variants."""
    thesis_seed = stable_seed("thesis", seed, corpus_index)
    content_seed = stable_seed(thesis_seed, "content")
    structure_rng = random.Random(stable_seed(content_seed, "structure"))
    optional_structure_rng = random.Random(
        stable_seed(content_seed, "optional-structure")
    )
    include_foreign_abstract = optional_structure_rng.random() < 0.5
    include_appendices = optional_structure_rng.random() < 0.5
    removed_blocks = {STRUCTURE_REMOVALS[identifier][1] for identifier in mutation_ids
                      if identifier in STRUCTURE_REMOVALS}
    if any(STRUCTURE_ORDER_TARGETS.get(identifier) == "final" for identifier in mutation_ids):
        include_appendices = True

    chapter_count = structure_rng.randint(*CHAPTER_RANGE)
    chapters: list[dict] = []
    section_slots: list[tuple[int, int]] = []

    for chapter_number in range(1, chapter_count + 1):
        section_count = structure_rng.randint(*SECTION_RANGE)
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
            paragraph_count = structure_rng.randint(*PARAGRAPH_RANGE)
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

    figure_count = structure_rng.randint(*FIGURE_RANGE)
    table_count = structure_rng.randint(*TABLE_RANGE)
    if structure.LIST_OF_FIGURES in removed_blocks:
        figure_count = max(1, figure_count)
    if structure.LIST_OF_TABLES in removed_blocks:
        table_count = max(1, table_count)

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

    base_layout = make_valid_layout(rules, seed=thesis_seed)
    base_structure = make_valid_structure(
        include_foreign_abstract=include_foreign_abstract,
        has_tables=table_count > 0,
        has_figures=figure_count > 0,
        include_appendices=include_appendices,
    )
    for mutation_id in mutation_ids:
        apply_mutation(
            base_layout,
            base_structure,
            mutation_id,
            seed=thesis_seed,
        )
    remove_empty_content_lists(base_structure, chapters, tables, figures)

    thesis_id = f"thesis_{corpus_index:04d}"
    return {
        "id": thesis_id,
        "title": f"Tesis sintética reproducible {corpus_index:04d}",
        "author": f"Autor Sintético {corpus_index:04d}",
        "year": YEAR,
        "chapters": chapters,
        "figures": figures,
        "tables": tables,
        "structure": base_structure,
        "layout": base_layout,
        "violation_ids": list(mutation_ids),
    }
