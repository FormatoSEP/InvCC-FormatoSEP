"""Check report decisions, evidence, uncertainty and the public CLI."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf
import yaml

PROJECT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT))

from line_spacing_verifier import verify_line_spacing
from main import findings_to_report, verify_pdf, write_yaml_report
from models import Document, VerificationResult, Violation
from rules_reader import load_rules


class OutputContractTests(unittest.TestCase):
    def test_decisions_and_failure_precedence(self):
        failure = Violation(1, "page_size", "Wrong size")
        uncertainty = Violation(None, "line_spacing", "Insufficient text")
        self.assertEqual(VerificationResult([]).decision, "PASS")
        uncertain = VerificationResult([], [uncertainty])
        self.assertEqual(uncertain.decision, "UNCERTAIN")
        self.assertFalse(uncertain.passed)
        mixed = VerificationResult([failure], [uncertainty])
        self.assertEqual(mixed.decision, "FAIL")
        self.assertEqual(mixed.uncertainties, [uncertainty])

    def test_evidence_grouping_and_open_identifiers(self):
        findings = findings_to_report([
            Violation(1, "custom_rule", "First observation"),
            Violation(2, "custom_rule", "Second observation"),
        ])
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["rule"], "custom_rule")
        self.assertEqual(findings[0]["evidence"], [
            {"page": 1, "description": "First observation"},
            {"page": 2, "description": "Second observation"},
        ])

    def test_insufficient_line_spacing_evidence(self):
        rules = load_rules(PROJECT / "rules.yaml")
        result = verify_line_spacing(Document([]), rules["line_spacing"], 1, 1)
        self.assertEqual(result.decision, "UNCERTAIN")
        self.assertEqual(result.violations, [])
        self.assertEqual(result.uncertainties[0].rule, "line_spacing")

    def test_missing_structure_and_mixed_findings(self):
        rules = load_rules(PROJECT / "rules.yaml")
        with tempfile.TemporaryDirectory() as directory:
            for width, height, decision in [(612, 792, "UNCERTAIN"), (595, 842, "FAIL")]:
                path = Path(directory) / "thesis.pdf"
                with pymupdf.open() as pdf:
                    pdf.new_page(width=width, height=height)
                    pdf.save(path)
                result = verify_pdf(path, rules)
                self.assertEqual(result["decision"], decision)
                identifiers = {item["rule"] for item in result["uncertainties"]}
                self.assertTrue({"document_structure", "page_numbering", "line_spacing", "margin"}.issubset(identifiers))
                self.assertNotIn("pdf_processing", identifiers)
                if decision == "FAIL":
                    self.assertEqual(result["violations"][0]["rule"], "page_size")
                else:
                    self.assertEqual(result["violations"], [])

    def test_report_filenames_use_output_suffix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for requested, expected in [
                ("report.yaml", "report.out.yaml"),
                ("report.yml", "report.out.yaml"),
                ("report", "report.out.yaml"),
                ("report.out.yaml", "report.out.yaml"),
            ]:
                output = write_yaml_report([], root / requested)
                self.assertEqual(output, root / expected)
                self.assertTrue(output.is_file())
                if requested != expected:
                    self.assertFalse((root / requested).exists())

    def test_batch_cli_reports_all_three_decisions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            inputs = root / "pdfs"
            inputs.mkdir()
            for filename, width, height, count in [
                ("thesis_0001.pdf", 612, 792, 1),
                ("thesis_0002.pdf", 595.28, 841.89, 2),
            ]:
                with pymupdf.open() as pdf:
                    for _ in range(count):
                        pdf.new_page(width=width, height=height)
                    pdf.save(inputs / filename)
            (inputs / "thesis_0003.pdf").write_bytes(b"invalid PDF")
            rules_path = root / "rules.yaml"
            rules_path.write_text(yaml.safe_dump({
                "page_size": load_rules(PROJECT / "rules.yaml")["page_size"]
            }))
            output = root / "report.out.yaml"
            completed = subprocess.run(
                [sys.executable, str(PROJECT / "main.py"), str(rules_path), str(inputs), str(output)],
                check=True, capture_output=True, text=True,
            )
            report = yaml.safe_load(output.read_text())
            self.assertEqual(report["schema_version"], "1.0")
            self.assertEqual(report["summary"], {"total": 3, "passed": 1, "failed": 1, "uncertain": 1})
            self.assertIn("1 passed, 1 failed, 1 uncertain", completed.stdout)
            documents = report["documents"]
            self.assertEqual([item["decision"] for item in documents], ["PASS", "FAIL", "UNCERTAIN"])
            for document in documents:
                self.assertEqual(set(document), {"file", "decision", "violations", "uncertainties"})
            self.assertEqual(documents[0]["violations"], [])
            self.assertEqual(documents[0]["uncertainties"], [])
            evidence = documents[1]["violations"][0]["evidence"]
            self.assertEqual([item["page"] for item in evidence], [1, 2])
            processing = documents[2]["uncertainties"][0]
            self.assertEqual(processing["rule"], "pdf_processing")
            self.assertIsNone(processing["evidence"][0]["page"])
            self.assertEqual(documents[2]["violations"], [])


if __name__ == "__main__":
    unittest.main()
