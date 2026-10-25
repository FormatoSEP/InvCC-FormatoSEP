"""Generate a flat PDF corpus covering combinations of error categories."""

from __future__ import annotations

from pathlib import Path
import random
import sys
import tempfile

import yaml

from assets import write_synthetic_png
from compiler import compile_thesis
from ground_truth import record_from_metadata, write_yaml as write_ground_truth_yaml
from latex_renderer import render_thesis
from mutations import ERROR_GROUPS, generate_cases
from specification import generate_spec


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_TEMPLATE = PROJECT_ROOT / "synthetic_template" / "thesis_template.tex"
DEFAULT_RULES = PROJECT_ROOT.parent / "sep-regulation.yaml"
DEFAULT_OUTPUT = PROJECT_ROOT / "output" / "corpus"


def prepare_output_directory(output_dir: Path) -> None:
    """Create output only when no existing files would be overwritten."""
    if output_dir.exists() and any(output_dir.iterdir()):
        raise RuntimeError(f"output directory is not empty: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)


def generate_corpus(
    repeat: int,
    *,
    seed: int | None = None,
    output_dir: Path = DEFAULT_OUTPUT,
    template_path: Path = DEFAULT_TEMPLATE,
    rules_path: Path = DEFAULT_RULES,
) -> int:
    """Compile corpus waves and save their seed, scenarios and annotations."""
    if seed is None:
        seed = random.SystemRandom().randrange(2**63)
    cases = generate_cases(repeat, seed)
    total = len(cases)
    template = template_path.read_text(encoding="utf-8")
    rules = yaml.safe_load(rules_path.read_text(encoding="utf-8"))
    if not isinstance(rules, dict):
        raise ValueError("The YAML file must contain a mapping of rules")
    prepare_output_directory(output_dir)
    ground_truth_path = output_dir / "ground_truth.yaml"
    ground_truth_records: list[dict] = []
    failures: list[str] = []
    wave_size = len(cases) // repeat
    generation = {"seed": seed, "repeat": repeat, "documents_per_wave": wave_size,
                  "category_order": list(ERROR_GROUPS),
                  "documents": []}

    def save_progress() -> None:
        """Retain completed annotations and generation metadata if a later build fails."""
        write_ground_truth_yaml(ground_truth_path, ground_truth_records)
        (output_dir / "generation.yaml").write_text(
            yaml.safe_dump(generation, sort_keys=False, allow_unicode=True), encoding="utf-8")

    save_progress()

    for position, mutation_ids in enumerate(cases, 1):
        spec = generate_spec(position, rules, mutation_ids, seed=seed)
        groups = {identifier.partition(".")[0] for identifier in mutation_ids}
        scenario = "".join("1" if group in groups else "0" for group in ERROR_GROUPS)
        record = {"document_id": spec["id"], "scenario": scenario,
                  "replica": (position - 1) // wave_size + 1,
                  "errors": list(mutation_ids), "status": "pending"}
        generation["documents"].append(record)
        output_pdf = output_dir / f"{spec['id']}.pdf"
        print(f"[{position}/{total}] {spec['id']}: compiling...", flush=True)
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
                ground_truth_records.append(record_from_metadata(spec, document_dir / ".build", output_pdf, rules))

        record["status"] = "complete" if success else "failed"
        save_progress()

        if success:
            print(f"[{position}/{total}] {spec['id']}: OK", flush=True)
        else:
            failures.append(spec["id"])
            log_tail = "\n".join(log.splitlines()[-20:])
            print(
                f"[{position}/{total}] {spec['id']}: FAILED\n{log_tail}",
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
