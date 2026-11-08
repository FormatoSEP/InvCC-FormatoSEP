"""Export summary figures as PNG, SVG and PDF."""

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import PercentFormatter
import numpy as np

COLORS = ["#176b87", "#dd8452", "#548235", "#9467bd"]


def grouped_bars(ax, labels, series, *, percent=True):
    """Compare series without displaying undefined metrics as zero."""
    positions = np.arange(len(labels))
    width = 0.8 / max(1, len(series))
    for index, (name, values) in enumerate(series.items()):
        x = positions - 0.4 + width / 2 + index * width
        heights = [value * (100 if percent else 1) if value is not None else 0 for value in values]
        ax.bar(x, heights, width, label=name, color=COLORS[index % len(COLORS)])
        for center, height, value in zip(x, heights, values):
            ax.annotate("N/A" if value is None else f"{height:.1f}" if percent else str(int(height)),
                        (center, height), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=9)
    ax.set_xticks(positions, labels)
    if percent:
        ax.set_ylim(0, 112)
        ax.set_ylabel("Porcentaje")
    else:
        maximum = max([height for container in ax.containers for height in container.datavalues] + [1])
        ax.set_ylim(0, maximum * 1.25)
        ax.set_ylabel("Casos tesis × código")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.2)
    ax.set_axisbelow(True)


def add_legend(figure, axis):
    """Place the legend below the plot without covering its values."""
    handles, labels = axis.get_legend_handles_labels()
    figure.legend(handles, labels, loc="outside lower center", ncols=min(4, len(labels)), frameon=False)


def confusion(axis, stats, title):
    """Compare ground truth with decisions, keeping abstentions separate."""
    counts = np.array([[stats["tn"], stats["fp"], stats["abstained_negative"]],
                       [stats["fn"], stats["tp"], stats["abstained_positive"]]])
    totals = counts.sum(axis=1, keepdims=True)
    proportions = np.divide(counts, totals, out=np.zeros_like(counts, dtype=float), where=totals != 0)
    axis.imshow(proportions, vmin=0, vmax=1, cmap="Blues", aspect="auto")
    for row in range(2):
        for column in range(3):
            percent = f"{proportions[row, column]:.1%}" if totals[row, 0] else "N/A"
            axis.text(column, row, f"{counts[row, column]}\n{percent}", ha="center", va="center",
                      color="white" if proportions[row, column] > .55 else "#182b3a")
    axis.set_xticks(range(3), ["No detectado", "Detectado", "Abstención"])
    axis.set_yticks(range(2), ["Error ausente", "Error presente"])
    axis.set_xlabel("Respuesta del verificador")
    axis.set_ylabel("Ground truth")
    axis.set_title(title)


def code_f1_figure(models, codes):
    """Rank error codes by mean defined F1, with missing scores shown in gray."""
    scores = {name: {row["code"]: row["f1"] for row in model["by_code"]}
              for name, model in models.items()}
    means = {}
    for code in codes:
        values = [rows[code] for rows in scores.values() if rows[code] is not None]
        means[code] = sum(values) / len(values) if values else -1
    ordered = sorted(codes, key=lambda code: (-means[code], code))
    values = np.array([[scores[name][code] for name in models] for code in ordered], dtype=float)
    colors = LinearSegmentedColormap.from_list(
        "error_f1", ["#c62828", "#fafafa", "#1565c0"]).with_extremes(bad="#dddddd")
    fig, axis = plt.subplots(figsize=(11, max(4, len(ordered) * .36)), layout="constrained")
    picture = axis.imshow(values, vmin=0, vmax=1, cmap=colors, aspect="auto")
    axis.set_xticks(range(len(models)), list(models))
    axis.set_yticks(range(len(ordered)), ordered, fontsize=9)
    for row in range(len(ordered)):
        for column in range(len(models)):
            value = values[row, column]
            axis.text(column, row, "N/A" if np.isnan(value) else f"{value:.1%}",
                      ha="center", va="center", fontsize=9,
                      color="white" if value < .2 or value > .8 else "black")
    fig.colorbar(picture, ax=axis, label="F1", format=PercentFormatter(xmax=1))
    order_label = ("Orden descendente por F1" if len(models) == 1 else
                   "Orden descendente por promedio de F1 disponible entre enfoques")
    axis.set_title(f"F1 por error específico\n{order_label}")
    return fig


def category_recall_figure(evaluation, category_labels=None):
    """Plot recall of exact error codes within each category, including abstained positives."""
    categories = sorted({code.split(".")[0] for code in evaluation["evaluated_codes"]})
    labels = category_labels or {}
    fig, ax = plt.subplots(figsize=(11, 4), layout="constrained")
    grouped_bars(ax, [labels.get(category, category) for category in categories], {
        name: [next(row["recall"] for row in model["by_category"] if row["category"] == category)
               for category in categories] for name, model in evaluation["models"].items()})
    ax.set_title("Recall por categoría")
    add_legend(fig, ax)
    return fig


def make_figures(evaluation, category_labels=None):
    """Summarize detection, category F1 and recall, and false alarms versus misses."""
    models = evaluation["models"]
    labels = category_labels or {}
    categories = sorted({code.split(".")[0] for code in evaluation["evaluated_codes"]})
    category_names = [labels.get(category, category) for category in categories]
    figures = {}

    fig, ax = plt.subplots(figsize=(9, 4), layout="constrained")
    grouped_bars(ax, ["Precisión", "Recall", "F1"], {
        name: [model["micro"][key] for key in ("precision", "recall", "f1")]
        for name, model in models.items()})
    ax.set_title("Resultados generales - conteos agregados de todos los códigos")
    add_legend(fig, ax)
    figures["overall_metrics"] = fig

    fig, axes = plt.subplots(1, len(models), figsize=(5.8 * len(models), 3.8),
                             squeeze=False, layout="constrained")
    for axis, (name, model) in zip(axes[0], models.items()):
        confusion(axis, model["micro"], name)
    fig.suptitle("Matriz de confusión general\nCasos tesis × código y porcentaje por fila")
    figures["confusion_global"] = fig

    fig, ax = plt.subplots(figsize=(11, 4), layout="constrained")
    grouped_bars(ax, category_names, {
        name: [next(row["f1"] for row in model["by_category"] if row["category"] == category)
               for category in categories] for name, model in models.items()})
    ax.set_title("F1 por categoría")
    add_legend(fig, ax)
    figures["category_metrics"] = fig
    figures["category_recall"] = category_recall_figure(evaluation, category_labels)
    figures["f1_by_code"] = code_f1_figure(models, evaluation["evaluated_codes"])

    fig, axes = plt.subplots(1, len(models), figsize=(7 * len(models), 4.5), squeeze=False,
                             sharey=True, layout="constrained")
    for ax, (name, model) in zip(axes[0], models.items()):
        rows = {row["category"]: row for row in model["by_category"]}
        grouped_bars(ax, category_names, {
            "Falsas alarmas": [rows[category]["fp"] for category in categories],
            "Errores no detectados": [rows[category]["fn"] + rows[category]["abstained_positive"]
                                     for category in categories]}, percent=False)
        ax.tick_params(axis="x", labelrotation=20)
        ax.set_title(name)
    maximum = max([height for axis in axes[0] for bars in axis.containers
                   for height in bars.datavalues] + [1])
    axes[0, 0].set_ylim(0, maximum * 1.25)
    fig.suptitle("Falsas alarmas y errores no detectados por categoría")
    add_legend(fig, axes[0, 0])
    figures["errors_by_category"] = fig
    return figures


def export_figures(evaluation, output, category_labels=None):
    """Save each summary in three formats and release figure resources."""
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
