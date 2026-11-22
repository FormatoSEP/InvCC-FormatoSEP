"""Test config-relative paths, source hashes and safe output separation."""

import hashlib
from pathlib import Path
import tempfile
import unittest

import yaml

from analysis import run_analysis
from fixtures import document, expected_error, finding, report, truth


class AnalysisTests(unittest.TestCase):
    """Use tiny YAML inputs rather than the live corpus or external model output."""

    def setUp(self):
        """Create a complete experiment in a disposable directory."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.config = {"dataset_role": "development", "ruleset": "test", "ground_truth": "truth.yaml",
                       "error_catalog": "catalog.yaml", "output": "output", "reports": {"test": "report.yaml"},
                       "evaluated_codes": ["margin.inner.too_small"]}
        for name, data in (("catalog.yaml", {"margin": {"inner": {"too_small": 1}}}),
                           ("truth.yaml", truth(expected_error("margin.inner.too_small"))),
                           ("report.yaml", report(document(violations=[finding("margin.inner.too_small")])))):
            (self.directory / name).write_text(yaml.safe_dump(data), encoding="utf-8")

    def run_config(self):
        """Write and execute configuration without optional plotting dependencies."""
        path = self.directory / "config.yaml"
        path.write_text(yaml.safe_dump(self.config), encoding="utf-8")
        return run_analysis(path, charts=False)

    def test_paths_are_relative_to_config_and_hashes_match(self):
        result, manifest, output = self.run_config()
        self.assertEqual(result["models"]["test"]["micro"]["tp"], 1)
        self.assertEqual(output, (self.directory / "output").resolve())
        path = self.directory / "report.yaml"
        self.assertEqual(manifest["inputs"]["report:test"]["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertTrue((output / "metrics.yaml").exists())
        self.assertTrue((output / "manifest.yaml").exists())

    def test_output_cannot_contain_source_inputs(self):
        self.config["output"] = "."
        with self.assertRaisesRegex(ValueError, "separate"):
            self.run_config()

    def test_neutral_cases_are_applied_and_recorded_in_manifest(self):
        """Pass the common neutral policy from YAML through scoring and provenance."""
        (self.directory / "truth.yaml").write_text(yaml.safe_dump(truth()))
        self.config["neutral_cases"] = [{"document_id": "thesis_0001",
                                         "code": "margin.inner.too_small", "reason": "Ambiguous"}]
        result, manifest, _ = self.run_config()
        self.assertEqual(result["models"]["test"]["micro"]["fp"], 0)
        self.assertEqual(result["models"]["test"]["micro"]["units"], 0)
        self.assertEqual(manifest["neutral_cases"], self.config["neutral_cases"])

    def test_repeated_metrics_are_identical_and_sources_unchanged(self):
        source = (self.directory / "report.yaml").read_bytes()
        first, _, _ = self.run_config()
        second, _, _ = self.run_config()
        self.assertEqual(first, second)
        self.assertEqual((self.directory / "report.yaml").read_bytes(), source)
