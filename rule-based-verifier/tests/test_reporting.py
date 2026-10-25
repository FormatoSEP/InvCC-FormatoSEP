"""Report decisions, stable identifiers, localization and equivalent JSON/YAML data."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from main import build_report, findings_to_report, reported_page_label, verify_pdf, write_yaml_report
from models import Page, VerificationResult, Violation
from fixtures import block, line, numbered_page


class ReportingTests(unittest.TestCase):
    """Serialization preserves all findings while avoiding internal-error disclosure."""

    def test_decision_prioritizes_failures_then_uncertainty(self) -> None:
        """PASS, FAIL and UNCERTAIN are mutually exclusive and based on actual findings."""

        finding = Violation(None, "margin", "Observación de prueba.")
        for failures, uncertain, decision in (([], [], "PASS"), ([finding], [], "FAIL"),
                                               ([], [finding], "UNCERTAIN"), ([finding], [finding], "FAIL")):
            with self.subTest(decision=decision, failures=bool(failures)):
                result = VerificationResult(failures, uncertain)
                self.assertEqual(result.decision, decision)
                self.assertEqual(result.passed, decision == "PASS")

    def test_same_rule_and_id_group_without_losing_evidence(self) -> None:
        """Repeated measurements preserve each physical page, logical label and description."""

        result = findings_to_report([Violation(2, "margin", "Primer margen.", "margin.inner.too_small"),
                                     Violation(3, "margin", "Segundo margen.", "margin.inner.too_small")], {2: "ii", 3: "iii"})
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["violation_numeric_id"], 2)
        self.assertEqual(result[0]["evidence"], [
            {"page": 2, "logical_page": "ii", "description": "Primer margen."},
            {"page": 3, "logical_page": "iii", "description": "Segundo margen."},
        ])
        self.assertIn("2 hallazgos", result[0]["message"])

    def test_different_ids_or_rules_remain_separate(self) -> None:
        """Grouping uses both rule and code, not just page number or description."""

        result = findings_to_report([Violation(2, "margin", "Igual", "margin.inner.too_small"),
                                     Violation(2, "margin", "Igual", "margin.outer.too_large"),
                                     Violation(2, "other", "Igual", "margin.inner.too_small")])
        self.assertEqual(len(result), 3)

    def test_uncataloged_and_absent_ids_are_not_invented(self) -> None:
        """Unknown codes retain their text, and uncoded findings retain null identifiers."""

        result = findings_to_report([Violation(None, "other", "Observación.", "future.example"),
                                     Violation(None, "other", "Sin código.")])
        self.assertEqual([(v["violation_id"], v["violation_numeric_id"]) for v in result], [("future.example", None), (None, None)])
        self.assertTrue(all(e["page"] is None and e["logical_page"] is None for v in result for e in v["evidence"]))

    def test_summary_counts_documents_not_findings(self) -> None:
        """A FAIL with uncertainties counts once, while both evidence lists remain intact."""

        documents = [{"file": "good.pdf", "decision": "PASS", "violations": [], "uncertainties": []},
                     {"file": "bad.pdf", "decision": "FAIL", "violations": [1, 2], "uncertainties": [3]},
                     {"file": "unknown.pdf", "decision": "UNCERTAIN", "violations": [], "uncertainties": [4]}]
        report = build_report(documents)
        self.assertEqual(report["schema_version"], "1.2")
        self.assertEqual(report["summary"], {"total": 3, "passed": 1, "failed": 1, "uncertain": 1})
        self.assertEqual(report["documents"], documents)

    def test_empty_report_has_zero_summary(self) -> None:
        """No documents produce empty data, not a missing documents key."""

        self.assertEqual(build_report([])["summary"], {"total": 0, "passed": 0, "failed": 0, "uncertain": 0})

    def test_pdf_label_takes_priority_over_visible_number(self) -> None:
        """Reporting describes document metadata without substituting prescribed values."""

        page = numbered_page(9, "3", "top_right")
        page.logical_label = "A-7"
        self.assertEqual(reported_page_label(page), "A-7")

    def test_unique_visible_label_is_fallback_but_ambiguous_is_unknown(self) -> None:
        """An absent PDF label does not justify picking arbitrarily among printed numbers."""

        page = numbered_page(2, "ii")
        self.assertEqual(reported_page_label(page), "ii")
        page.text_blocks.append(block(line("7", x=520, y=60, right=530)))
        self.assertIsNone(reported_page_label(page))

    def test_cover_year_is_not_a_logical_page_label(self) -> None:
        """A four-digit date near the bottom of a cover is not displayed as its page number."""

        page = Page(1, 612, 792, [block(line("2026", x=290, y=710, right=320))])
        self.assertIsNone(reported_page_label(page))

    def test_processing_exception_is_uncertain_and_redacted(self) -> None:
        """An internal exception does not become a false PASS or leak its details."""

        with patch("main.extract_document", side_effect=RuntimeError("private-path-and-secret")):
            report = verify_pdf(Path("document.pdf"), {})
        self.assertEqual(report["decision"], "UNCERTAIN")
        self.assertEqual(report["violations"], [])
        self.assertEqual(report["uncertainties"][0]["rule"], "pdf_processing")
        self.assertNotIn("private-path-and-secret", json.dumps(report))

    def test_output_suffix_and_json_yaml_equivalence(self) -> None:
        """Every supported output name yields ignored .out.yaml with equivalent structured data."""

        documents = [{"file": "tesis.pdf", "decision": "FAIL", "violations": findings_to_report([
            Violation(2, "margin", "El margen mínimo no cumple.", "margin.inner.too_small")], {2: "ii"}), "uncertainties": []}]
        with tempfile.TemporaryDirectory() as directory:
            for name in ("report", "report.yaml", "report.yml", "report.out.yaml"):
                with self.subTest(name=name):
                    output = write_yaml_report(documents, Path(directory) / name)
                    self.assertTrue(output.name.endswith(".out.yaml"))
                    serialized = output.read_text(encoding="utf-8")
                    self.assertIn("mínimo", serialized)
                    self.assertEqual(yaml.safe_load(serialized), json.loads(json.dumps(build_report(documents))))
