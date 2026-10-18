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

    def test_every_figure_has_png_svg_and_pdf_exports(self):
        """Vector and raster outputs share stable filenames and contain the proper formats."""
        from plots import export_figures, plt
        code = "margin.inner.too_small"
        result = evaluate(truth(expected_error(code, (1,))), {
            "first": report(document(violations=[finding(code, (1,))])), "second": report(document())}, [code], {code: 1})
        with tempfile.TemporaryDirectory() as temporary:
            files = export_figures(result, temporary)
            stems = {path.stem for path in files}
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
        finally:
            for figure in figures.values():
                plt.close(figure)
