#!/usr/bin/env python3
"""Command-line entry point for the synthetic thesis corpus generator."""

from __future__ import annotations

import argparse
import shutil
import sys

from corpus import generate_corpus


def validate_args(
    args: argparse.Namespace, parser: argparse.ArgumentParser
) -> None:
    """Reject invalid arguments and missing external compiler dependencies."""
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    if shutil.which("latexmk") is None:
        parser.error("latexmk is required but was not found on PATH")


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""
    parser = argparse.ArgumentParser(
        description=(
            "Generate a reproducible corpus with one valid thesis and one "
            "thesis per implemented low-level error."
        )
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="number of complete single-error waves to generate",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse command-line arguments and run corpus generation."""
    parser = build_parser()
    args = parser.parse_args(argv)
    validate_args(args, parser)
    try:
        return generate_corpus(args.repeat)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
