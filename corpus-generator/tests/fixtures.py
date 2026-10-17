"""Shared rule and trace fixtures independent of the verifier."""

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def rules():
    """Load the generator's default rule configuration."""
    return yaml.safe_load((ROOT.parent / "sep-regulation.yaml").read_text())


def trace(directory, kinds=("title", "preliminary", "main", "main", "appendix"), spans=((3, 4),)):
    """Write physical shipout and paragraph markers from explicit expectations."""
    (directory / "thesis.gt").write_text("".join(
        f"{page}|{kind}\n" for page, kind in enumerate(kinds, 1)))
    (directory / "thesis.aux").write_text("".join(
        rf"\zref@newlabel{{gt:prose:{index}:{edge}}}{{\abspage{{{page}}}}}" + "\n"
        for index, span in enumerate(spans, 1)
        for edge, page in zip(("start", "end"), span)))


def metadata(*identifiers):
    """Describe one rendered paragraph without generating a PDF."""
    return {"id": "thesis_test", "violation_ids": list(identifiers),
            "structure": {"body": ["introduction"]},
            "chapters": [{"role": "introduction", "sections": [
                {"items": [{"type": "paragraph", "seed": 1}]}]}]}
