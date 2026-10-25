"""Test reproducible content and conditional structural requirements."""

from copy import deepcopy
import random
import unittest

from fixtures import rules
from mutations import LOW_LEVEL_MUTATION_IDS, make_valid_layout
from specification import distributed_slots, generate_spec, stable_seed


class SpecificationTests(unittest.TestCase):
    """Check generated specifications before rendering or compilation."""

    def test_same_index_reproduces_entire_specification(self):
        self.assertEqual(generate_spec(1, rules()), generate_spec(1, rules()))

    def test_distinct_indices_change_identity_and_content(self):
        first, second = generate_spec(1, rules()), generate_spec(2, rules())
        self.assertEqual(first["id"], "thesis_0001")
        self.assertNotEqual(first["chapters"], second["chapters"])

    def test_seed_controls_content_and_is_reproducible(self):
        first = generate_spec(1, rules(), seed=42)
        self.assertEqual(first, generate_spec(1, rules(), seed=42))
        second = generate_spec(1, rules(), seed=43)
        self.assertEqual(first["id"], second["id"])
        self.assertNotEqual(first["chapters"], second["chapters"])

    def test_layout_mutation_does_not_reseed_content(self):
        first = generate_spec(1, rules(), seed=42)
        changed = generate_spec(1, rules(), ("margin.top.too_small",), seed=42)
        self.assertEqual(first["chapters"], changed["chapters"])
        self.assertNotEqual(first["layout"], changed["layout"])

    def test_generation_leaves_rules_and_global_rng_unchanged(self):
        config = rules()
        original, state = deepcopy(config), random.getstate()
        generate_spec(1, config)
        self.assertEqual(config, original)
        self.assertEqual(random.getstate(), state)

    def test_valid_layout_obeys_configured_bounds(self):
        config = rules()
        for seed in range(20):
            layout = make_valid_layout(config, seed=seed)
            for side in ("inner", "outer", "top", "bottom"):
                self.assertGreaterEqual(layout["margins"][f"{side}_cm"], config["margin"][side]["min"])
                self.assertLessEqual(layout["margins"][f"{side}_cm"], config["margin"][side]["max"])
            self.assertIn(layout["line_spacing"]["factor"], config["line_spacing"]["allowed_factors"])
            self.assertFalse(layout["numbering"]["title_visible"])

    def test_every_single_mutation_produces_a_specification(self):
        for identifier in LOW_LEVEL_MUTATION_IDS:
            with self.subTest(identifier=identifier):
                spec = generate_spec(1, rules(), (identifier,))
                self.assertEqual(spec["violation_ids"], [identifier])

    def test_lists_exist_iff_rendered_assets_exist(self):
        for index in range(1, 21):
            for mutations in ((), ("structure.body.development.missing",)):
                spec = generate_spec(index, rules(), mutations)
                for kind in ("tables", "figures"):
                    visible = any(spec["chapters"][asset["chapter"] - 1]["role"]
                                  in spec["structure"]["body"] for asset in spec[kind])
                    self.assertEqual(f"list_of_{kind}" in spec["structure"]["presentation"], visible)

    def test_missing_list_mutations_have_actual_content(self):
        for kind in ("tables", "figures"):
            identifier = f"structure.presentation.list_of_{kind}.missing"
            for index in range(1, 10):
                spec = generate_spec(index, rules(), (identifier,))
                self.assertTrue(spec[kind])
                self.assertNotIn(f"list_of_{kind}", spec["structure"]["presentation"])

    def test_final_reorder_forces_an_appendix(self):
        spec = generate_spec(2, rules(), ("structure.final.order.wrong",))
        self.assertEqual(spec["structure"]["final"], ["appendices", "bibliography"])

    def test_asset_references_match_chapter_and_section(self):
        spec = generate_spec(1, rules())
        for kind, item_type in (("figures", "figure"), ("tables", "table")):
            self.assertEqual(len({asset["id"] for asset in spec[kind]}), len(spec[kind]))
            for asset in spec[kind]:
                section = spec["chapters"][asset["chapter"] - 1]["sections"][asset["section"] - 1]
                self.assertIn({"type": item_type, "id": asset["id"]}, section["items"])

    def test_distribution_exhausts_slots_before_reusing(self):
        slots = [(1, 1), (1, 2), (2, 1)]
        result = distributed_slots(8, slots, random.Random(1))
        self.assertEqual(len(result), 8)
        self.assertCountEqual(result[:3], slots)
        self.assertCountEqual(result[3:6], slots)
        self.assertEqual(slots, [(1, 1), (1, 2), (2, 1)])

    def test_zero_assets_needs_no_slots(self):
        self.assertEqual(distributed_slots(0, [], random.Random(1)), [])

    def test_stable_seed_is_unsigned_and_repeatable(self):
        self.assertEqual(stable_seed("thesis", 1), stable_seed("thesis", 1))
        self.assertNotEqual(stable_seed("thesis", 1), stable_seed("thesis", 2))
        self.assertTrue(0 <= stable_seed("ñ", 2) < 2 ** 64)
