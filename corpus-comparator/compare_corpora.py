"""Run configured comparisons and export a shared category-F1 chart across corpora."""

import argparse
from pathlib import Path

import yaml

from analysis import run_analysis
from main import compare_records
from plots import add_legend, grouped_bars, plt


def category_figure(evaluations, category_labels=None, note=""):
    """Use equal scales and consistent verifier colors in one panel per corpus."""
    codes = next(iter(evaluations.values()))["evaluated_codes"]
    models = list(next(iter(evaluations.values()))["models"])
    for evaluation in evaluations.values():
        if set(evaluation["evaluated_codes"]) != set(codes):
            raise ValueError("Corpora must use the same evaluated error codes")
        if set(evaluation["models"]) != set(models):
            raise ValueError("Corpora must compare the same verifiers")
    categories = sorted({code.split(".")[0] for code in codes})
    labels = category_labels or {}
    names = [labels.get(category, category).replace(" ", "\n", 1) for category in categories]
    figure, axes = plt.subplots(1, len(evaluations), squeeze=False, sharey=True,
                                figsize=(7 * len(evaluations), 5.2), layout="constrained")
    for axis, (corpus, evaluation) in zip(axes[0], evaluations.items()):
        values = {}
        for name in models:
            rows = {row["category"]: row["f1"] for row in evaluation["models"][name]["by_category"]}
            values[name] = [rows.get(category) for category in categories]
        grouped_bars(axis, names, values)
        axis.set_title(f"{corpus} ({evaluation['documents']} PDFs)")
        axis.set_ylabel("F1 (%)")
    add_legend(figure, axes[0, 0])
    title = "F1 por categoría, verificador y corpus"
    figure.suptitle(f"{title}\n{note}" if note else title)
    return figure


def main():
    """Preserve per-corpus results and export the combined chart in three formats."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", nargs=2, action="append", required=True, metavar=("NAME", "CONFIG"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--note", default="")
    args = parser.parse_args()
    if len({name for name, _ in args.corpus}) != len(args.corpus):
        parser.error("Corpus names must be unique")
    evaluations, sources, labels = {}, {}, {}
    for name, filename in args.corpus:
        config_path = Path(filename).resolve()
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        result, _, output = run_analysis(config_path)
        evaluations[name] = result
        sources[name] = str(output / "metrics.yaml")
        labels.update(config.get("category_labels", {}))
        truth = yaml.safe_load((config_path.parent / config["ground_truth"]).read_text(encoding="utf-8"))
        for verifier, report_path in config["reports"].items():
            report = yaml.safe_load((config_path.parent / report_path).read_text(encoding="utf-8"))
            comparison = compare_records(truth, report)
            path = output / f"{verifier.lower()}-comparison.out.yaml"
            path.write_text(yaml.safe_dump(comparison, allow_unicode=True, sort_keys=False), encoding="utf-8")
            print(name, verifier, result["models"][verifier]["micro"], flush=True)
    args.output.mkdir(parents=True, exist_ok=True)
    figure = category_figure(evaluations, labels, args.note)
    try:
        for extension in ("png", "svg", "pdf"):
            figure.savefig(args.output / f"category_f1_by_corpus.{extension}", dpi=300, facecolor="white")
    finally:
        plt.close(figure)
    summary = {"note": args.note, "metric_unit": "document × error code", "sources": sources,
               "corpora": {name: {"documents": result["documents"],
                                  "models": {verifier: {"overall": model["micro"], "categories": model["by_category"]}
                                             for verifier, model in result["models"].items()}}
                           for name, result in evaluations.items()}}
    (args.output / "summary.yaml").write_text(yaml.safe_dump(summary, allow_unicode=True, sort_keys=False), encoding="utf-8")


if __name__ == "__main__":
    main()
