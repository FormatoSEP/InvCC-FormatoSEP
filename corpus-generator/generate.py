#!/usr/bin/env python3
"""Command-line entry point for the synthetic thesis corpus generator."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys

from corpus import generate_corpus
from mutations import MUTATION_IDS


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = PROJECT_ROOT / "synthetic_template" / "thesis_template.tex"
DEFAULT_RULES = PROJECT_ROOT / "rules.json"


def validate_args(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    if args.count < 1:
        parser.error("--count must be at least 1")
    if args.start_index < 1:
        parser.error("--start-index must be at least 1")
    ranges = (
        ("chapters", args.min_chapters, args.max_chapters, 3),
        ("sections", args.min_sections, args.max_sections, 1),
        ("paragraphs", args.min_paragraphs, args.max_paragraphs, 1),
        ("figures", args.min_figures, args.max_figures, 0),
        ("tables", args.min_tables, args.max_tables, 0),
    )
    for name, minimum, maximum, lower_bound in ranges:
        if minimum < lower_bound or maximum < minimum:
            parser.error(
                f"invalid {name} range: expected {lower_bound} <= min <= max"
            )
    if not args.template.is_file():
        parser.error(f"template not found: {args.template}")
    if not args.rules.is_file():
        parser.error(f"rules snapshot not found: {args.rules}")
    if not 0.0 <= args.valid_ratio <= 1.0:
        parser.error("--valid-ratio must be between 0 and 1")
    if shutil.which("latexmk") is None:
        parser.error("latexmk is required but was not found on PATH")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a reproducible corpus of valid and deliberately mutated "
            "synthetic theses."
        )
    )
    parser.add_argument("--count", type=int, required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--start-index", type=int, default=1)
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--min-chapters", type=int, default=3)
    parser.add_argument("--max-chapters", type=int, default=5)
    parser.add_argument("--min-sections", type=int, default=2)
    parser.add_argument("--max-sections", type=int, default=4)
    parser.add_argument("--min-paragraphs", type=int, default=2)
    parser.add_argument("--max-paragraphs", type=int, default=5)
    parser.add_argument("--min-figures", type=int, default=0)
    parser.add_argument("--max-figures", type=int, default=4)
    parser.add_argument("--min-tables", type=int, default=0)
    parser.add_argument("--max-tables", type=int, default=4)
    parser.add_argument(
        "--output-dir", type=Path, default=PROJECT_ROOT / "output" / "corpus"
    )
    parser.add_argument("--template", type=Path, default=DEFAULT_TEMPLATE)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES)
    parser.add_argument(
        "--profile",
        choices=("valid", "mixed"),
        default="valid",
        help="valid produces no violations; mixed selects at most one per document",
    )
    parser.add_argument(
        "--valid-ratio",
        type=float,
        default=0.25,
        help="probability of a valid document under the mixed profile",
    )
    parser.add_argument(
        "--mutation-id",
        choices=("none", *MUTATION_IDS),
        help="force one mutation for every document (or force none)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="replace a non-empty output directory",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.output_dir = args.output_dir.resolve()
    args.template = args.template.resolve()
    args.rules = args.rules.resolve()
    validate_args(args, parser)
    try:
        return generate_corpus(args)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
