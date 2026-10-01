"""Typed configuration shared by corpus-generation components."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GenerationConfig:
    seed: int
    year: int
    min_chapters: int
    max_chapters: int
    min_sections: int
    max_sections: int
    min_paragraphs: int
    max_paragraphs: int
    min_figures: int
    max_figures: int
    min_tables: int
    max_tables: int
    profile: str
    valid_ratio: float
    mutation_id: str | None

    @classmethod
    def from_namespace(cls, namespace: object) -> "GenerationConfig":
        return cls(
            seed=getattr(namespace, "seed"),
            year=getattr(namespace, "year"),
            min_chapters=getattr(namespace, "min_chapters"),
            max_chapters=getattr(namespace, "max_chapters"),
            min_sections=getattr(namespace, "min_sections"),
            max_sections=getattr(namespace, "max_sections"),
            min_paragraphs=getattr(namespace, "min_paragraphs"),
            max_paragraphs=getattr(namespace, "max_paragraphs"),
            min_figures=getattr(namespace, "min_figures"),
            max_figures=getattr(namespace, "max_figures"),
            min_tables=getattr(namespace, "min_tables"),
            max_tables=getattr(namespace, "max_tables"),
            profile=getattr(namespace, "profile"),
            valid_ratio=getattr(namespace, "valid_ratio"),
            mutation_id=getattr(namespace, "mutation_id"),
        )
