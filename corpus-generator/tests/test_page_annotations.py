"""Check observable geometry using explicit synthetic line coordinates."""

import unittest

from fixtures import rules
from page_annotations import (POINTS_PER_CM, normalized_letters,
                              observable_margin_pages, observable_spacing_pages)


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
