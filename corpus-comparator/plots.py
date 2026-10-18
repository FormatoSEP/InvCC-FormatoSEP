"""Build comparison figures and export each one as PNG, SVG and PDF."""

from pathlib import Path
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

COLORS = ["#176b87", "#dd8452", "#548235", "#9467bd"]


def figure_legend(figure, axis):
    """Reserve space below the figure so legends never obscure values or bars."""
    handles, labels = axis.get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=min(4, len(labels)), frameon=False, fontsize=9)


def grouped_bars(ax, labels, series, *, percent=True):
    """Draw comparable series, labeling undefined scores rather than treating them as zero."""
    positions = np.arange(len(labels))
    width = 0.8 / max(1, len(series))
    for index, (name, values) in enumerate(series.items()):
        x = positions - 0.4 + width / 2 + index * width
        heights = [value * (100 if percent else 1) if value is not None else 0 for value in values]
        ax.bar(x, heights, width, label=name, color=COLORS[index % len(COLORS)])
        for center, height, value in zip(x, heights, values):
            ax.annotate("N/A" if value is None else f"{height:.1f}" if percent else str(int(height)),
                        (center, height), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8)
    ax.set_xticks(positions, labels, rotation=20 if len(labels) > 3 else 0, ha="center")
    if percent:
        ax.set_ylim(0, 112)
        ax.set_ylabel("Porcentaje")
    else:
        ax.set_ylim(0, max([height for container in ax.containers for height in container.datavalues] + [1]) * 1.25)
        ax.set_ylabel("Unidades tesis/código")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)


def confusion(ax, stats, title):
    """Display absent/present truth against negative/positive/abstained predictions."""
    counts = np.array([[stats["tn"], stats["fp"], stats["abstained_negative"]],
                       [stats["fn"], stats["tp"], stats["abstained_positive"]]])
    totals = counts.sum(axis=1, keepdims=True)
    normalized = np.divide(counts, totals, out=np.zeros_like(counts, dtype=float), where=totals != 0)
    ax.imshow(normalized, vmin=0, vmax=1, cmap="Blues", aspect="auto")
    for row in range(2):
        for column in range(3):
            percent = f"{normalized[row, column]:.1%}" if totals[row, 0] else "N/A"
            ax.text(column, row, f"{counts[row, column]}\n{percent}", ha="center", va="center",
                    color="white" if normalized[row, column] > .55 else "#182b3a")
    ax.set_xticks(range(3), ["No detectado", "Detectado", "Abstención"])
    ax.set_yticks(range(2), ["Ausente", "Presente"])
    ax.set_ylabel("Ground truth")
    ax.set_title(title)


