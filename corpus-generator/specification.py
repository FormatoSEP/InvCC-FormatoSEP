"""Deterministic thesis-content and layout specification generation."""

from __future__ import annotations

import hashlib
import random

from configuration import GenerationConfig
from document_structure import make_valid_structure
from mutations import (
    apply_mutations,
    labels_for,
    make_valid_layout,
    mutation_is_applicable,
)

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
    """Derive a reproducible per-thesis seed from the global seed and index."""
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
    config: GenerationConfig,
    corpus_index: int,
    rules: dict,
    mutation_id: str | None = None,
) -> dict:
    """Build one deterministic valid or singly mutated thesis specification."""
    thesis_seed = local_seed(config.seed, corpus_index)
    content_seed = stable_seed(thesis_seed, "content")
    mutation_seed = stable_seed(config.seed, "mutation-selection")
    structure_rng = random.Random(stable_seed(content_seed, "structure"))
    optional_structure_rng = random.Random(
        stable_seed(content_seed, "optional-structure")
    )
    advisor_recommends_foreign_abstract = optional_structure_rng.random() < 0.5
    include_appendices = optional_structure_rng.random() < 0.5
    if mutation_id == "structure.presentation.foreign_abstract.missing":
        advisor_recommends_foreign_abstract = True
    if mutation_id == "structure.final.order.wrong":
        include_appendices = True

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
    if mutation_id == "structure.presentation.list_of_figures.missing":
        figure_count = max(1, figure_count)
    if mutation_id == "structure.presentation.list_of_tables.missing":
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

    base_layout = make_valid_layout(rules)
    base_structure = make_valid_structure(
        foreign_abstract_required=advisor_recommends_foreign_abstract,
        has_tables=table_count > 0,
        has_figures=figure_count > 0,
        include_appendices=include_appendices,
    )
    mutation_ids = () if mutation_id is None else (mutation_id,)
    if mutation_id is not None and not mutation_is_applicable(
        mutation_id, base_structure
    ):
        raise ValueError(f"Mutation is not applicable: {mutation_id}")
    layout, structure, mutations = apply_mutations(
        base_layout,
        base_structure,
        mutation_ids,
        selection_seed=mutation_seed,
        corpus_index=corpus_index,
    )

    thesis_id = f"thesis_{corpus_index:04d}"
    return {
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
