"""Optional real-LaTeX smoke test; never replaces the existing corpus."""

from pathlib import Path
import shutil
import tempfile
import unittest

import pymupdf

from assets import write_synthetic_png
from compiler import compile_thesis
from fixtures import ROOT, rules
from ground_truth import read_page_trace, record_from_metadata
from latex_renderer import render_thesis
from page_annotations import rendered_lines
from specification import generate_spec


@unittest.skipUnless(shutil.which("latexmk"), "latexmk is not installed")
class LatexIntegrationTests(unittest.TestCase):
    """Compare actual PDF pages against independently emitted LaTeX traces."""

    def test_long_roman_references_stay_inside_the_right_margin(self):
        """Reproduce a long Roman reference without importing the verifier."""
        spec = generate_spec(226, rules(), (
            "line_spacing.too_large", "numbering.main.wrong_style",
            "structure.presentation.order.wrong"), seed=0)
        template = (ROOT / "synthetic_template/thesis_template.tex").read_text()
        with tempfile.TemporaryDirectory(prefix="generator-roman-references-") as temporary:
            directory = Path(temporary)
            (directory / "figures").mkdir()
            for figure in spec["figures"]:
                write_synthetic_png(directory / figure["file"], figure["seed"])
            (directory / "thesis.tex").write_text(render_thesis(template, spec))
            destination = directory / "result.pdf"
            success, log = compile_thesis(directory, destination)
            self.assertTrue(success, log[-4000:])
            references = []
            with pymupdf.open(destination) as pdf:
                for page in pdf:
                    if not any(title in page.get_text() for title in
                               ("Índice", "Lista de Ilustraciones y Figuras", "Lista de Tablas")):
                        continue
                    for block in page.get_text("dict")["blocks"]:
                        if block["type"] != 0:
                            continue
                        for line in block["lines"]:
                            text = "".join(span["text"] for span in line["spans"])
                            if "xviii" in text:
                                references.append((page.rect.width - line["bbox"][2]) * 2.54 / 72)
            self.assertTrue(references, "fixture must include a long Roman reference")
            self.assertTrue(all(distance >= spec["layout"]["margins"]["outer_cm"] - .01
                                for distance in references), references)

    def test_compiled_pdf_and_trace_agree(self):
        spec = generate_spec(1, rules(), ("page_size.not_letter", "numbering.main.wrong_style"))
        template = (ROOT / "synthetic_template/thesis_template.tex").read_text()
        with tempfile.TemporaryDirectory(prefix="generator-integration-") as temporary:
            directory = Path(temporary)
            (directory / "figures").mkdir()
            for figure in spec["figures"]:
                write_synthetic_png(directory / figure["file"], figure["seed"])
            (directory / "thesis.tex").write_text(render_thesis(template, spec))
            destination = directory / "result.pdf"
            success, log = compile_thesis(directory, destination)
            self.assertTrue(success, log[-4000:])
            paragraph_count = sum(item["type"] == "paragraph"
                                  for chapter in spec["chapters"]
                                  for section in chapter["sections"] for item in section["items"])
            kinds, prose_pages = read_page_trace(directory / ".build", paragraph_count)
            with pymupdf.open(destination) as pdf:
                self.assertEqual(len(pdf), len(kinds))
                self.assertAlmostEqual(pdf[0].rect.width * 2.54 / 72, 21, places=2)
                self.assertTrue(all(pdf[page - 1].get_text().strip() for page in prose_pages))
            annotation = record_from_metadata(spec, directory / ".build", destination, rules())
            self.assertEqual(annotation["errors"][0], {"id": "page_size.not_letter", "scope": "document"})
            main_pages = [page for page, kind in kinds.items() if kind == "main"]
            self.assertEqual(annotation["errors"][1], {"id": "numbering.main.wrong_style",
                                                       "scope": "page", "pages": main_pages})
            lines = rendered_lines(destination, spec)
            self.assertEqual(set(lines), set(kinds))
            self.assertTrue(any(line["prose"] for page in lines.values() for line in page))
