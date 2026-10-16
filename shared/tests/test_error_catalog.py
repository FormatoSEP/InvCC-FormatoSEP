"""Check shared error identifiers independently of verification and generation."""

import os
from pathlib import Path
import tempfile
import unittest

import yaml

from shared.error_catalog import DEFAULT_ERRORS, load_error_ids


class ErrorCatalogTests(unittest.TestCase):
    """Require nonempty code paths and unique positive integer IDs."""

    def setUp(self) -> None:
        """Create an isolated catalog file for each test."""

        directory = tempfile.TemporaryDirectory(prefix="error-catalog-")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.path = self.directory / "errors.yaml"

    def write_catalog(self, catalog: object) -> None:
        """Serialize input examples without calling the production reader."""

        self.path.write_text(yaml.safe_dump(catalog), encoding="utf-8")

    def test_nested_paths_become_dotted_identifiers(self) -> None:
        """Nested categories preserve complete paths without renumbering leaves."""

        self.write_catalog({"margin": {"inner": {"too_small": 2, "too_large": 3}},
                            "numbering": {"title": {"visible": 12}}})
        self.assertEqual(load_error_ids(self.path), {
            "margin.inner.too_small": 2, "margin.inner.too_large": 3,
            "numbering.title.visible": 12,
        })

    def test_flat_catalog_and_nonconsecutive_ids_are_allowed(self) -> None:
        """IDs need to be positive and unique, not consecutive or sorted."""

        self.write_catalog({"second": 40, "first": 7})
        self.assertEqual(load_error_ids(self.path), {"second": 40, "first": 7})

    def test_same_leaf_name_in_different_branches_is_distinct(self) -> None:
        """Leaf names alone are not the error identifier."""

        self.write_catalog({"inner": {"too_small": 2}, "outer": {"too_small": 4}})
        self.assertEqual(load_error_ids(self.path), {"inner.too_small": 2, "outer.too_small": 4})

    def test_duplicate_numeric_ids_are_rejected_across_branches(self) -> None:
        """Two different codes cannot share the same numeric ID."""

        self.write_catalog({"margin": {"small": 2}, "numbering": {"wrong": 2}})
        with self.assertRaisesRegex(ValueError, "unique"):
            load_error_ids(self.path)

    def test_invalid_numeric_leaves_are_rejected(self) -> None:
        """Booleans, zero, negatives and noninteger values are not valid IDs."""

        for value in (True, False, 0, -1, 2.0, "2", None, [], [2]):
            with self.subTest(value=value):
                self.write_catalog({"margin": {"small": value}})
                with self.assertRaisesRegex(ValueError, "positive integer"):
                    load_error_ids(self.path)

    def test_empty_catalog_or_branch_is_rejected(self) -> None:
        """A catalog and each nested category must contain entries."""

        for catalog in ({}, {"margin": {}}, {"margin": {"inner": {}}}):
            with self.subTest(catalog=catalog):
                self.write_catalog(catalog)
                with self.assertRaisesRegex(ValueError, "nonempty mappings"):
                    load_error_ids(self.path)

    def test_nonmapping_catalog_is_rejected(self) -> None:
        """A scalar, sequence or null cannot serve as a code catalog."""

        for catalog in (None, [], [1], "margin", 2, True):
            with self.subTest(catalog=catalog):
                self.write_catalog(catalog)
                with self.assertRaises(ValueError):
                    load_error_ids(self.path)

    def test_invalid_keys_are_rejected_at_any_depth(self) -> None:
        """Keys must be nonempty strings without embedded dots."""

        for key in ("", "inner.small", 2, True, None):
            for nested in (False, True):
                with self.subTest(key=key, nested=nested):
                    catalog = {"margin": {key: 2}} if nested else {key: 2}
                    self.write_catalog(catalog)
                    with self.assertRaisesRegex(ValueError, "Invalid error catalog key"):
                        load_error_ids(self.path)

    def test_unicode_keys_are_preserved(self) -> None:
        """Reading UTF-8 YAML does not transliterate or normalize code names."""

        self.write_catalog({"numeración": {"título": 7}})
        self.assertEqual(load_error_ids(self.path), {"numeración.título": 7})

    def test_missing_file_raises_file_error(self) -> None:
        """An absent catalog does not silently become an empty mapping."""

        with self.assertRaises(FileNotFoundError):
            load_error_ids(self.path)

    def test_empty_file_is_rejected(self) -> None:
        """An empty YAML stream does not define a catalog."""

        self.path.write_text("", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_error_ids(self.path)

    def test_malformed_or_multiple_yaml_documents_are_rejected(self) -> None:
        """Only one syntactically valid YAML document is accepted."""

        for text in ("[unfinished", "margin: 2\n---\nnumbering: 3\n"):
            with self.subTest(text=text):
                self.path.write_text(text, encoding="utf-8")
                with self.assertRaises(yaml.YAMLError):
                    load_error_ids(self.path)

    def test_python_yaml_tags_are_not_constructed(self) -> None:
        """Catalog loading uses the safe loader, not Python object construction."""

        self.path.write_text("!!python/tuple [1, 2]", encoding="utf-8")
        with self.assertRaises(yaml.YAMLError):
            load_error_ids(self.path)

    def test_default_catalog_is_independent_of_working_directory(self) -> None:
        """The default catalog is resolved relative to its module, not the shell."""

        previous = Path.cwd()
        try:
            os.chdir(self.directory)
            loaded = load_error_ids()
        finally:
            os.chdir(previous)
        self.assertTrue(DEFAULT_ERRORS.is_absolute())
        self.assertEqual(loaded["page_size.not_letter"], 1)
        self.assertEqual(loaded["margin.inner.too_small"], 2)
        self.assertEqual(len(loaded), len(set(loaded.values())))

    def test_loading_again_is_not_affected_by_previous_result_mutation(self) -> None:
        """Callers can modify a returned mapping without changing later loads."""

        self.write_catalog({"margin": {"small": 2}})
        loaded = load_error_ids(self.path)
        loaded["margin.small"] = 999
        loaded["extra"] = 1000
        self.assertEqual(load_error_ids(self.path), {"margin.small": 2})


if __name__ == "__main__":
    unittest.main()
