import csv
from dataclasses import replace
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import assets
import corpus
from configuration import GenerationConfig
import generate
import ground_truth
import latex_renderer
import mutations
import specification


def config_for_tests() -> GenerationConfig:
    return GenerationConfig(
        seed=42,
        year=2026,
        min_chapters=3,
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
    def test_error_catalog_matches_implemented_mutations(self) -> None:
        path_parts: list[str] = []
        catalog_ids: list[str] = []
        for line in (PROJECT_ROOT / "errors.yaml").read_text(
            encoding="utf-8"
        ).splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            level = (len(line) - len(line.lstrip())) // 2
            if stripped.startswith("- "):
                catalog_ids.append(
                    ".".join((*path_parts[:level], stripped[2:]))
                )
                continue
            self.assertTrue(stripped.endswith(":"))
            del path_parts[level:]
            path_parts.append(stripped[:-1])

        self.assertEqual(tuple(catalog_ids), mutations.MUTATION_IDS)

    def test_local_seed_is_stable_and_index_specific(self) -> None:
        self.assertEqual(
            specification.local_seed(42, 7), specification.local_seed(42, 7)
        )
        self.assertNotEqual(
            specification.local_seed(42, 7), specification.local_seed(42, 8)
        )

    def test_spec_is_reproducible_and_within_ranges(self) -> None:
        config = config_for_tests()
        rules = corpus.load_rules(generate.DEFAULT_RULES)
        first = specification.generate_spec(config, 7, rules)
        second = specification.generate_spec(config, 7, rules)
        self.assertEqual(first, second)
        self.assertGreaterEqual(first["chapter_count"], config.min_chapters)
        self.assertLessEqual(first["chapter_count"], config.max_chapters)
        self.assertGreaterEqual(first["figure_count"], config.min_figures)
        self.assertLessEqual(first["figure_count"], config.max_figures)
        self.assertEqual(first["labels"], {"margin": 0, "page_numbering": 0})
        self.assertEqual(first["mutations"], [])
        self.assertEqual(first["layout"]["margins"]["inner_cm"], 3.5)
        self.assertEqual(first["layout"]["margins"]["outer_cm"], 2.75)
        self.assertEqual(first["chapters"][0]["title"], "Introducción")
        self.assertEqual(first["chapters"][-1]["title"], "Conclusiones")
        self.assertEqual(
            first["structure"]["body"]["chapter_roles"],
            [
                "introduction",
                *(["development"] * (first["chapter_count"] - 2)),
                "conclusions",
            ],
        )
        self.assertEqual(
            first["structure"]["presentation"]["list_of_tables"],
            first["table_count"] > 0,
        )
        self.assertEqual(
            first["structure"]["presentation"]["list_of_figures"],
            first["figure_count"] > 0,
        )

    def test_template_renders_without_unresolved_markers(self) -> None:
        rules = corpus.load_rules(generate.DEFAULT_RULES)
        spec = specification.generate_spec(config_for_tests(), 3, rules)
        template = generate.DEFAULT_TEMPLATE.read_text(encoding="utf-8")
        rendered = latex_renderer.render_thesis(template, spec)
        self.assertNotIn("@@", rendered)
        self.assertIn(r"\tableofcontents", rendered)
        self.assertIn(r"thesis\_0003", rendered)
        self.assertEqual(
            rendered.count(r"\chapter{"),
            spec["chapter_count"]
            + int(spec["structure"]["final"]["appendices"]),
        )

    def test_valid_sections_render_in_the_required_order(self) -> None:
        rules = corpus.load_rules(generate.DEFAULT_RULES)
        spec = specification.generate_spec(config_for_tests(), 3, rules)
        template = generate.DEFAULT_TEMPLATE.read_text(encoding="utf-8")
        rendered = latex_renderer.render_thesis(template, spec)

        ordered_fragments = [
            "Universidad de Costa Rica",
            r"\chapter*{Dedicatoria y agradecimientos}",
            r"\chapter*{Hoja de Aprobación}",
            r"\tableofcontents",
            r"\chapter*{Resumen}",
        ]
        if spec["structure"]["presentation"]["foreign_abstract"]:
            ordered_fragments.append(r"\chapter*{Abstract}")
        if spec["structure"]["presentation"]["list_of_tables"]:
            ordered_fragments.append(r"\listoftables")
        if spec["structure"]["presentation"]["list_of_figures"]:
            ordered_fragments.append(r"\listoffigures")
        ordered_fragments.extend(
            (
                r"\chapter*{Lista de Abreviaturas}",
                r"\chapter{Introducción}",
                r"\chapter{Conclusiones}",
                r"\begin{thebibliography}{9}",
            )
        )
        if spec["structure"]["final"]["appendices"]:
            ordered_fragments.append(r"\appendix")

        positions = [rendered.index(fragment) for fragment in ordered_fragments]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(rendered.count(r"\rule{7cm}{0.4pt}"), 6)

    def test_lists_are_rendered_only_when_their_elements_exist(self) -> None:
        rules = corpus.load_rules(generate.DEFAULT_RULES)
        template = generate.DEFAULT_TEMPLATE.read_text(encoding="utf-8")
        empty_config = replace(
            config_for_tests(),
            min_figures=0,
            max_figures=0,
            min_tables=0,
            max_tables=0,
        )
        populated_config = replace(
            config_for_tests(),
            min_figures=1,
            max_figures=1,
            min_tables=1,
            max_tables=1,
        )

        empty = latex_renderer.render_thesis(
            template, specification.generate_spec(empty_config, 1, rules)
        )
        populated = latex_renderer.render_thesis(
            template, specification.generate_spec(populated_config, 1, rules)
        )
        self.assertNotIn(r"\listoftables", empty)
        self.assertNotIn(r"\listoffigures", empty)
        self.assertIn(r"\listoftables", populated)
        self.assertIn(r"\listoffigures", populated)
        self.assertIn(r"\setlength{\belowcaptionskip}{0.75em}", populated)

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
                config = replace(config_for_tests(), mutation_id=mutation_id)
                rules = corpus.load_rules(generate.DEFAULT_RULES)
                spec = specification.generate_spec(config, 5, rules)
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
        valid_config = config_for_tests()
        mutated_config = replace(
            config_for_tests(), mutation_id="numbering.main.wrong_position"
        )
        rules = corpus.load_rules(generate.DEFAULT_RULES)
        valid = specification.generate_spec(valid_config, 9, rules)
        mutated = specification.generate_spec(mutated_config, 9, rules)
        for key in ("chapters", "figures", "tables", "content_seed"):
            self.assertEqual(valid[key], mutated[key])

    def test_ground_truth_row_uses_one_for_a_broken_rule(self) -> None:
        config = replace(
            config_for_tests(), mutation_id="margin.inner.too_small"
        )
        rules = corpus.load_rules(generate.DEFAULT_RULES)
        spec = specification.generate_spec(config, 2, rules)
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
                    "3",
                    "--max-chapters",
                    "3",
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
            with patch.object(corpus, "compile_thesis", side_effect=fake_compile):
                self.assertEqual(corpus.generate_corpus(args), 0)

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
            assets.write_synthetic_png(first, 123)
            assets.write_synthetic_png(second, 123)
            self.assertEqual(first.read_bytes(), second.read_bytes())
            self.assertTrue(first.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"))


if __name__ == "__main__":
    unittest.main()
