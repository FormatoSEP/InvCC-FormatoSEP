import argparse
from pathlib import Path
import sys
import tempfile
import unittest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import generate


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

    def test_template_renders_without_unresolved_markers(self) -> None:
        spec = generate.generate_spec(args_for_tests(), 3)
        template = generate.DEFAULT_TEMPLATE.read_text(encoding="utf-8")
        rendered = generate.render_thesis(template, spec)
        self.assertNotIn("@@", rendered)
        self.assertIn(r"\tableofcontents", rendered)
        self.assertIn(r"thesis\_0003", rendered)
        self.assertEqual(rendered.count(r"\chapter{"), spec["chapter_count"] + 1)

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
