"""Verify optional chart exports without a display, thesis PDFs or network access."""

import importlib.util
from pathlib import Path
import tempfile
import unittest

from fixtures import document, expected_error, finding, report, truth
from metrics import evaluate


@unittest.skipUnless(importlib.util.find_spec("matplotlib"), "install analysis-requirements.txt for plot tests")
class PlotTests(unittest.TestCase):
    """Check all export formats, undefined scores and released figure resources."""

    def test_corpora_chart_preserves_model_order_and_undefined_f1(self):
        """Both panels use the same model order, scale and explicit missing values."""
        from compare_corpora import category_figure
        from plots import plt
        code = "margin.inner.too_small"
        first = evaluate(truth(expected_error(code)), {
            "Rule-based": report(document(violations=[finding(code)])),
            "Learning-based": report(document())}, [code], {code: 1})
        second = evaluate(truth(), {
            "Learning-based": report(document()), "Rule-based": report(document())}, [code], {code: 1})
        figure = category_figure({"Synthetic": first, "Real": second}, note="Partial ground truth")
        try:
            self.assertEqual(len(figure.axes), 2)
            self.assertEqual(list(figure.axes[0].containers[0].datavalues), [100])
            self.assertEqual(list(figure.axes[0].containers[1].datavalues), [0])
            self.assertEqual([text.get_text() for text in figure.axes[1].texts], ["N/A", "N/A"])
            self.assertEqual(figure.axes[0].get_ylim(), figure.axes[1].get_ylim())
            self.assertEqual(figure.axes[0].containers[0][0].get_facecolor(),
                             figure.axes[1].containers[0][0].get_facecolor())
            self.assertIn("Partial ground truth", figure._suptitle.get_text())
        finally:
            plt.close(figure)

    def test_corpora_chart_rejects_different_evaluation_scopes(self):
        """A chart must not silently compare different code sets or verifiers."""
        from compare_corpora import category_figure
        code = "margin.inner.too_small"
        result = evaluate(truth(), {"first": report(document())}, [code], {code: 1})
        other = {**result, "evaluated_codes": ["page_size.not_letter"]}
        with self.assertRaisesRegex(ValueError, "same evaluated error codes"):
            category_figure({"one": result, "two": other})
        other = {**result, "models": {"second": result["models"]["first"]}}
        with self.assertRaisesRegex(ValueError, "same verifiers"):
            category_figure({"one": result, "two": other})

    def test_every_figure_has_png_svg_and_pdf_exports(self):
        """Vector and raster outputs share stable filenames and contain the proper formats."""
        from plots import export_figures, plt
        code = "margin.inner.too_small"
        result = evaluate(truth(expected_error(code, (1,))), {
            "first": report(document(violations=[finding(code, (1,))])), "second": report(document())}, [code], {code: 1})
        with tempfile.TemporaryDirectory() as temporary:
            files = export_figures(result, temporary)
            stems = {path.stem for path in files}
            self.assertEqual(stems, {"overall_metrics", "confusion_global", "category_metrics", "category_recall", "f1_by_code", "errors_by_category"})
            for stem in stems:
                paths = {extension: Path(temporary) / f"{stem}.{extension}" for extension in ("png", "svg", "pdf")}
                self.assertTrue(paths["png"].read_bytes().startswith(b"\x89PNG"))
                self.assertIn("<svg", paths["svg"].read_text())
                self.assertTrue(paths["pdf"].read_bytes().startswith(b"%PDF-"))
            self.assertEqual(len(files), 3 * len(stems))
        self.assertEqual(plt.get_fignums(), [])

    def test_undefined_scores_remain_na_in_figures(self):
        """An all-negative case must not be displayed as perfect F1."""
        from plots import make_figures, plt
        code = "margin.inner.too_small"
        result = evaluate(truth(), {"test": report(document())}, [code], {code: 1})
        figures = make_figures(result)
        try:
            self.assertTrue(any(text.get_text() == "N/A" for axis in figures["overall_metrics"].axes for text in axis.texts))
            self.assertEqual([text.get_text() for text in figures["category_recall"].axes[0].texts], ["N/A"])
        finally:
            for figure in figures.values():
                plt.close(figure)

    def test_summary_has_one_average_and_separate_category_charts(self):
        """Category recall and F1 use separate charts without a macro comparison."""
        from plots import make_figures, plt
        code = "margin.inner.too_small"
        result = evaluate(truth(expected_error(code)), {"test": report(document())}, [code], {code: 1})
        figures = make_figures(result)
        try:
            self.assertEqual(len(figures["overall_metrics"].axes), 1)
            self.assertEqual(len(figures["category_metrics"].axes), 1)
            axis = figures["overall_metrics"].axes[0]
            self.assertEqual([tick.get_text() for tick in axis.get_xticklabels()], ["Precisión", "Recall", "F1"])
            self.assertEqual(figures["category_metrics"].axes[0].get_title(), "F1 por categoría")
            self.assertEqual(figures["category_recall"].axes[0].get_title(), "Recall por categoría")
        finally:
            for figure in figures.values():
                plt.close(figure)

    def test_missed_errors_include_positive_abstentions(self):
        """An abstained real error remains visible in the simplified error chart."""
        from plots import make_figures, plt
        code = "margin.inner.too_small"
        result = evaluate(truth(expected_error(code)), {
            "test": report(document(uncertainties=[finding(code)]))}, [code], {code: 1})
        figures = make_figures(result)
        try:
            axis = figures["errors_by_category"].axes[0]
            self.assertEqual(list(axis.containers[1].datavalues), [1])
            self.assertEqual(list(figures["category_recall"].axes[0].containers[0].datavalues), [0])
        finally:
            for figure in figures.values():
                plt.close(figure)

    def test_confusion_preserves_counts_and_row_percentages(self):
        """Every outcome stays in its ground-truth row, including abstentions."""
        from plots import confusion, plt
        fig, axis = plt.subplots()
        try:
            confusion(axis, {"tn": 6, "fp": 1, "abstained_negative": 3,
                             "fn": 2, "tp": 7, "abstained_positive": 1}, "test")
            self.assertEqual([text.get_text() for text in axis.texts],
                             ["6\n60.0%", "1\n10.0%", "3\n30.0%",
                              "2\n20.0%", "7\n70.0%", "1\n10.0%"])
        finally:
            plt.close(fig)

    def test_empty_confusion_row_has_undefined_percentages(self):
        """A row without cases has no fabricated percentage."""
        from plots import confusion, plt
        fig, axis = plt.subplots()
        try:
            confusion(axis, {"tn": 1, "fp": 0, "abstained_negative": 0,
                             "fn": 0, "tp": 0, "abstained_positive": 0}, "test")
            self.assertEqual([text.get_text() for text in axis.texts][3:], ["0\nN/A"] * 3)
        finally:
            plt.close(fig)

    def test_code_f1_ranks_mean_scores_and_places_undefined_last(self):
        """A common descending order uses both approaches, not the first column."""
        from plots import code_f1_figure, plt
        models = {
            "first": {"by_code": [{"code": code, "f1": value} for code, value in
                                  [("a", 1), ("b", .8), ("c", .4), ("d", None)]]},
            "second": {"by_code": [{"code": code, "f1": value} for code, value in
                                   [("a", 0), ("b", 1), ("c", None), ("d", None)]]}}
        fig = code_f1_figure(models, ["a", "b", "c", "d"])
        try:
            axis = fig.axes[0]
            self.assertEqual([tick.get_text() for tick in axis.get_yticklabels()], ["b", "a", "c", "d"])
            self.assertEqual([text.get_text() for text in axis.texts][-4:], ["40.0%", "N/A", "N/A", "N/A"])
            self.assertEqual(axis.images[0].get_clim(), (0, 1))
        finally:
            plt.close(fig)

    def test_code_f1_uses_red_zero_blue_perfect_and_gray_missing(self):
        """Color endpoints stay fixed regardless of the observed score range."""
        from matplotlib.colors import to_rgba
        from plots import code_f1_figure, plt
        fig = code_f1_figure({"test": {"by_code": [{"code": "a", "f1": .5}]}}, ["a"])
        try:
            colors = fig.axes[0].images[0].get_cmap()
            self.assertEqual(colors(0.0), to_rgba("#c62828"))
            self.assertEqual(colors(1.0), to_rgba("#1565c0"))
            self.assertEqual(tuple(colors.get_bad()), to_rgba("#dddddd"))
        finally:
            plt.close(fig)
