"""Check HTTP inputs and JSON equivalence with the verifier's YAML output."""

import io
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml
import requests
import pymupdf

from app import PROJECT_ROOT, app


class VerificationServiceTests(unittest.TestCase):
    """Exercise the service with actual PDFs and invalid multipart requests."""

    def setUp(self) -> None:
        """Create an isolated request client for each test."""

        app.config["TESTING"] = True
        app.config.update(
            APP_ENV="production", API_TOKEN="test-integration-token-at-least-32-characters",
            TURNSTILE_SITE_KEY="unit-test-site", TURNSTILE_SECRET_KEY="unit-test-secret",
            TURNSTILE_HOSTNAMES={"localhost"},
        )
        self.captcha = patch("security.requests.post").start()
        self.addCleanup(patch.stopall)
        self.captcha.return_value.json.return_value = {
            "success": True, "hostname": "localhost", "action": "verify-document",
        }
        self.client = app.test_client()
        self.client.environ_base["HTTP_AUTHORIZATION"] = "Bearer " + app.config["API_TOKEN"]
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.pdf = Path(directory.name) / "sample.pdf"
        with pymupdf.open() as document:
            page = document.new_page(width=500, height=700)
            page.insert_text((100, 100), "Minimal PDF fixture, intentionally missing thesis sections.")
            document.save(self.pdf)

    def test_json_matches_cli_yaml_for_each_ruleset(self) -> None:
        """Both entry points produce identical reports, including inherited rules."""

        pdf = self.pdf
        for ruleset in ("sep-regulation", "sep-guide"):
            with self.subTest(ruleset=ruleset), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "expected.out.yaml"
                subprocess.run(
                    [sys.executable, str(PROJECT_ROOT / "rule-based-verifier" / "main.py"),
                     str(PROJECT_ROOT / f"{ruleset}.yaml"), str(pdf), str(output)],
                    check=True, capture_output=True,
                )
                with pdf.open("rb") as file:
                    response = self.client.post("/verify", data={"ruleset": ruleset, "captcha_token": "valid-token", "file": (file, pdf.name)})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get_json(), yaml.safe_load(output.read_text()))

    def test_ruleset_query_and_verification_failure(self) -> None:
        """A valid request with a failing PDF returns a report rather than HTTP 400."""

        pdf = self.pdf
        with pdf.open("rb") as file:
            response = self.client.post("/verify?ruleset=sep-regulation.yaml", data={"captcha_token": "valid-token", "file": (file, pdf.name)})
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

    def test_unreadable_pdf_is_rejected_by_backend(self) -> None:
        """Renaming arbitrary bytes to .pdf cannot pass backend validation."""

        response = self.client.post("/verify", data={
            "ruleset": "sep-regulation", "captcha_token": "valid-token",
            "file": (io.BytesIO(b"not a PDF"), "broken.pdf"),
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())

    def test_upload_name_is_not_used_as_a_path(self) -> None:
        """The original basename is preserved without trusting directory components."""

        pdf = self.pdf
        with pdf.open("rb") as file:
            response = self.client.post("/verify", data={
                "ruleset": "sep-regulation", "captcha_token": "valid-token",
                "file": (file, "../../thesis.pdf"),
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

    def submission(self, token: str = "valid-token"):
        """Send a valid PDF through the same HTTP endpoint as the frontend."""

        pdf = self.pdf
        with pdf.open("rb") as file:
            return self.client.post("/verify", data={
                "file": (file, pdf.name), "ruleset": "sep-regulation", "captcha_token": token,
            })

    def test_authentication_cannot_be_bypassed(self) -> None:
        """Calling the API directly requires the private integration credential."""

        for credential in ("", "Bearer wrong"):
            self.client.environ_base["HTTP_AUTHORIZATION"] = credential
            with patch("app.verify_pdf") as verify:
                self.assertEqual(self.submission().status_code, 401)
                verify.assert_not_called()
        self.captcha.assert_not_called()

    def test_missing_invalid_and_replayed_captcha_prevent_processing(self) -> None:
        """Every submission requires provider validation before PDF processing."""

        with patch("app.verify_pdf") as verify:
            self.assertEqual(self.submission("").status_code, 400)
            self.captcha.assert_not_called()
            self.captcha.return_value.json.return_value = {"success": False, "error-codes": ["timeout-or-duplicate"]}
            self.assertEqual(self.submission().status_code, 400)
            verify.assert_not_called()

    def test_hostname_action_and_provider_failure(self) -> None:
        """Tokens for another site/action and unavailable providers fail closed."""

        with patch("app.verify_pdf") as verify:
            for data in ({"success": True, "hostname": "other.example", "action": "verify-document"},
                         {"success": True, "hostname": "localhost", "action": "other"}):
                self.captcha.return_value.json.return_value = data
                self.assertEqual(self.submission().status_code, 400)
            self.captcha.side_effect = requests.Timeout("private upstream details")
            response = self.submission()
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private upstream", response.get_data(as_text=True))
            verify.assert_not_called()

    def test_production_rejects_test_keys_and_missing_secrets(self) -> None:
        """Production cannot accidentally accept public Turnstile testing keys."""

        app.config["TURNSTILE_SITE_KEY"] = "1x00000000000000000000AA"
        self.assertEqual(self.submission().status_code, 503)
        app.config["TURNSTILE_SITE_KEY"] = "unit-test-site"
        app.config["API_TOKEN"] = ""
        self.assertEqual(self.submission().status_code, 503)

    def test_config_exposes_no_secrets(self) -> None:
        """Only public settings and configured rule categories reach the browser."""

        response = self.client.get("/config")
        self.assertEqual(response.status_code, 200)
        text = response.get_data(as_text=True)
        self.assertNotIn(app.config["API_TOKEN"], text)
        self.assertNotIn(app.config["TURNSTILE_SECRET_KEY"], text)
        self.assertEqual({p["id"] for p in response.get_json()["rulesets"]}, {"sep-guide", "sep-regulation"})


if __name__ == "__main__":
    unittest.main()
