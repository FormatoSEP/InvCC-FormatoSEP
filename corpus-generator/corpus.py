"""Orchestrate flat, reproducible PDF corpus generation."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys
import tempfile

from assets import write_synthetic_png
from compiler import compile_thesis
from configuration import GenerationConfig
from ground_truth import row_from_metadata, write_csv as write_ground_truth_csv
from latex_renderer import render_thesis
from specification import generate_spec


def load_rules(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def prepare_output_directory(output_dir: Path, overwrite: bool) -> None:
    if output_dir.exists() and any(output_dir.iterdir()):
        if not overwrite:
            raise RuntimeError(
                f"output directory is not empty: {output_dir} "
                "(use --overwrite to replace it)"
            )
        resolved = output_dir.resolve()
        protected = {Path("/").resolve(), Path.cwd().resolve(), Path.home().resolve()}
        if resolved in protected:
            raise RuntimeError(f"refusing to remove protected directory: {resolved}")
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)


def generate_corpus(args: object) -> int:
    output_dir = getattr(args, "output_dir")
    template_path = getattr(args, "template")
    rules_path = getattr(args, "rules")
    count = getattr(args, "count")
    start_index = getattr(args, "start_index")
    overwrite = getattr(args, "overwrite")

    prepare_output_directory(output_dir, overwrite)
    template = template_path.read_text(encoding="utf-8")
    rules = load_rules(rules_path)
    config = GenerationConfig.from_namespace(args)
    indices = range(start_index, start_index + count)
    ground_truth_path = output_dir / "ground_truth.csv"
    ground_truth_rows: list[dict] = []
    write_ground_truth_csv(ground_truth_path, ground_truth_rows)
    failures: list[str] = []

    for position, corpus_index in enumerate(indices, 1):
        spec = generate_spec(config, corpus_index, rules)
        output_pdf = output_dir / f"{spec['id']}.pdf"
        print(f"[{position}/{count}] {spec['id']}: compiling...", flush=True)
        with tempfile.TemporaryDirectory(prefix=f"{spec['id']}-") as directory:
            document_dir = Path(directory)
            figures_dir = document_dir / "figures"
            figures_dir.mkdir()

            for figure in spec["figures"]:
                write_synthetic_png(
                    document_dir / figure["file"], figure["seed"]
                )

            (document_dir / "thesis.tex").write_text(
                render_thesis(template, spec), encoding="utf-8"
            )
            success, log = compile_thesis(document_dir, output_pdf)

        if success:
            ground_truth_rows.append(row_from_metadata(spec))
            write_ground_truth_csv(ground_truth_path, ground_truth_rows)
            print(f"[{position}/{count}] {spec['id']}: OK", flush=True)
        else:
            failures.append(spec["id"])
            log_tail = "\n".join(log.splitlines()[-20:])
            print(
                f"[{position}/{count}] {spec['id']}: FAILED\n{log_tail}",
                file=sys.stderr,
                flush=True,
            )

    if failures:
        print(
            "Corpus generation was not fully successful. Failed IDs: "
            + ", ".join(failures),
            file=sys.stderr,
        )
        return 1
    print(f"Corpus generated successfully in {output_dir}")
    return 0
