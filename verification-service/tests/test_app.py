"""Check HTTP inputs and JSON equivalence with the verifier's YAML output."""

import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from app import PROJECT_ROOT, app


class VerificationServiceTests(unittest.TestCase):
    """Exercise the service with actual PDFs and invalid multipart requests."""

    def setUp(self) -> None:
        """Create an isolated request client for each test."""

        app.config["TESTING"] = True
        self.client = app.test_client()
        self.corpus = PROJECT_ROOT / "corpus-generator" / "output" / "corpus"

    def test_json_matches_cli_yaml_for_each_ruleset(self) -> None:
        """Both entry points produce identical reports, including inherited rules."""

        pdf = self.corpus / "thesis_0001.pdf"
        for ruleset in ("sep-regulation", "sep-guide"):
            with self.subTest(ruleset=ruleset), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "expected.out.yaml"
                subprocess.run(
                    [sys.executable, str(PROJECT_ROOT / "rule-based-verifier" / "main.py"),
                     str(PROJECT_ROOT / f"{ruleset}.yaml"), str(pdf), str(output)],
                    check=True, capture_output=True,
                )
                with pdf.open("rb") as file:
                    response = self.client.post("/verify", data={"ruleset": ruleset, "file": (file, pdf.name)})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json(), yaml.safe_load(output.read_text()))

    def test_ruleset_query_and_verification_failure(self) -> None:
        """A valid request with a failing PDF returns a report rather than HTTP 400."""

        pdf = self.corpus / "thesis_0002.pdf"
        with pdf.open("rb") as file:
            response = self.client.post("/verify?ruleset=sep-regulation.yaml", data={"file": (file, pdf.name)})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["documents"][0]["decision"], "FAIL")

    def test_missing_or_unknown_ruleset(self) -> None:
        """Ruleset parameters select names, never arbitrary filesystem paths."""

        for ruleset in (None, "unknown", "../sep-guide", "errors"):
            with self.subTest(ruleset=ruleset):
                data = {} if ruleset is None else {"ruleset": ruleset}
                response = self.client.post("/verify", data=data)
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())

    def test_missing_wrong_or_multiple_uploads(self) -> None:
        """Each request must have one named PDF upload."""

        inputs = [
            {},
            {"file": (io.BytesIO(b"data"), "notes.txt")},
            {"file": (io.BytesIO(b"data"), "")},
            {"other": (io.BytesIO(b"data"), "test.pdf")},
            {"file": [(io.BytesIO(b"a"), "one.pdf"), (io.BytesIO(b"b"), "two.pdf")]},
        ]
        for files in inputs:
            with self.subTest(fields=list(files)):
                response = self.client.post("/verify", data={"ruleset": "sep-guide", **files})
                self.assertEqual(response.status_code, 400)
                self.assertIn("error", response.get_json())

    def test_unreadable_pdf_uses_verifier_uncertainty_contract(self) -> None:
        """An unreadable PDF preserves the CLI's processing-uncertainty result."""

        response = self.client.post("/verify", data={
            "ruleset": "sep-regulation", "file": (io.BytesIO(b"not a PDF"), "broken.pdf"),
        })
        self.assertEqual(response.status_code, 200)
        result = response.get_json()["documents"][0]
        self.assertEqual(result["decision"], "UNCERTAIN")
        self.assertEqual(result["uncertainties"][0]["rule"], "pdf_processing")

    def test_upload_name_is_not_used_as_a_path(self) -> None:
        """The original basename is preserved without trusting directory components."""

        pdf = self.corpus / "thesis_0001.pdf"
        with pdf.open("rb") as file:
            response = self.client.post("/verify", data={
                "ruleset": "sep-regulation", "file": (file, "../../thesis.pdf"),
            })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["documents"][0]["file"], "thesis.pdf")

    def test_oversized_upload_returns_json(self) -> None:
        """Oversized requests receive an HTTP error in JSON rather than HTML."""

        previous = app.config["MAX_CONTENT_LENGTH"]
        try:
            app.config["MAX_CONTENT_LENGTH"] = 100
            response = self.client.post("/verify", data={
                "ruleset": "sep-guide", "file": (io.BytesIO(b"x" * 200), "large.pdf"),
            })
            self.assertEqual(response.status_code, 413)
            self.assertIn("error", response.get_json())
        finally:
            app.config["MAX_CONTENT_LENGTH"] = previous


if __name__ == "__main__":
    unittest.main()
