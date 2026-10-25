#!/usr/bin/env python3
"""Command-line entry point for the synthetic thesis corpus generator."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys

from corpus import DEFAULT_OUTPUT, generate_corpus


def main(argv: list[str] | None = None) -> int:
    """Parse command-line arguments and run corpus generation."""
    parser = argparse.ArgumentParser(
        description=(
            "Generate every isolated error and multi-category combinations in each wave."
        )
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="number of complete corpus waves (minimum: 1; default: %(default)s)",
    )
    parser.add_argument("--seed", type=int, help="seed for content, scenarios and error variants")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="new or empty output directory")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    if shutil.which("latexmk") is None:
        parser.error("latexmk is required but was not found on PATH")
    try:
        return generate_corpus(args.repeat, seed=args.seed, output_dir=args.output)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
