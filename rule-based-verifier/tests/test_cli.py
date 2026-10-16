"""Run the verifier CLI on small independent temporary PDFs and folders."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

from fixtures import rules, write_pdf

SCRIPT = Path(__file__).resolve().parents[1] / "main.py"


class CommandTests(unittest.TestCase):
    """File selection and output behavior work independently of corpus generation."""

    def setUp(self) -> None:
        """Keep input PDFs and generated reports out of the user's project output."""

        directory = tempfile.TemporaryDirectory(prefix="verifier-cli-")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.rule_path = self.directory / "reglas.yaml"
        self.rule_path.write_text(yaml.safe_dump({"page_size": rules()["page_size"]}), encoding="utf-8")

    def run_command(self, *arguments: str | Path) -> subprocess.CompletedProcess:
        """Execute with relative paths resolved against an unrelated working directory."""

        return subprocess.run([sys.executable, str(SCRIPT), *map(str, arguments)],
                              cwd=self.directory, text=True, capture_output=True, encoding="utf-8",
                              timeout=20, check=False)

    def test_single_pdf_prints_result_without_creating_report(self) -> None:
        """The simple CLI flow prints a successful decision without extra files."""

        pdf = self.directory / "tesis.pdf"
        write_pdf(pdf)
        completed = self.run_command(self.rule_path, pdf)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIn("Verification passed", completed.stdout)
        self.assertFalse((self.directory / "verification-results.out.yaml").exists())

    def test_single_pdf_with_output_writes_page_evidence(self) -> None:
        """A valid verification request can produce FAIL findings without a command error."""

        pdf = self.directory / "tesis.pdf"
        write_pdf(pdf, sizes=((595, 842),))
        completed = self.run_command(self.rule_path.name, pdf.name, "resultados.yaml")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = yaml.safe_load((self.directory / "resultados.out.yaml").read_text(encoding="utf-8"))
        self.assertEqual(report["documents"][0]["decision"], "FAIL")
        evidence = report["documents"][0]["violations"][0]["evidence"][0]
        self.assertEqual(evidence["page"], 1)
        self.assertIn("El tamaño de la página", evidence["description"])

    def test_batch_filters_files_and_orders_names_case_insensitively(self) -> None:
        """Only direct PDF children are verified, with deterministic filename ordering."""

        folder = self.directory / "tesis"
        folder.mkdir()
        write_pdf(folder / "Z.pdf")
        write_pdf(folder / "a.PDF", sizes=((595, 842),))
        (folder / "notes.txt").write_text("not a PDF", encoding="utf-8")
        (folder / "nested").mkdir()
        write_pdf(folder / "nested" / "ignored.pdf")
        completed = self.run_command(self.rule_path, folder)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = yaml.safe_load((self.directory / "verification-results.out.yaml").read_text(encoding="utf-8"))
        self.assertEqual([item["file"] for item in report["documents"]], ["a.PDF", "Z.pdf"])
        self.assertEqual(report["summary"], {"total": 2, "passed": 1, "failed": 1, "uncertain": 0})

    def test_corrupt_pdf_is_uncertain_without_aborting_other_documents(self) -> None:
        """One unreadable file does not suppress results for the remaining batch."""

        folder = self.directory / "batch"
        folder.mkdir()
        write_pdf(folder / "good.pdf")
        (folder / "bad.pdf").write_bytes(b"not a PDF")
        completed = self.run_command(self.rule_path, folder)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = yaml.safe_load((self.directory / "verification-results.out.yaml").read_text(encoding="utf-8"))
        self.assertEqual(report["summary"], {"total": 2, "passed": 1, "failed": 0, "uncertain": 1})
        bad = report["documents"][0]
        self.assertEqual(bad["uncertainties"][0]["rule"], "pdf_processing")
        self.assertNotIn("Traceback", completed.stdout)

    def test_empty_directory_missing_path_and_non_pdf_input_fail(self) -> None:
        """Invalid input selections are command errors, not empty successful reports."""

        empty = self.directory / "empty"
        empty.mkdir()
        text = self.directory / "notes.txt"
        text.write_text("not a PDF", encoding="utf-8")
        for input_path in (empty, text, self.directory / "absent.pdf"):
            with self.subTest(input_path=input_path):
                self.assertNotEqual(self.run_command(self.rule_path, input_path).returncode, 0)
        self.assertFalse((self.directory / "verification-results.out.yaml").exists())

    def test_missing_arguments_show_usage(self) -> None:
        """The command requires both a ruleset and an input path."""

        completed = self.run_command()
        self.assertNotEqual(completed.returncode, 0)
        self.assertIn("Usage:", completed.stdout)
