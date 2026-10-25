"""Exercise the standalone comparator command with temporary YAML files."""

from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import yaml

from fixtures import document, expected_error, finding, report, truth

SCRIPT = Path(__file__).resolve().parents[1] / "main.py"
INNER = "margin.inner.too_small"


class CommandTests(unittest.TestCase):
    """Run the actual command independently of corpus PDFs, LaTeX and the verifier."""

    def setUp(self) -> None:
        """Give each command isolated inputs and an output path containing spaces."""

        directory = tempfile.TemporaryDirectory(prefix="comparador-pruebas-")
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.truth_path = self.directory / "verdad esperada.yaml"
        self.report_path = self.directory / "resultado verificador.yaml"
        self.output_path = self.directory / "comparación.out.yaml"

    def write_inputs(self, expected: list, actual: dict) -> None:
        """Write fixture data as ordinary UTF-8 YAML without production serializers."""

        self.truth_path.write_text(yaml.safe_dump(expected, allow_unicode=True), encoding="utf-8")
        self.report_path.write_text(yaml.safe_dump(actual, allow_unicode=True), encoding="utf-8")

    def run_command(self, *arguments: str | Path) -> subprocess.CompletedProcess:
        """Run from outside the project so relative paths use the caller's directory."""

        return subprocess.run([sys.executable, str(SCRIPT), *map(str, arguments)],
                              cwd=self.directory, capture_output=True, text=True,
                              encoding="utf-8", timeout=15, check=False)

    def run_comparison(self) -> subprocess.CompletedProcess:
        """Use the CLI's three positional file arguments."""

        return self.run_command(self.truth_path, self.report_path, self.output_path)

    def test_absolute_paths_and_successful_output(self) -> None:
        """Matching errors produce exit zero, a summary and a complete comparison YAML."""

        self.write_inputs(truth(expected_error(INNER, (2, 3))),
                          report(document(violations=[finding(INNER, (3, 2))])))
        completed = self.run_comparison()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stderr, "")
        comparison = yaml.safe_load(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(comparison, {
            "summary": {"documents": 1, "matched_errors": 1, "compared_page_errors": 1,
                        "differences": 0, "documents_with_uncertainties": 0},
            "differences": [], "uncertainties": [],
        })
        self.assertEqual(yaml.safe_load(completed.stdout), comparison["summary"])

    def test_relative_paths_are_relative_to_working_directory(self) -> None:
        """The command must not resolve arguments against its own source directory."""

        self.write_inputs(truth(), report(document()))
        completed = self.run_command(self.truth_path.name, self.report_path.name, self.output_path.name)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertTrue(self.output_path.is_file())

    def test_document_layout_errors_with_empty_pages_exit_successfully(self) -> None:
        """A matching global layout code does not require localized evidence."""
        for code in (INNER, "page_size.not_letter", "line_spacing.too_large"):
            with self.subTest(code=code):
                self.write_inputs(truth(expected_error(code)),
                                  report(document(violations=[finding(code, ())])))
                completed = self.run_comparison()
                self.assertEqual(completed.returncode, 0, completed.stderr)
                result = yaml.safe_load(self.output_path.read_text())
                self.assertEqual(result["summary"]["matched_errors"], 1)
                self.assertEqual(result["differences"], [])

    def test_id_mismatch_returns_one_and_writes_report(self) -> None:
        """A failed comparison still produces usable diagnostic output."""

        self.write_inputs(truth(expected_error(INNER)), report(document()))
        completed = self.run_comparison()
        self.assertEqual(completed.returncode, 1, completed.stderr)
        comparison = yaml.safe_load(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual([item["problem"] for item in comparison["differences"]],
                         ["missing_error", "decision_mismatch"])
        self.assertEqual(yaml.safe_load(completed.stdout)["differences"], 2)

    def test_page_mismatch_returns_one(self) -> None:
        """Matching IDs and decisions are insufficient when physical pages differ."""

        self.write_inputs(truth(expected_error(INNER, (2, 3))),
                          report(document(violations=[finding(INNER, (2,))])))
        completed = self.run_comparison()
        self.assertEqual(completed.returncode, 1, completed.stderr)
        comparison = yaml.safe_load(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(comparison["differences"][0]["missing_pages"], [3])
        self.assertEqual(comparison["summary"]["differences"], 1)

    def test_missing_document_returns_one(self) -> None:
        """A missing thesis cannot disappear silently from command-line comparisons."""

        self.write_inputs(truth(), report())
        completed = self.run_comparison()
        self.assertEqual(completed.returncode, 1, completed.stderr)
        comparison = yaml.safe_load(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(comparison["differences"], [
            {"document_id": "thesis_0001", "problem": "missing_document"}])

    def test_matching_fail_with_uncertainty_preserves_spanish_text(self) -> None:
        """Uncertainties are written separately, not treated as confirmed extra errors."""

        uncertainty = finding(None, rule="page_numbering")
        uncertainty["evidence"][0]["description"] = "No se pudo identificar la numeración lógica."
        self.write_inputs(truth(expected_error(INNER)), report(document(
            violations=[finding(INNER)], uncertainties=[uncertainty])))
        completed = self.run_comparison()
        self.assertEqual(completed.returncode, 0, completed.stderr)
        output = self.output_path.read_text(encoding="utf-8")
        self.assertIn("No se pudo identificar la numeración lógica.", output)
        comparison = yaml.safe_load(output)
        self.assertEqual(comparison["differences"], [])
        self.assertEqual(comparison["summary"]["documents_with_uncertainties"], 1)
        self.assertEqual(comparison["uncertainties"][0]["findings"], [uncertainty])

    def test_uncertain_valid_document_returns_one(self) -> None:
        """An inconclusive decision is not equivalent to the valid thesis's expected PASS."""

        self.write_inputs(truth(), report(document(uncertainties=[finding(None)])))
        completed = self.run_comparison()
        self.assertEqual(completed.returncode, 1, completed.stderr)
        comparison = yaml.safe_load(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(comparison["differences"][0]["reported"], "UNCERTAIN")

    def test_repeated_runs_produce_identical_output(self) -> None:
        """Fixed inputs produce the same output bytes and exit status."""

        self.write_inputs(truth(expected_error(INNER, (2, 3))),
                          report(document(violations=[finding(INNER, (3, 2, 3))])))
        first = self.run_comparison()
        output = self.output_path.read_bytes()
        second = self.run_comparison()
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(output, self.output_path.read_bytes())

    def test_successful_run_replaces_previous_output(self) -> None:
        """Stale differences must not survive a later successful comparison."""

        self.write_inputs(truth(expected_error(INNER)), report(document()))
        self.assertEqual(self.run_comparison().returncode, 1)
        self.write_inputs(truth(), report(document()))
        self.assertEqual(self.run_comparison().returncode, 0)
        comparison = yaml.safe_load(self.output_path.read_text(encoding="utf-8"))
        self.assertEqual(comparison["differences"], [])
        self.assertEqual(comparison["summary"]["matched_errors"], 0)

    def test_missing_input_fails_without_writing_success_report(self) -> None:
        """Unreadable inputs must never produce a successful comparison artifact."""

        for path in (self.truth_path, self.report_path):
            with self.subTest(path=path.name):
                self.write_inputs(truth(), report(document()))
                path.unlink()
                completed = self.run_comparison()
                self.assertNotEqual(completed.returncode, 0)
                self.assertTrue(completed.stderr)
                self.assertFalse(self.output_path.exists())

    def test_invalid_yaml_fails_without_writing_success_report(self) -> None:
        """Malformed ground truth and verifier YAML both fail before comparison output."""

        for path in (self.truth_path, self.report_path):
            with self.subTest(path=path.name):
                self.write_inputs(truth(), report(document()))
                path.write_text("[unfinished", encoding="utf-8")
                completed = self.run_comparison()
                self.assertNotEqual(completed.returncode, 0)
                self.assertTrue(completed.stderr)
                self.assertFalse(self.output_path.exists())

    def test_help_describes_inputs_without_creating_files(self) -> None:
        """Help is available without requiring any input files."""

        completed = self.run_command("--help")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        for argument in ("ground_truth", "verification_results", "output"):
            self.assertIn(argument, completed.stdout)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_missing_arguments_return_argparse_error(self) -> None:
        """Incomplete invocations fail before opening any files."""

        for arguments in ((), ("truth.yaml",), ("truth.yaml", "report.yaml")):
            with self.subTest(arguments=arguments):
                completed = self.run_command(*arguments)
                self.assertEqual(completed.returncode, 2)
                self.assertIn("usage:", completed.stderr)
                self.assertFalse(self.output_path.exists())


if __name__ == "__main__":
    unittest.main()