def make_figures(evaluation, category_labels=None):
    """Create data-driven global, category, code, location and paired comparisons."""
    labels = category_labels or {}
    models = evaluation["models"]
    categories = sorted({code.split(".")[0] for code in evaluation["evaluated_codes"]})
    figures = {}
    fig, axes = plt.subplots(1, 2, figsize=(12, 4), layout="constrained")
    for ax, average in zip(axes, ("micro", "macro")):
        grouped_bars(ax, ["Precisión", "Recall", "F1"], {
            name: [model[average][key] for key in ("precision", "recall", "f1")] for name, model in models.items()})
        ax.set_title(f"Promedio {average}")
    figure_legend(fig, axes[0])
    fig.suptitle("Detección de códigos · recall y F1 sobre todos los positivos\nMacro: promedio de métricas definidas por código")
    figures["overall_metrics"] = fig

    fig, axes = plt.subplots(1, 3, figsize=(17, 5), layout="constrained")
    for ax, key, title in zip(axes, ("precision", "recall", "f1"), ("Precisión", "Recall", "F1")):
        grouped_bars(ax, [labels.get(category, category) for category in categories], {
            name: [next(row[key] for row in model["by_category"] if row["category"] == category)
                   for category in categories] for name, model in models.items()})
        ax.set_title(title)
    figure_legend(fig, axes[0])
    figures["category_metrics"] = fig

    for category in [None, *categories]:
        fig, axes = plt.subplots(1, len(models), figsize=(5.4 * len(models), 3.5), squeeze=False, layout="constrained")
        for ax, (name, model) in zip(axes[0], models.items()):
            stats = model["micro"] if category is None else next(row for row in model["by_category"] if row["category"] == category)
            confusion(ax, stats, name)
        fig.suptitle(f"Matriz de confusión · {labels.get(category, category) if category else 'global'} · % por fila")
        suffix = re.sub(r"[^a-zA-Z0-9_-]", "_", category) if category else "global"
        figures[f"confusion_{suffix}"] = fig

    codes = evaluation["evaluated_codes"]
    heatmap = np.array([[next(row["f1"] for row in model["by_code"] if row["code"] == code)
                         for model in models.values()] for code in codes], dtype=float)
    fig, ax = plt.subplots(figsize=(11, max(4, len(codes) * .38)), layout="constrained")
    ax.set_facecolor("#eeeeee")
    picture = ax.imshow(heatmap, vmin=0, vmax=1, cmap="YlGnBu", aspect="auto")
    ax.set_xticks(range(len(models)), list(models))
    ax.set_yticks(range(len(codes)), codes, fontsize=9)
    for row in range(len(codes)):
        for column in range(len(models)):
            value = heatmap[row, column]
            ax.text(column, row, "N/A" if np.isnan(value) else f"{value:.1%}", ha="center", va="center",
                    fontsize=8, color="white" if value > .65 else "black")
    fig.colorbar(picture, ax=ax, label="F1")
    ax.set_title("F1 por código · N/A indica métrica indefinida")
    figures["f1_by_code"] = fig

    fig, axes = plt.subplots(1, len(models), figsize=(7 * len(models), 4.5), squeeze=False, layout="constrained")
    for ax, (name, model) in zip(axes[0], models.items()):
        grouped_bars(ax, [labels.get(category, category) for category in categories], {
            title: [next(row[key] for row in model["by_category"] if row["category"] == category) for category in categories]
            for key, title in (("fp", "FP"), ("fn", "FN decididos"), ("abstained_positive", "Positivos abstinentes"))}, percent=False)
        ax.set_title(name)
    figure_legend(fig, axes[0, 0])
    fig.suptitle("Errores y abstenciones sobre positivos por categoría")
    figures["errors_by_category"] = fig

    fig, ax = plt.subplots(figsize=(10, 4), layout="constrained")
    grouped_bars(ax, ["Cobertura de decisión", "Precisión", "Recall", "F1"], {
        name: [model["micro"][key] for key in ("coverage", "precision", "recall", "f1")]
        for name, model in models.items()})
    figure_legend(fig, ax)
    ax.set_title("Cobertura y desempeño · unidades tesis/código, no documentos")
    figures["coverage"] = fig

    fig, ax = plt.subplots(figsize=(12, 4.5), layout="constrained")
    grouped_bars(ax, ["Precisión páginas", "Recall páginas", "F1 páginas", "Exactitud todos", "Exactitud detectados"], {
        name: [model["localization"][key] for key in ("precision", "recall", "f1", "exact_all", "exact_detected")]
        for name, model in models.items()})
    figure_legend(fig, ax)
    ax.set_title("Localización · solo errores anotados con páginas; no incluye alcance documento")
    figures["localization"] = fig

    fig, ax = plt.subplots(figsize=(10, 4), layout="constrained")
    grouped_bars(ax, ["Sin errores", "Error individual", "Errores combinados"], {
        name: [row["f1"] for row in model["by_complexity"]] for name, model in models.items()})
    ax.set_title("F1 por complejidad · sin positivos ni detecciones, F1 es N/A")
    figure_legend(fig, ax)
    figures["complexity"] = fig

    pairs = list(dict.fromkeys((row["first"], row["second"]) for row in evaluation["paired"]))
    for index, (first, second) in enumerate(pairs, 1):
        rows = [row for row in evaluation["paired"] if (row["first"], row["second"]) == (first, second) and row["category"] != "all"]
        fig, ax = plt.subplots(figsize=(12, 4.5), layout="constrained")
        grouped_bars(ax, [labels.get(row["category"], row["category"]) for row in rows], {
            f"Solo {first}": [row["only_first"] for row in rows],
            f"Solo {second}": [row["only_second"] for row in rows],
            "Ninguno": [row["neither"] for row in rows],
            "Con abstención": [row["with_abstention"] for row in rows]}, percent=False)
        ax.set_title("Comparación pareada · aciertos de ambos omitidos para mostrar desacuerdos")
        figure_legend(fig, ax)
        figures[f"paired_{index}"] = fig
    return figures


def export_figures(evaluation, output, category_labels=None):
    """Save all formats with stable names, closing figures even after an export error."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    files = []
    with plt.rc_context({"font.family": "DejaVu Sans", "svg.hashsalt": "formatosep-analysis"}):
        figures = make_figures(evaluation, category_labels)
        try:
            for name, figure in figures.items():
                for extension in ("png", "svg", "pdf"):
                    path = output / f"{name}.{extension}"
                    metadata = {"CreationDate": None, "ModDate": None} if extension == "pdf" else {"Date": None} if extension == "svg" else None
                    figure.savefig(path, dpi=300, facecolor="white", metadata=metadata)
                    files.append(path)
        finally:
            for figure in figures.values():
                plt.close(figure)
    return files
