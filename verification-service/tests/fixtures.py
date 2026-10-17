"""Isolated Flask configuration and temporary PDF fixtures for service tests."""

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import pymupdf

from app import app


SERVICE_CONFIG = {
    "TESTING": True,
    "APP_ENV": "production",
    "API_TOKEN": "test-integration-token-at-least-32-characters",
    "TURNSTILE_SITE_KEY": "unit-test-site",
    "TURNSTILE_SECRET_KEY": "unit-test-secret",
    "TURNSTILE_HOSTNAMES": {"localhost"},
}


class ServiceTestCase(unittest.TestCase):
    """Provide authenticated requests with a mocked CAPTCHA provider."""

    def setUp(self):
        """Restore global configuration and patches after every test."""
        configuration = patch.dict(app.config, SERVICE_CONFIG)
        configuration.start()
        self.addCleanup(configuration.stop)
        provider = patch("security.requests.post")
        self.captcha = provider.start()
        self.addCleanup(provider.stop)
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

    def submission(self, token="valid-token", *, filename="sample.pdf", ruleset="sep-regulation", content=None):
        """Submit fresh multipart streams so requests cannot reuse closed files."""
        return self.client.post("/verify", data={
            "file": (io.BytesIO(self.pdf.read_bytes() if content is None else content), filename),
            "ruleset": ruleset, "captcha_token": token,
        })


def verification_result(decision="PASS"):
    """Return a minimal verifier result with its real public contract."""
    return {"file": "input.pdf", "decision": decision, "violations": [], "uncertainties": []}
