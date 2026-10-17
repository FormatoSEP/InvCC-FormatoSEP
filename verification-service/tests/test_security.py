"""Test authentication and CAPTCHA independently of uploads and the network."""

import unittest
from unittest.mock import patch

from flask import Flask
import requests

from fixtures import SERVICE_CONFIG
import security


class SecurityTestCase(unittest.TestCase):
    """Use an independent Flask app to avoid global service configuration."""

    def setUp(self):
        """Create a local application context with configured credentials."""
        self.app = Flask(__name__)
        self.app.config.update(SERVICE_CONFIG)
        context = self.app.app_context()
        context.push()
        self.addCleanup(context.pop)


class SecurityTests(SecurityTestCase):
    """Check required configuration and bearer credentials."""

    def test_complete_production_configuration_is_ready(self):
        self.assertTrue(security.configuration_ready())

    def test_each_required_setting_is_mandatory(self):
        for key in ("API_TOKEN", "TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY", "TURNSTILE_HOSTNAMES"):
            for empty in (None, "", set()):
                with self.subTest(key=key, empty=empty), patch.dict(self.app.config, {key: empty}):
                    self.assertFalse(security.configuration_ready())

    def test_short_and_placeholder_credentials_are_rejected(self):
        for token in ("a" * 31, "replace-" + "x" * 40):
            with patch.dict(self.app.config, {"API_TOKEN": token}):
                self.assertFalse(security.configuration_ready())

    def test_credential_minimum_length_is_inclusive(self):
        self.app.config["API_TOKEN"] = "a" * 32
        self.assertTrue(security.configuration_ready())

    def test_all_public_test_keys_are_rejected_in_production(self):
        for setting, keys in (("TURNSTILE_SITE_KEY", security.TEST_SITE_KEYS),
                              ("TURNSTILE_SECRET_KEY", security.TEST_SECRET_KEYS)):
            for key in keys:
                with self.subTest(setting=setting, key=key), patch.dict(self.app.config, {setting: key}):
                    self.assertFalse(security.configuration_ready())

    def test_test_keys_require_explicit_development_mode(self):
        self.app.config.update(TURNSTILE_SITE_KEY=next(iter(security.TEST_SITE_KEYS)),
                               TURNSTILE_SECRET_KEY=next(iter(security.TEST_SECRET_KEYS)))
        for environment, expected in (("development", True), ("production", False), ("staging", False), ("", False)):
            self.app.config["APP_ENV"] = environment
            self.assertEqual(security.configuration_ready(), expected)

    def test_exact_bearer_credential_is_required(self):
        correct = "Bearer " + self.app.config["API_TOKEN"]
        for supplied in ("", correct.lower(), correct + " ", correct + "x", "Basic abc", "Bearer ñ", correct):
            with self.subTest(supplied=supplied), self.app.test_request_context(headers={"Authorization": supplied}):
                self.assertEqual(security.authorized(), supplied == correct)


class CaptchaTests(SecurityTestCase):
    """Exercise provider outcomes without making external HTTP requests."""

    def setUp(self):
        """Mock the HTTP boundary and keep response validation real."""
        super().setUp()
        provider = patch("security.requests.post")
        self.provider = provider.start()
        self.addCleanup(provider.stop)
        self.result = {"success": True, "hostname": "localhost", "action": "verify-document"}
        self.provider.return_value.json.return_value = self.result

    def test_provider_receives_secret_and_response_with_timeout(self):
        self.assertEqual(security.validate_captcha("token"), (True, True))
        self.provider.assert_called_once_with(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={"secret": "unit-test-secret", "response": "token"}, timeout=10)
        self.provider.return_value.raise_for_status.assert_called_once_with()

    def test_empty_and_oversized_tokens_do_not_call_provider(self):
        for token in ("", "x" * 2049):
            self.assertEqual(security.validate_captcha(token), (False, True))
        self.provider.assert_not_called()

    def test_token_length_boundary_is_inclusive(self):
        self.assertEqual(security.validate_captcha("x" * 2048), (True, True))
        self.provider.assert_called_once()

    def test_non_mapping_provider_results_are_unavailable(self):
        for value in (None, [], True, "success"):
            self.provider.return_value.json.return_value = value
            self.assertEqual(security.validate_captcha("token"), (False, False))

    def test_success_must_be_boolean_true(self):
        for value in (False, None, 1, "true", "false"):
            self.provider.return_value.json.return_value = {**self.result, "success": value}
            self.assertEqual(security.validate_captcha("token"), (False, True))

    def test_missing_success_is_rejected(self):
        self.provider.return_value.json.return_value = {}
        self.assertEqual(security.validate_captcha("token"), (False, True))

    def test_hostname_and_action_must_match_exactly(self):
        for key, value in (("hostname", "localhost.evil"), ("hostname", "https://localhost"),
                           ("hostname", "LOCALHOST"), ("hostname", None),
                           ("action", "other"), ("action", None)):
            with self.subTest(key=key, value=value):
                self.provider.return_value.json.return_value = {**self.result, key: value}
                self.assertEqual(security.validate_captcha("token"), (False, True))

    def test_any_configured_hostname_can_match(self):
        self.app.config["TURNSTILE_HOSTNAMES"] = {"localhost", "thesis.example"}
        self.provider.return_value.json.return_value = {**self.result, "hostname": "thesis.example"}
        self.assertEqual(security.validate_captcha("token"), (True, True))

    def test_provider_network_and_http_errors_are_unavailable(self):
        for exception in (requests.Timeout(), requests.ConnectionError(), requests.HTTPError()):
            with self.subTest(exception=type(exception).__name__):
                self.provider.side_effect = exception
                self.assertEqual(security.validate_captcha("token"), (False, False))

    def test_bad_json_is_unavailable(self):
        self.provider.return_value.json.side_effect = ValueError("bad JSON")
        self.assertEqual(security.validate_captcha("token"), (False, False))

    def test_error_response_is_checked_before_json(self):
        self.provider.return_value.raise_for_status.side_effect = requests.HTTPError()
        self.assertEqual(security.validate_captcha("token"), (False, False))
        self.provider.return_value.json.assert_not_called()

    def test_development_test_secret_still_requires_provider_success(self):
        self.app.config.update(APP_ENV="development", TURNSTILE_SECRET_KEY=next(iter(security.TEST_SECRET_KEYS)))
        self.provider.return_value.json.return_value = {"success": True}
        self.assertEqual(security.validate_captcha("token"), (True, True))
        self.provider.return_value.json.return_value = {"success": False}
        self.assertEqual(security.validate_captcha("token"), (False, True))
        self.assertEqual(self.provider.call_count, 2)

    def test_development_with_real_secret_still_checks_hostname(self):
        self.app.config["APP_ENV"] = "development"
        self.provider.return_value.json.return_value = {"success": True}
        self.assertEqual(security.validate_captcha("token"), (False, True))

    def test_production_never_uses_development_hostname_bypass(self):
        self.app.config["TURNSTILE_SECRET_KEY"] = next(iter(security.TEST_SECRET_KEYS))
        self.provider.return_value.json.return_value = {"success": True}
        self.assertEqual(security.validate_captcha("token"), (False, True))
