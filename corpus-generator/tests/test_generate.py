import argparse
import csv
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import generate
import ground_truth


def args_for_tests() -> argparse.Namespace:
    return argparse.Namespace(
        seed=42,
        year=2026,
        min_chapters=2,
        max_chapters=4,
        min_sections=1,
        max_sections=3,
        min_paragraphs=1,
        max_paragraphs=4,
        min_figures=1,
        max_figures=3,
        min_tables=1,
        max_tables=3,
        profile="valid",
        valid_ratio=0.25,
        mutation_id=None,
    )


class GeneratorTests(unittest.TestCase):
    def test_local_seed_is_stable_and_index_specific(self) -> None:
        self.assertEqual(generate.local_seed(42, 7), generate.local_seed(42, 7))
        self.assertNotEqual(generate.local_seed(42, 7), generate.local_seed(42, 8))

    def test_spec_is_reproducible_and_within_ranges(self) -> None:
        args = args_for_tests()
        first = generate.generate_spec(args, 7)
        second = generate.generate_spec(args, 7)
        self.assertEqual(first, second)
        self.assertGreaterEqual(first["chapter_count"], args.min_chapters)
        self.assertLessEqual(first["chapter_count"], args.max_chapters)
        self.assertGreaterEqual(first["figure_count"], args.min_figures)
        self.assertLessEqual(first["figure_count"], args.max_figures)
        self.assertEqual(first["labels"], {"margin": 0, "page_numbering": 0})
        self.assertEqual(first["mutations"], [])
        self.assertEqual(first["layout"]["margins"]["inner_cm"], 3.5)
        self.assertEqual(first["layout"]["margins"]["outer_cm"], 2.75)

    def test_template_renders_without_unresolved_markers(self) -> None:
        spec = generate.generate_spec(args_for_tests(), 3)
        template = generate.DEFAULT_TEMPLATE.read_text(encoding="utf-8")
        rendered = generate.render_thesis(template, spec)
        self.assertNotIn("@@", rendered)
        self.assertIn(r"\tableofcontents", rendered)
        self.assertIn(r"thesis\_0003", rendered)
        self.assertEqual(rendered.count(r"\chapter{"), spec["chapter_count"] + 1)

    def test_each_forced_mutation_has_the_expected_binary_label(self) -> None:
        expected_rule = {
            "margin.inner.too_small": "margin",
            "margin.outer.too_small": "margin",
            "numbering.title.visible": "page_numbering",
            "numbering.preliminary.wrong_style": "page_numbering",
            "numbering.main.wrong_position": "page_numbering",
        }
        for mutation_id, rule in expected_rule.items():
            with self.subTest(mutation_id=mutation_id):
                args = args_for_tests()
                args.mutation_id = mutation_id
                spec = generate.generate_spec(args, 5)
                self.assertEqual(
                    [mutation["id"] for mutation in spec["mutations"]],
                    [mutation_id],
                )
                self.assertEqual(spec["labels"][rule], 1)
                other_rule = (
                    "page_numbering" if rule == "margin" else "margin"
                )
                self.assertEqual(spec["labels"][other_rule], 0)

    def test_mutation_selection_does_not_change_document_content(self) -> None:
        valid_args = args_for_tests()
        mutated_args = args_for_tests()
        mutated_args.mutation_id = "numbering.main.wrong_position"
        valid = generate.generate_spec(valid_args, 9)
        mutated = generate.generate_spec(mutated_args, 9)
        for key in ("chapters", "figures", "tables", "content_seed"):
            self.assertEqual(valid[key], mutated[key])

    def test_ground_truth_row_uses_one_for_a_broken_rule(self) -> None:
        args = args_for_tests()
        args.mutation_id = "margin.inner.too_small"
        spec = generate.generate_spec(args, 2)
        row = ground_truth.row_from_metadata(spec)
        self.assertEqual(row["violates_margin"], 1)
        self.assertEqual(row["violates_page_numbering"], 0)
        self.assertEqual(row["violation_ids"], "margin.inner.too_small")
        self.assertEqual(tuple(row), ground_truth.CSV_FIELDS)

    def test_corpus_output_is_flat_and_contains_only_pdfs_and_csv(self) -> None:
        def fake_compile(document_dir: Path, output_pdf: Path) -> tuple[bool, str]:
            self.assertTrue((document_dir / "thesis.tex").is_file())
            output_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
            return True, ""

        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory) / "corpus"
            args = generate.build_parser().parse_args(
                [
                    "--count",
                    "2",
                    "--min-chapters",
                    "1",
                    "--max-chapters",
                    "1",
                    "--min-sections",
                    "1",
                    "--max-sections",
                    "1",
                    "--min-paragraphs",
                    "1",
                    "--max-paragraphs",
                    "1",
                    "--min-figures",
                    "0",
                    "--max-figures",
                    "0",
                    "--min-tables",
                    "0",
                    "--max-tables",
                    "0",
                    "--output-dir",
                    str(output_dir),
                ]
            )
            with patch.object(generate, "compile_thesis", side_effect=fake_compile):
                self.assertEqual(generate.generate_corpus(args), 0)

            self.assertEqual(
                {path.name for path in output_dir.iterdir()},
                {"ground_truth.csv", "thesis_0001.pdf", "thesis_0002.pdf"},
            )
            self.assertFalse(any(path.is_dir() for path in output_dir.iterdir()))
            with (output_dir / "ground_truth.csv").open(
                encoding="utf-8", newline=""
            ) as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(tuple(rows[0]), ground_truth.CSV_FIELDS)
            self.assertEqual(
                [row["document_id"] for row in rows],
                ["thesis_0001", "thesis_0002"],
            )

    def test_png_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            first = Path(directory) / "first.png"
            second = Path(directory) / "second.png"
            generate.write_synthetic_png(first, 123)
            generate.write_synthetic_png(second, 123)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertTrue(first.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main()
