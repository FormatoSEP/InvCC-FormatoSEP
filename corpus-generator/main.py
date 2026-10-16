#!/usr/bin/env python3
"""Command-line entry point for the synthetic thesis corpus generator."""

from __future__ import annotations

import argparse
import shutil
import sys

from corpus import generate_corpus


def main(argv: list[str] | None = None) -> int:
    """Parse command-line arguments and run corpus generation."""
    parser = argparse.ArgumentParser(
        description=(
            "Generate every individual error and combinations of error categories."
        )
    )
    parser.add_argument(
        "--repeat",
        type=int,
        default=1,
        help="number of complete corpus waves to generate",
    )
    parser.add_argument("--seed", type=int, help="random seed to reproduce variant selection")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    if shutil.which("latexmk") is None:
        parser.error("latexmk is required but was not found on PATH")
    try:
        return generate_corpus(args.repeat, seed=args.seed)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
