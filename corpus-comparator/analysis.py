"""Load a reproducible experiment, calculate metrics and export analysis artifacts."""

import argparse
import hashlib
import importlib.metadata
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

import yaml

from metrics import evaluate

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shared.error_catalog import load_error_ids


def run_analysis(config_path="analysis.yaml", *, charts=True):
    """Resolve paths relative to config, validate inputs, and write metrics plus provenance."""
    config_path = Path(config_path).resolve()
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    base = config_path.parent
    paths = {"ground_truth": base / config["ground_truth"], "error_catalog": base / config["error_catalog"],
             **{f"report:{name}": base / path for name, path in config["reports"].items()}}
    reports = {name: yaml.safe_load(paths[f"report:{name}"].read_text(encoding="utf-8")) for name in config["reports"]}
    truth = yaml.safe_load(paths["ground_truth"].read_text(encoding="utf-8"))
    result = evaluate(truth, reports, config["evaluated_codes"], load_error_ids(paths["error_catalog"]),
                      config.get("uncertainty_categories", {}), neutral_cases=config.get("neutral_cases"))
    result["dataset_role"] = config["dataset_role"]
    result["ruleset"] = config["ruleset"]
    output = (base / config["output"]).resolve()
    input_paths = [config_path, *(path.resolve() for path in paths.values())]
    if any(path == output or output in path.parents for path in input_paths):
        raise ValueError("Keep analysis output separate from inputs")
    output.mkdir(parents=True, exist_ok=True)
    versions = {}
    for name in ("PyYAML", "matplotlib", "pandas", "nbclient"):
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    git = subprocess.run(["git", "rev-parse", "HEAD"], cwd=base, capture_output=True, text=True, check=False)
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=base, capture_output=True, text=True, check=False)
    manifest = {"dataset_role": config["dataset_role"], "ruleset": config["ruleset"],
                "git_commit": git.stdout.strip() if git.returncode == 0 else None,
                "working_tree_dirty": bool(dirty.stdout.strip()) if dirty.returncode == 0 else None,
                "python": sys.version.split()[0], "packages": versions,
                "inputs": {name: {"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                           for name, path in {"config": config_path, **paths}.items()},
                "evaluated_codes": result["evaluated_codes"],
                "notes": ["Absence means no detection only within explicitly declared scope.",
                          "General uncertainties abstain over their mapped category; confirmed codes take priority.",
                          "Recall and F1 include abstained positives as missed detections, never as true negatives.",
                          "Macro metrics average defined code scores; defined-code counts are included.",
                          "Uncoded violations are preserved, not assigned a code or counted as coded false positives.",
                          "Page metrics cover annotated page-scoped cases only; code false positives are evaluated separately.",
                          "A configuration label does not prove that both producers used the same PDFs and instructions."]}
    if config.get("neutral_cases"):
        manifest["neutral_cases"] = config["neutral_cases"]
        manifest["notes"].append("Neutral document/code cases are excluded identically for every verifier; neither detections nor absences count as correct or incorrect.")
    if config.get("rules_file"):
        path = (base / config["rules_file"]).resolve()
        manifest["inputs"]["rules_file"] = {"path": str(path), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
    if config.get("corpus_directory"):
        directory = base / config["corpus_directory"]
        pdfs = sorted(directory.glob("*.pdf"))
        if {path.stem for path in pdfs} != {record["document_id"] for record in truth}:
            raise ValueError("PDF inventory differs from ground truth")
        manifest["pdf_sha256"] = {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in pdfs}
    for name, value in (("metrics.yaml", result), ("manifest.yaml", manifest)):
        (output / name).write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False), encoding="utf-8")
    if charts:
        from plots import export_figures
        files = export_figures(result, output / "figures", config.get("category_labels"))
        manifest["figures"] = [str(path.relative_to(output)) for path in files]
        with ZipFile(output / "figures.zip", "w", compression=ZIP_DEFLATED) as bundle:
            for path in files:
                bundle.write(path, arcname=path.name)
        manifest["figure_bundle"] = "figures.zip"
        (output / "manifest.yaml").write_text(yaml.safe_dump(manifest, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return result, manifest, output


def main():
    """Run the same analysis as the notebook from an ordinary Python command."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", nargs="?", default=str(Path(__file__).with_name("analysis.yaml")))
    args = parser.parse_args()
    result, _, output = run_analysis(args.config)
    for name, model in result["models"].items():
        print(name, model["micro"])
    print(f"Analysis written to {output}")


if __name__ == "__main__":
    main()
