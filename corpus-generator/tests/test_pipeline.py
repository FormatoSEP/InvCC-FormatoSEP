"""Test compilation, output safeguards and CLI behavior without LaTeX."""

from contextlib import redirect_stderr, redirect_stdout
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

import compiler
import corpus
import main
from fixtures import ROOT, rules, trace
from specification import generate_spec


class CompilerTests(unittest.TestCase):
    """Mock only the external compilation process."""

    def setUp(self):
        """Allocate temporary source and destination paths."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.output = self.directory / "result.pdf"

    def test_success_requires_pdf_and_copies_it(self):
        def run(command, **kwargs):
            """Emulate a successful tool producing a PDF artifact."""
            (self.directory / ".build/thesis.pdf").write_bytes(b"test artifact")
            return SimpleNamespace(returncode=0, stdout="compiled")

        with patch.object(compiler.subprocess, "run", side_effect=run) as process:
            self.assertEqual(compiler.compile_thesis(self.directory, self.output), (True, "compiled"))
        self.assertEqual(self.output.read_bytes(), b"test artifact")
        command = process.call_args.args[0]
        self.assertEqual(command[0], "latexmk")
        self.assertIn("-halt-on-error", command)
        self.assertEqual(process.call_args.kwargs["cwd"], self.directory)
        environment = process.call_args.kwargs["env"]
        self.assertEqual(environment["TZ"], "UTC")
        self.assertEqual(environment["SOURCE_DATE_EPOCH"], "946684800")

    def test_zero_exit_without_pdf_is_failure(self):
        with patch.object(compiler.subprocess, "run", return_value=SimpleNamespace(returncode=0, stdout="empty")):
            self.assertEqual(compiler.compile_thesis(self.directory, self.output), (False, "empty"))
        self.assertFalse(self.output.exists())

    def test_failed_compilation_does_not_copy_partial_pdf(self):
        (self.directory / ".build").mkdir()
        (self.directory / ".build/thesis.pdf").write_bytes(b"partial")
        with patch.object(compiler.subprocess, "run", return_value=SimpleNamespace(returncode=1, stdout="failure")):
            self.assertEqual(compiler.compile_thesis(self.directory, self.output), (False, "failure"))
        self.assertFalse(self.output.exists())

    def test_missing_compiler_propagates_os_error(self):
        with patch.object(compiler.subprocess, "run", side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                compiler.compile_thesis(self.directory, self.output)


class OutputTests(unittest.TestCase):
    """Ensure existing output is never removed or overwritten."""

    def test_create_and_reuse_empty_output_but_preserve_existing_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "output"
            corpus.prepare_output_directory(target)
            corpus.prepare_output_directory(target)
            (target / "old.txt").write_text("old")
            with self.assertRaisesRegex(RuntimeError, "not empty"):
                corpus.prepare_output_directory(target)
            self.assertEqual((target / "old.txt").read_text(), "old")

    def test_protected_paths_are_never_deleted(self):
        targets = {Path("/"), Path.home(), Path.cwd(), ROOT, *ROOT.parents}
        for target in targets:
            with self.subTest(target=target):
                with self.assertRaisesRegex(RuntimeError, "not empty"):
                    corpus.prepare_output_directory(target)


class PipelineTests(unittest.TestCase):
    """Exercise generation and ground-truth writing with simulated shipout."""

    def run_pipeline(self, outcomes, *, seed=3, cases=None, repeat=1):
        """Run a tiny isolated corpus, retaining its output until test cleanup."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        output = Path(temporary.name) / "corpus"
        spec = generate_spec(1, rules())
        spec["figures"] = []
        spec["tables"] = []
        for chapter in spec["chapters"]:
            for section in chapter["sections"]:
                section["items"] = []
        builds = []
        sequence = iter(outcomes)

        def compile_fake(directory, destination):
            """Produce independent physical traces only for successful builds."""
            builds.append(directory)
            success = next(sequence)
            if success:
                destination.write_bytes(b"simulated output")
                build = directory / ".build"
                build.mkdir()
                trace(build, kinds=("title", "main"), spans=())
            return success, "simulated compile log"

        content_seeds = []

        def specification(index, config, mutations, *, seed):
            """Give each tiny document an independent identity."""
            content_seeds.append(seed)
            return {**spec, "id": f"thesis_{index:04d}"}

        with patch.object(corpus, "generate_cases", return_value=cases or [()] * len(outcomes)), patch.object(
                corpus, "generate_spec", side_effect=specification), patch.object(
                corpus, "compile_thesis", side_effect=compile_fake), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            status = corpus.generate_corpus(repeat, seed=seed, output_dir=output)
        self.assertTrue(all(not path.exists() for path in builds))
        generation = yaml.safe_load((output / "generation.yaml").read_text())
        self.assertEqual(content_seeds, [generation["seed"]] * len(outcomes))
        return status, output, yaml.safe_load((output / "ground_truth.yaml").read_text())

    def test_successful_builds_have_ground_truth(self):
        status, output, records = self.run_pipeline([True, True])
        self.assertEqual(status, 0)
        self.assertEqual(records, [{"document_id": "thesis_0001", "errors": []},
                                   {"document_id": "thesis_0002", "errors": []}])
        self.assertEqual(len(list(output.glob("*.pdf"))), 2)
        generation = yaml.safe_load((output / "generation.yaml").read_text())
        self.assertEqual((generation["seed"], generation["repeat"]), (3, 1))
        self.assertEqual([row["replica"] for row in generation["documents"]], [1, 1])
        self.assertEqual(generation["documents_per_wave"], 2)
        self.assertTrue(all(row["status"] == "complete" for row in generation["documents"]))
        self.assertTrue(all(row["scenario"] == "0" * len(corpus.ERROR_GROUPS)
                            for row in generation["documents"]))

    def test_failed_builds_are_excluded_and_return_failure(self):
        status, output, records = self.run_pipeline([False, True])
        self.assertEqual(status, 1)
        self.assertEqual([record["document_id"] for record in records], ["thesis_0002"])
        self.assertFalse((output / "thesis_0001.pdf").exists())
        generation = yaml.safe_load((output / "generation.yaml").read_text())
        self.assertEqual([row["status"] for row in generation["documents"]], ["failed", "complete"])

    def test_missing_seed_is_generated_and_saved(self):
        with patch.object(corpus.random, "SystemRandom") as system:
            system.return_value.randrange.return_value = 123456
            _, output, _ = self.run_pipeline([True], seed=None)
        generation = yaml.safe_load((output / "generation.yaml").read_text())
        self.assertEqual(generation["seed"], 123456)

    def test_metadata_records_scenarios_and_wave_numbers(self):
        cases = [("margin.inner.too_small",), (), ("margin.inner.too_large",)]
        _, output, _ = self.run_pipeline([True, True, True], cases=cases)
        generation = yaml.safe_load((output / "generation.yaml").read_text())
        self.assertEqual([row["replica"] for row in generation["documents"]], [1, 1, 1])
        mask = "".join("1" if group == "margin" else "0" for group in corpus.ERROR_GROUPS)
        self.assertEqual([row["scenario"] for row in generation["documents"]],
                         [mask, "0" * len(corpus.ERROR_GROUPS), mask])
        self.assertEqual([row["errors"] for row in generation["documents"]], [list(case) for case in cases])

    def test_replica_identifies_wave_not_occurrence_of_a_category(self):
        cases = [(), ("margin.inner.too_small",), (), ("margin.inner.too_small",)]
        _, output, _ = self.run_pipeline([True] * 4, cases=cases, repeat=2)
        generation = yaml.safe_load((output / "generation.yaml").read_text())
        self.assertEqual(generation["repeat"], 2)
        self.assertEqual(generation["documents_per_wave"], 2)
        self.assertEqual([row["replica"] for row in generation["documents"]], [1, 1, 2, 2])

    def test_nonempty_output_is_rejected_before_compilation(self):
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary)
            sentinel = output / "keep.txt"
            sentinel.write_text("keep")
            with patch.object(corpus, "compile_thesis") as compile_pdf:
                with self.assertRaisesRegex(RuntimeError, "not empty"):
                    corpus.generate_corpus(1, seed=42, output_dir=output)
                compile_pdf.assert_not_called()
            self.assertEqual(sentinel.read_text(), "keep")

    def test_all_failed_builds_produce_empty_truth(self):
        status, _, records = self.run_pipeline([False])
        self.assertEqual((status, records), (1, []))

    def test_invalid_configuration_does_not_replace_existing_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            config = directory / "rules.yaml"
            config.write_text("[]")
            output = directory / "output"
            output.mkdir()
            sentinel = output / "keep.txt"
            sentinel.write_text("keep")
            with self.assertRaises(ValueError):
                corpus.generate_corpus(1, output_dir=output, rules_path=config)
            self.assertEqual(sentinel.read_text(), "keep")


