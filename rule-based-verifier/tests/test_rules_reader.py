"""Check YAML inheritance and normalization without extracting or verifying PDFs."""

from copy import deepcopy
import os
from pathlib import Path
import tempfile
import unittest

import yaml

from rules_reader import load_rules, merge_rules

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class RulesReaderTests(unittest.TestCase):
    """Keep inherited properties, explicit overrides and profile loads independent."""

    def setUp(self) -> None:
        """Create a temporary profile tree for each inheritance scenario."""

        directory = tempfile.TemporaryDirectory(prefix="rule-profiles-")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def write_rules(self, name: str, rules: object) -> Path:
        """Write test YAML without using the production rule-merging implementation."""

        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(rules, allow_unicode=True, sort_keys=False), encoding="utf-8")
        return path

    def test_loads_mapping_without_inheritance(self) -> None:
        """A plain profile is returned without adding unrelated checks."""

        rules = {"margin": {"unit": "cm", "inner": {"min": 3.5, "max": 3.5}}}
        path = self.write_rules("rules.yaml", rules)
        self.assertEqual(load_rules(path), rules)
        self.assertEqual(load_rules(str(path)), rules)

    def test_partial_nested_override_retains_other_parent_properties(self) -> None:
        """Overriding a maximum must not discard its inherited minimum or units."""

        self.write_rules("parent.yaml", {"margin": {"unit": "cm", "inner": {"min": 3.5, "max": 3.5},
                                                   "outer": {"min": 2.5, "max": 3.0}}})
        child = self.write_rules("child.yaml", {"extends": "parent.yaml", "margin": {"inner": {"max": 4.0}}})
        self.assertEqual(load_rules(child), {"margin": {
            "unit": "cm", "inner": {"min": 3.5, "max": 4.0}, "outer": {"min": 2.5, "max": 3.0},
        }})

    def test_child_adds_categories_without_discarding_parent(self) -> None:
        """New requirements coexist with inherited ones instead of replacing the profile."""

        self.write_rules("parent.yaml", {"margin": {"unit": "cm"}})
        child = self.write_rules("child.yaml", {"extends": "parent.yaml", "typography": {"minimum_body_lines": 5}})
        self.assertEqual(load_rules(child), {"margin": {"unit": "cm"}, "typography": {"minimum_body_lines": 5}})

    def test_multilevel_inheritance_uses_nearest_override(self) -> None:
        """A grandchild can override its parent while retaining grandparent defaults."""

        self.write_rules("base.yaml", {"margin": {"unit": "cm", "inner": {"min": 3.5, "max": 3.5}}})
        self.write_rules("middle.yaml", {"extends": "base.yaml", "margin": {"inner": {"max": 4.0}}})
        child = self.write_rules("child.yaml", {"extends": "middle.yaml", "margin": {"inner": {"max": 4.5}}})
        self.assertEqual(load_rules(child), {"margin": {"unit": "cm", "inner": {"min": 3.5, "max": 4.5}}})

    def test_lists_are_replaced_not_appended(self) -> None:
        """The child's permitted values and patterns replace their parent lists."""

        self.write_rules("parent.yaml", {"line_spacing": {"allowed_factors": [1.5, 2.0], "tolerance": 0.15}})
        child = self.write_rules("child.yaml", {"extends": "parent.yaml", "line_spacing": {"allowed_factors": [2.0]}})
        self.assertEqual(load_rules(child), {"line_spacing": {"allowed_factors": [2.0], "tolerance": 0.15}})

    def test_explicit_empty_list_false_zero_and_null_are_preserved(self) -> None:
        """Explicit overrides must not be treated as missing because they are falsy."""

        parent = {"checks": {"items": [1], "visible": True, "tolerance": 1}, "line_spacing": {"consistent": True}}
        self.write_rules("parent.yaml", parent)
        child = self.write_rules("child.yaml", {"extends": "parent.yaml", "checks": {
            "items": [], "visible": False, "tolerance": 0}, "line_spacing": None})
        self.assertEqual(load_rules(child), {"checks": {"items": [], "visible": False, "tolerance": 0},
                                            "line_spacing": None})

    def test_whole_value_can_replace_mapping_or_scalar(self) -> None:
        """Recursive merging only applies when both values are mappings."""

        for parent, child in (({"check": {"min": 1}}, {"check": "custom"}),
                              ({"check": "custom"}, {"check": {"min": 1}})):
            with self.subTest(parent=parent):
                self.assertEqual(merge_rules(parent, child), child)

    def test_merge_does_not_modify_inputs(self) -> None:
        """Resolving overrides leaves both source mappings unchanged."""

        parent = {"margin": {"inner": {"min": 3.5, "max": 3.5}}, "patterns": ["a", "b"]}
        child = {"margin": {"inner": {"max": 4.0}}, "patterns": ["c"]}
        original = deepcopy((parent, child))
        merged = merge_rules(parent, child)
        self.assertEqual(merged["margin"]["inner"], {"min": 3.5, "max": 4.0})
        self.assertEqual((parent, child), original)

    def test_each_relative_parent_is_resolved_against_its_child(self) -> None:
        """Inheritance chains can cross directories independently of the shell location."""

        self.write_rules("base.yaml", {"margin": {"unit": "cm", "inner": {"min": 3.5, "max": 3.5}}})
        self.write_rules("profiles/middle.yaml", {"extends": "../base.yaml", "margin": {"inner": {"max": 4.0}}})
        child = self.write_rules("profiles/program/child.yaml", {"extends": "../middle.yaml"})
        other_directory = self.directory / "unrelated"
        other_directory.mkdir()
        previous = Path.cwd()
        try:
            os.chdir(other_directory)
            loaded = load_rules(child)
        finally:
            os.chdir(previous)
        self.assertEqual(loaded["margin"]["inner"], {"min": 3.5, "max": 4.0})

    def test_absolute_parent_path_is_supported(self) -> None:
        """An explicit absolute extends path is used without rewriting it."""

        parent = self.write_rules("base.yaml", {"margin": {"unit": "cm"}})
        child = self.write_rules("profiles/child.yaml", {"extends": str(parent)})
        self.assertEqual(load_rules(child), {"margin": {"unit": "cm"}})

    def test_missing_profile_or_parent_raises_file_error(self) -> None:
        """Absent configuration must not silently enable an empty ruleset."""

        with self.assertRaises(FileNotFoundError):
            load_rules(self.directory / "absent.yaml")
        child = self.write_rules("child.yaml", {"extends": "absent.yaml"})
        with self.assertRaises(FileNotFoundError):
            load_rules(child)

    def test_invalid_extends_values_are_rejected(self) -> None:
        """A parent reference must be a nonempty path string."""

        for value in (None, "", "   ", 1, True, [], {}):
            with self.subTest(value=value):
                child = self.write_rules("child.yaml", {"extends": value})
                with self.assertRaisesRegex(ValueError, "non-empty path string"):
                    load_rules(child)

    def test_self_inheritance_is_rejected(self) -> None:
        """A direct cycle produces a controlled error instead of recursion overflow."""

        path = self.write_rules("self.yaml", {"extends": "self.yaml"})
        with self.assertRaisesRegex(ValueError, "Circular rule inheritance"):
            load_rules(path)

    def test_multilevel_cycle_reports_its_files(self) -> None:
        """Indirect cycles are detected even when the references cross directories."""

        first = self.write_rules("first.yaml", {"extends": "profiles/second.yaml"})
        self.write_rules("profiles/second.yaml", {"extends": "../third.yaml"})
        self.write_rules("third.yaml", {"extends": "first.yaml"})
        with self.assertRaisesRegex(ValueError, "Circular rule inheritance") as error:
            load_rules(first)
        for name in ("first.yaml", "second.yaml", "third.yaml"):
            self.assertIn(name, str(error.exception))

    def test_equivalent_paths_do_not_hide_cycle(self) -> None:
        """Dot and parent-directory path components are resolved before cycle detection."""

        path = self.write_rules("self.yaml", {"extends": "profiles/../self.yaml"})
        with self.assertRaisesRegex(ValueError, "Circular rule inheritance"):
            load_rules(path)

    def test_nonmapping_yaml_is_rejected_for_child_and_parent(self) -> None:
        """Every file in the inheritance chain must contain a mapping."""

        for value in (None, [], [1], "rules", 7, True):
            with self.subTest(value=value):
                invalid = self.write_rules("invalid.yaml", value)
                child = self.write_rules("child.yaml", {"extends": "invalid.yaml"})
                for path in (invalid, child):
                    with self.assertRaisesRegex(ValueError, "mapping of rules"):
                        load_rules(path)

    def test_empty_and_malformed_files_are_rejected(self) -> None:
        """An empty stream or invalid YAML does not resolve into a usable profile."""

        path = self.directory / "invalid.yaml"
        path.write_text("", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_rules(path)
        path.write_text("[unfinished", encoding="utf-8")
        with self.assertRaises(yaml.YAMLError):
            load_rules(path)

    def test_section_mapping_is_normalized_in_prescribed_order(self) -> None:
        """The configured order, not YAML insertion order, defines the section list."""

        path = self.write_rules("rules.yaml", {"document_structure": {
            "presentation_order": ["approval_page", "spanish_abstract"],
            "presentation_sections": {"spanish_abstract": {"required": True},
                                      "approval_page": {"required": False}},
        }})
        sections = load_rules(path)["document_structure"]["presentation_sections"]
        self.assertEqual(sections, [{"id": "approval_page", "required": False},
                                    {"id": "spanish_abstract", "required": True}])

    def test_section_overrides_are_merged_before_normalization(self) -> None:
        """A child's partial section override keeps inherited properties and other sections."""

        self.write_rules("base.yaml", {"document_structure": {
            "presentation_order": ["approval_page", "spanish_abstract"],
            "presentation_sections": {"approval_page": {"required": True, "patterns": ["aprobación"]},
                                      "spanish_abstract": {"required": True}},
        }})
        child = self.write_rules("child.yaml", {"extends": "base.yaml", "document_structure": {
            "presentation_sections": {"approval_page": {"required": False}},
        }})
        self.assertEqual(load_rules(child)["document_structure"]["presentation_sections"], [
            {"id": "approval_page", "required": False, "patterns": ["aprobación"]},
            {"id": "spanish_abstract", "required": True},
        ])

    def test_invalid_section_order_is_rejected(self) -> None:
        """The order must include every configured section exactly once."""

        for order in (["approval_page", "approval_page"], ["approval_page"],
                      ["approval_page", "spanish_abstract", "unknown"], []):
            with self.subTest(order=order):
                path = self.write_rules("rules.yaml", {"document_structure": {
                    "presentation_order": order,
                    "presentation_sections": {"approval_page": {}, "spanish_abstract": {}},
                }})
                with self.assertRaisesRegex(ValueError, "exactly once"):
                    load_rules(path)

    def test_legacy_section_list_is_retained(self) -> None:
        """Already ordered section lists do not require mapping normalization."""

        rules = {"document_structure": {"presentation_sections": [{"id": "approval_page", "required": True}]}}
        self.assertEqual(load_rules(self.write_rules("rules.yaml", rules)), rules)

    def test_profile_name_does_not_enable_checks(self) -> None:
        """Equivalent file contents resolve identically regardless of filename."""

        rules = {"margin": {"inner": {"min": 3.5, "max": 4.0}}}
        first = self.write_rules("sep-guide.yaml", rules)
        second = self.write_rules("custom-program.yaml", rules)
        self.assertEqual(load_rules(first), load_rules(second))
        self.assertNotIn("typography", load_rules(first))

    def test_real_profiles_preserve_inheritance_and_selected_differences(self) -> None:
        """SEP guide overrides only declared requirements and retains regulation defaults."""

        regulation = load_rules(PROJECT_ROOT / "sep-regulation.yaml")
        guide = load_rules(PROJECT_ROOT / "sep-guide.yaml")
        self.assertEqual(regulation["margin"]["inner"], {"min": 3.5, "max": 3.5})
        self.assertEqual(guide["margin"]["inner"], {"min": 3.5, "max": 4.0})
        self.assertEqual(guide["margin"]["outer"], regulation["margin"]["outer"])
        self.assertEqual(guide["document_structure"]["title_page"]["identification_text"],
                         regulation["document_structure"]["title_page"]["identification_text"])
        self.assertNotIn("typography", regulation)
        self.assertIn("typography", guide)
        self.assertNotIn("extends", guide)
        self.assertEqual(guide["page_numbering"]["main_content"]["minimum_top_distance"], 2.5)
        self.assertEqual(regulation["page_numbering"]["main_content"]["minimum_top_distance"], 2.0)
        self.assertEqual(guide["line_spacing"]["scope"], "whole_document")
        self.assertNotIn("scope", regulation["line_spacing"])
        for profile in (regulation, guide):
            sections = {section["id"]: section for section in profile["document_structure"]["presentation_sections"]}
            self.assertEqual(sections["list_of_abbreviations"]["required"], "when_present")

    def test_loading_and_mutating_child_does_not_change_other_profiles(self) -> None:
        """No inherited mappings or normalized section lists leak between separate loads."""

        parent = self.write_rules("parent.yaml", {"margin": {"inner": {"min": 3.5, "max": 3.5}},
            "document_structure": {"presentation_order": ["approval_page"],
                                   "presentation_sections": {"approval_page": {"required": True}}}})
        child = self.write_rules("child.yaml", {"extends": "parent.yaml", "margin": {"inner": {"max": 4.0}}})
        sibling = self.write_rules("sibling.yaml", {"extends": "parent.yaml"})
        before = {path: path.read_bytes() for path in (parent, child, sibling)}
        loaded = load_rules(child)
        loaded["margin"]["inner"]["min"] = 999
        loaded["document_structure"]["presentation_sections"][0]["required"] = False
        self.assertEqual(load_rules(parent)["margin"]["inner"], {"min": 3.5, "max": 3.5})
        self.assertEqual(load_rules(sibling)["margin"]["inner"], {"min": 3.5, "max": 3.5})
        self.assertEqual(load_rules(child)["margin"]["inner"], {"min": 3.5, "max": 4.0})
        self.assertTrue(load_rules(sibling)["document_structure"]["presentation_sections"][0]["required"])
        self.assertEqual({path: path.read_bytes() for path in before}, before)


if __name__ == "__main__":
    unittest.main()
