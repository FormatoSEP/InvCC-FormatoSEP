"""Check exhaustive coverage, seeded selection and isolated mutations."""

from copy import deepcopy
from collections import Counter
from itertools import combinations
import random
import unittest

from document_structure import make_valid_structure
from fixtures import rules
import mutations as m


class CaseTests(unittest.TestCase):
    """Exercise the case-selection contract without compiling documents."""

    def test_valid_case_has_the_requested_replication(self):
        self.assertEqual(m.generate_cases(2, 42).count(()), 2)

    def test_every_single_variant_is_represented(self):
        self.assertCountEqual([case[0] for case in m.generate_cases(1, 42)
                               if len(case) == 1], m.LOW_LEVEL_MUTATION_IDS)

    def test_every_combined_subset_has_equal_replication(self):
        expected = [subset for size in range(2, len(m.ERROR_GROUPS) + 1)
                    for subset in combinations(m.ERROR_GROUPS, size)]
        repeat = 2
        actual = Counter(tuple(item.split(".")[0] for item in case)
                         for case in m.generate_cases(repeat, 7) if len(case) > 1)
        self.assertEqual(actual, {subset: repeat for subset in expected})

    def test_only_implemented_catalog_ids(self):
        for case in m.generate_cases(1, 11):
            for identifier in case:
                self.assertIn(identifier, m.ERROR_NUMERIC_IDS)
                self.assertIn(identifier, m.LOW_LEVEL_MUTATION_IDS)

    def test_seed_reproduces_cases(self):
        self.assertEqual(m.generate_cases(2, 20), m.generate_cases(2, 20))

    def test_seed_changes_combined_variants(self):
        self.assertNotEqual(m.generate_cases(1, 1), m.generate_cases(1, 2))

    def test_counts_follow_exhaustive_wave_size(self):
        repeat = 2
        size = 1 + len(m.LOW_LEVEL_MUTATION_IDS) + (2 ** len(m.ERROR_GROUPS) - 1 - len(m.ERROR_GROUPS))
        self.assertEqual(len(m.generate_cases(repeat, 7)), size * repeat)

    def test_each_wave_covers_all_individual_errors_and_combinations(self):
        wave_size = len(m.generate_cases(1, 42))
        cases = m.generate_cases(3, 42)
        expected_subsets = [subset for size in range(2, len(m.ERROR_GROUPS) + 1)
                            for subset in combinations(m.ERROR_GROUPS, size)]
        for offset in range(0, len(cases), wave_size):
            wave = cases[offset:offset + wave_size]
            self.assertEqual(wave.count(()), 1)
            self.assertCountEqual([case[0] for case in wave if len(case) == 1], m.LOW_LEVEL_MUTATION_IDS)
            self.assertCountEqual([tuple(code.split('.')[0] for code in case)
                                   for case in wave if len(case) > 1], expected_subsets)

    def test_scenarios_are_not_assigned_in_fixed_order(self):
        cases = m.generate_cases(1, 42)
        sizes = [len(case) for case in cases]
        self.assertNotEqual(sizes, sorted(sizes))

    def test_invalid_repeat(self):
        for repeat in (0, -1):
            with self.subTest(repeat=repeat), self.assertRaises(ValueError):
                m.generate_cases(repeat)

    def test_removed_title_cannot_also_have_a_number(self):
        for seed in range(100):
            for case in m.generate_cases(2, seed):
                self.assertFalse({"structure.presentation.title_page.missing",
                                  "numbering.title.visible"}.issubset(case))

    def test_global_rng_is_untouched(self):
        state = random.getstate()
        m.generate_cases(2, 31)
        self.assertEqual(random.getstate(), state)

    def test_abbreviation_removal_is_disabled(self):
        self.assertNotIn("structure.presentation.list_of_abbreviations.missing",
                         m.LOW_LEVEL_MUTATION_IDS)


class MutationTests(unittest.TestCase):
    """Assert each mutation touches only its declared target."""

    def setUp(self):
        """Create fresh complete structures and valid layouts."""
        self.layout = m.make_valid_layout(rules(), seed=3)
        self.structure = make_valid_structure(include_foreign_abstract=True,
                                             has_tables=True, has_figures=True,
                                             include_appendices=True)

    def test_layout_mutations_are_isolated(self):
        for identifier, (section, key, value) in m.LAYOUT_MUTATIONS.items():
            with self.subTest(identifier=identifier):
                layout, structure = deepcopy(self.layout), deepcopy(self.structure)
                expected = deepcopy(layout)
                expected[section][key] = value
                m.apply_mutation(layout, structure, identifier, seed=9)
                self.assertEqual(layout, expected)
                self.assertEqual(structure, self.structure)

    def test_removals_are_isolated(self):
        for identifier, (section, block) in m.STRUCTURE_REMOVALS.items():
            with self.subTest(identifier=identifier):
                layout, structure = deepcopy(self.layout), deepcopy(self.structure)
                expected = deepcopy(structure)
                expected[section].remove(block)
                m.apply_mutation(layout, structure, identifier, seed=9)
                self.assertEqual(structure, expected)
                self.assertEqual(layout, self.layout)
                with self.assertRaises(ValueError):
                    m.apply_mutation(layout, structure, identifier, seed=9)

    def test_order_mutations_preserve_members_and_other_sections(self):
        for identifier, target in m.STRUCTURE_ORDER_TARGETS.items():
            with self.subTest(identifier=identifier):
                structure = deepcopy(self.structure)
                layout = deepcopy(self.layout)
                m.apply_mutation(layout, structure, identifier, seed=9)
                self.assertEqual(layout, self.layout)
                self.assertNotEqual(structure[target], self.structure[target])
                self.assertCountEqual(structure[target], self.structure[target])
                for section in structure.keys() - {target}:
                    self.assertEqual(structure[section], self.structure[section])
                if target == "presentation":
                    self.assertEqual(structure[target][0], "title_page")

    def test_unknown_mutation_is_rejected(self):
        with self.assertRaises(ValueError):
            m.apply_mutation(self.layout, self.structure, "unknown", seed=1)

    def test_shuffle_is_reproducible_and_non_mutating(self):
        original = ["a", "b", "c"]
        actual = m.shuffled_order(original, 2, "order")
        self.assertEqual(actual, m.shuffled_order(original, 2, "order"))
        self.assertNotEqual(actual, original)
        self.assertEqual(original, ["a", "b", "c"])

    def test_shuffle_rejects_short_lists(self):
        for values in ([], ["a"]):
            with self.assertRaises(ValueError):
                m.shuffled_order(values, 2, "order")
