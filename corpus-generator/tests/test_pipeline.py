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
    """Keep destructive checks mocked except within disposable directories."""

    def test_create_and_replace_temporary_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "output"
            corpus.prepare_output_directory(target)
            (target / "old.txt").write_text("old")
            corpus.prepare_output_directory(target)
            self.assertEqual(list(target.iterdir()), [])

    def test_protected_paths_are_never_deleted(self):
        targets = {Path("/"), Path.home(), Path.cwd(), ROOT, *ROOT.parents}
        for target in targets:
            with self.subTest(target=target), patch.object(corpus.shutil, "rmtree") as remove:
                with self.assertRaisesRegex(RuntimeError, "protected directory"):
                    corpus.prepare_output_directory(target)
                remove.assert_not_called()


class PipelineTests(unittest.TestCase):
    """Exercise generation and ground-truth writing with simulated shipout."""

    def run_pipeline(self, outcomes):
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

        def specification(index, config, mutations):
            """Give each tiny document an independent identity."""
            return {**spec, "id": f"thesis_{index:04d}"}

        with patch.object(corpus, "generate_cases", return_value=[()] * len(outcomes)), patch.object(
                corpus, "generate_spec", side_effect=specification), patch.object(
                corpus, "compile_thesis", side_effect=compile_fake), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            status = corpus.generate_corpus(1, seed=3, output_dir=output)
        self.assertTrue(all(not path.exists() for path in builds))
        return status, output, yaml.safe_load((output / "ground_truth.yaml").read_text())

    def test_successful_builds_have_ground_truth(self):
        status, output, records = self.run_pipeline([True, True])
        self.assertEqual(status, 0)
        self.assertEqual(records, [{"document_id": "thesis_0001", "errors": []},
                                   {"document_id": "thesis_0002", "errors": []}])
        self.assertEqual(len(list(output.glob("*.pdf"))), 2)

    def test_failed_builds_are_excluded_and_return_failure(self):
        status, output, records = self.run_pipeline([False, True])
        self.assertEqual(status, 1)
        self.assertEqual([record["document_id"] for record in records], ["thesis_0002"])
        self.assertFalse((output / "thesis_0001.pdf").exists())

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
        for arguments, repeat, seed in (([], 1, None), (["--repeat", "2", "--seed", "7"], 2, 7)):
            with patch.object(main.shutil, "which", return_value="latexmk"), patch.object(main, "generate_corpus", return_value=0) as generate:
                self.assertEqual(main.main(arguments), 0)
                generate.assert_called_once_with(repeat, seed=seed)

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
