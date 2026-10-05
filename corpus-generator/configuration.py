"""Typed configuration shared by corpus-generation components."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GenerationConfig:
    """Hold deterministic content-generation bounds and defaults."""

    seed: int = 0
    year: int = 2026
    min_chapters: int = 3
    max_chapters: int = 5
    min_sections: int = 2
    max_sections: int = 4
    min_paragraphs: int = 2
    max_paragraphs: int = 5
    min_figures: int = 0
    max_figures: int = 4
    min_tables: int = 0
    max_tables: int = 4