class CliTests(unittest.TestCase):
    """Check argument parsing and public exit codes."""

    def test_defaults_and_explicit_arguments(self):
        count = 2
        for arguments, repeat, seed, output in (
                ([], 1, None, main.DEFAULT_OUTPUT),
                (["--repeat", str(count), "--seed", "7", "--output", "output/new"], count, 7, Path("output/new"))):
            with patch.object(main.shutil, "which", return_value="latexmk"), patch.object(main, "generate_corpus", return_value=0) as generate:
                self.assertEqual(main.main(arguments), 0)
                generate.assert_called_once_with(repeat, seed=seed, output_dir=output)

    def test_invalid_arguments_never_generate(self):
        for arguments in (["--repeat", "0"], ["--repeat", "x"], ["--unknown"]):
            with patch.object(main, "generate_corpus") as generate, redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as error:
                    main.main(arguments)
                self.assertEqual(error.exception.code, 2)
                generate.assert_not_called()

    def test_missing_latex_never_generates(self):
        with patch.object(main.shutil, "which", return_value=None), patch.object(main, "generate_corpus") as generate, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                main.main([])
            generate.assert_not_called()

    def test_help_does_not_require_latex(self):
        with patch.object(main.shutil, "which") as which, redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                main.main(["--help"])
            self.assertEqual(error.exception.code, 0)
            which.assert_not_called()

    def test_generation_failure_code_is_preserved(self):
        with patch.object(main.shutil, "which", return_value="latexmk"), patch.object(main, "generate_corpus", return_value=1):
            self.assertEqual(main.main([]), 1)

    def test_expected_errors_become_exit_two(self):
        for exception in (OSError("disk"), ValueError("config"), RuntimeError("protected")):
            with patch.object(main.shutil, "which", return_value="latexmk"), patch.object(main, "generate_corpus", side_effect=exception), redirect_stderr(io.StringIO()) as stderr:
                self.assertEqual(main.main([]), 2)
                self.assertIn(str(exception), stderr.getvalue())
