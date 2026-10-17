"""Check physical-page annotations independently of verifier findings."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from fixtures import metadata, rules, trace
import ground_truth as gt


class GroundTruthTests(unittest.TestCase):
    """Use explicit shipout traces as the expected physical-page oracle."""

    def setUp(self):
        """Create isolated trace files for each test."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        trace(self.directory)

    def record(self, *identifiers):
        """Annotate mutations against the fixture trace."""
        return gt.record_from_metadata(metadata(*identifiers), self.directory,
                                       self.directory / "unused.pdf", rules())

    def test_paragraph_spanning_pages(self):
        kinds, pages = gt.read_page_trace(self.directory, 1)
        self.assertEqual(kinds, {1: "title", 2: "preliminary", 3: "main", 4: "main", 5: "appendix"})
        self.assertEqual(pages, {3, 4})

    def test_invalid_shipout_traces(self):
        for content in ("", "2|title\n", "1|unknown\n", "1|title\n1|main\n"):
            with self.subTest(content=content), self.assertRaises(ValueError):
                (self.directory / "thesis.gt").write_text(content)
                gt.read_page_trace(self.directory, 1)

    def test_invalid_paragraph_markers(self):
        for spans, count in (((), 1), (((4, 3),), 1), (((0, 3),), 1), (((3, 6),), 1), (((3, 4),), 2)):
            with self.subTest(spans=spans, count=count), self.assertRaises(ValueError):
                trace(self.directory, spans=spans)
                gt.read_page_trace(self.directory, count)

    def test_missing_end_marker(self):
        path = self.directory / "thesis.aux"
        path.write_text(path.read_text().splitlines()[0])
        with self.assertRaises(ValueError):
            gt.read_page_trace(self.directory, 1)

    def test_valid_document_has_empty_errors(self):
        self.assertEqual(self.record(), {"document_id": "thesis_test", "errors": []})

    def test_structure_is_document_scoped(self):
        identifier = "structure.presentation.approval_page.missing"
        self.assertEqual(self.record(identifier)["errors"], [{"id": identifier, "scope": "document"}])

    def test_page_size_uses_document_scope(self):
        self.assertEqual(self.record("page_size.not_letter")["errors"][0],
                         {"id": "page_size.not_letter", "scope": "document"})

    def test_numbering_uses_physical_pages_and_excludes_appendix(self):
        for identifier, pages in (("numbering.title.visible", [1]),
                                  ("numbering.preliminary.wrong_style", [2]),
                                  ("numbering.main.wrong_style", [3, 4])):
            with self.subTest(identifier=identifier):
                self.assertEqual(self.record(identifier)["errors"],
                                 [{"id": identifier, "scope": "page", "pages": pages}])

    def test_numbering_without_target_pages_is_rejected(self):
        trace(self.directory, kinds=("main",), spans=((1, 1),))
        with self.assertRaisesRegex(ValueError, "no affected pages"):
            self.record("numbering.title.visible")

    def test_only_observable_margin_pages_are_recorded(self):
        with patch.object(gt, "rendered_lines", return_value={}), patch.object(
                gt, "observable_margin_pages", return_value={4, 3}) as observe:
            error = self.record("margin.outer.too_small")["errors"][0]
        self.assertEqual(error["pages"], [3, 4])
        self.assertEqual(observe.call_args.args[1], {1, 2, 3, 4})

    def test_vertical_maximum_is_document_scoped(self):
        with patch.object(gt, "rendered_lines", return_value={}), patch.object(gt, "observable_margin_pages") as observe:
            self.assertEqual(self.record("margin.top.too_large")["errors"][0]["scope"], "document")
        observe.assert_not_called()

    def test_spacing_candidates_are_source_prose_pages(self):
        with patch.object(gt, "rendered_lines", return_value={}), patch.object(
                gt, "observable_spacing_pages", return_value={4}) as observe:
            error = self.record("line_spacing.too_small")["errors"][0]
        self.assertEqual(observe.call_args.args[0], {3, 4})
        self.assertEqual(error["pages"], [4])

    def test_unobservable_error_is_not_silently_recorded(self):
        with patch.object(gt, "rendered_lines", return_value={}), patch.object(
                gt, "observable_spacing_pages", return_value=set()):
            with self.assertRaisesRegex(ValueError, "no observable pages"):
                self.record("line_spacing.too_small")

    def test_unknown_category_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Unsupported mutation category"):
            self.record("unknown.error")

    def test_yaml_round_trip_and_inline_pages(self):
        records = [self.record("numbering.main.wrong_style"), self.record()]
        path = self.directory / "ground_truth.yaml"
        gt.write_yaml(path, records)
        text = path.read_text()
        self.assertIn("pages: [3, 4]", text)
        self.assertIn("errors: []", text)
        self.assertNotIn("numeric_id", text)
        self.assertNotIn("applied_pages", text)
        self.assertEqual(yaml.safe_load(text), records)
