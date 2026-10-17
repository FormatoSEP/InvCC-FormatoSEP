"""Check observable geometry using explicit synthetic line coordinates."""

import unittest
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch

import pymupdf

from fixtures import rules
from latex_renderer import make_paragraph
from page_annotations import (POINTS_PER_CM, normalized_letters,
                              observable_margin_pages, observable_spacing_pages, rendered_lines)


def lines(left=3.5, right=2.5, count=5, prose=True):
    """Build text lines on a fixed centimeter-based page frame."""
    unit = POINTS_PER_CM
    return [{"bbox": (left * unit, (3 + index * .5) * unit,
                       (21.59 - right) * unit, (3.3 + index * .5) * unit),
             "width": 21.59 * unit, "height": 27.94 * unit, "prose": prose}
            for index in range(count)]


class AnnotationTests(unittest.TestCase):
    """Distinguish applied mutations from observable infringements."""

    def test_normalization_handles_accents_ligatures_and_hyphens(self):
        self.assertEqual(normalized_letters("Árbol ofﬁce-\nTEXT 123"), "arbolofficetext")

    def test_small_inner_margin_is_observable(self):
        self.assertEqual(observable_margin_pages("margin.inner.too_small", {1, 2},
                         {1: lines(left=2), 2: lines()}, rules()), {1})

    def test_small_outer_margin_is_observable(self):
        self.assertEqual(observable_margin_pages("margin.outer.too_small", {1},
                         {1: lines(right=1.5)}, rules()), {1})

    def test_minimum_has_edge_tolerance(self):
        bound = rules()["margin"]["outer"]["min"]
        self.assertEqual(observable_margin_pages("margin.outer.too_small", {1},
                         {1: lines(right=bound - .025)}, rules()), set())

    def test_wide_margin_needs_enough_prose(self):
        pages = {1: lines(right=3.5), 2: lines(right=3.5, count=4),
                 3: lines(right=3.5, prose=False), 4: []}
        self.assertEqual(observable_margin_pages("margin.outer.too_large", set(pages), pages, rules()), {1})

    def test_short_lines_do_not_expose_a_wide_frame(self):
        self.assertEqual(observable_margin_pages("margin.outer.too_large", {1},
                         {1: lines(left=8, right=8)}, rules()), set())

    def test_spacing_counts_only_prose_and_only_requested_pages(self):
        minimum = rules()["line_spacing"]["minimum_pairs_per_group"] + 1
        pages = {1: lines(count=minimum), 2: lines(count=minimum - 1),
                 3: lines(count=minimum, prose=False), 4: lines(count=minimum)}
        self.assertEqual(observable_spacing_pages({1, 2, 3}, pages, rules()), {1})


class RenderedLineTests(unittest.TestCase):
    """Exercise source matching and number exclusion on independent PDF fixtures."""

    def setUp(self):
        """Provide one known source paragraph and explicit number baselines."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "lines.pdf"
        item = {"type": "paragraph", "seed": 7}
        self.prose = " ".join(make_paragraph(item).splitlines()[1].split()[:6])
        self.metadata = {"layout": {"numbering": {"preliminary_edge_distance_cm": 2.5,
                                                 "main_top_distance_cm": 3.0}},
                         "chapters": [{"sections": [{"items": [item, {"type": "figure"}]}]}]}

    def test_source_prose_is_distinct_from_headings_and_short_fragments(self):
        """Only sufficiently long exact source fragments count as prose."""
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=500, height=700)
            for y, text in ((150, self.prose), (200, "Independent heading"),
                            (250, "Figura 1: Sample"), (300, self.prose[:5]), (350, "12")):
                page.insert_text((40, y), text)
            pdf.new_page(width=600, height=800)
            pdf.save(self.path)
        pages = rendered_lines(self.path, self.metadata)
        self.assertEqual(list(pages), [1, 2])
        self.assertEqual(pages[2], [])
        self.assertEqual([item["prose"] for item in pages[1]], [True, False, False, False, False])
        for item in pages[1]:
            self.assertEqual((item["width"], item["height"]), (500, 700))
            x0, y0, x1, y1 = item["bbox"]
            self.assertAlmostEqual(x0, 40)
            self.assertLess(x0, x1)
            self.assertLess(y0, y1)

    def test_number_exclusion_uses_baseline_and_configured_edge_distances(self):
        """Roman/Arabic edge numbers are excluded, but body numbers remain."""
        with pymupdf.open() as pdf:
            page = pdf.new_page(width=500, height=700)
            page.insert_text((40, 3.0 * POINTS_PER_CM), "12")
            page.insert_text((240, 700 - 2.5 * POINTS_PER_CM), "iv")
            page.insert_text((40, 200), "12")
            pdf.save(self.path)
        items = rendered_lines(self.path, self.metadata)[1]
        self.assertEqual(len(items), 1)
        self.assertGreater(items[0]["bbox"][1], 180)

    def test_baseline_tolerance_does_not_hide_nearby_body_text(self):
        """The exclusion band is narrow rather than the entire margin region."""
        with pymupdf.open() as pdf:
            for delta in (0.009, 0.011):
                page = pdf.new_page(width=500, height=700)
                page.insert_text((40, (3.0 + delta) * POINTS_PER_CM), "12")
            pdf.save(self.path)
        pages = rendered_lines(self.path, self.metadata)
        self.assertEqual(len(pages[1]), 0)
        self.assertEqual(len(pages[2]), 1)

    def test_image_blocks_do_not_become_text_lines(self):
        """A page containing only a raster illustration has no text annotations."""
        image = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 2, 2), False)
        image.clear_with(255)
        with pymupdf.open() as pdf:
            page = pdf.new_page()
            page.insert_image(pymupdf.Rect(40, 40, 140, 140), stream=image.tobytes("png"))
            pdf.save(self.path)
        self.assertEqual(rendered_lines(self.path, self.metadata), {1: []})

    def test_whitespace_and_empty_spans_are_ignored(self):
        """Extraction artifacts cannot create empty annotations or missing-origin errors."""
        with patch("page_annotations.pymupdf.open") as open_pdf:
            page = Mock(number=0)
            open_pdf.return_value.__enter__.return_value.__iter__.return_value = [page]
            page.get_text.return_value = {"blocks": [{"type": 0, "lines": [
                {"spans": []}, {"spans": [{"text": "   "}]}]}]}
            self.assertEqual(rendered_lines(self.path, self.metadata), {1: []})
