"""Exercise HTTP validation, report serialization and temporary-file cleanup."""

from copy import deepcopy
import io
from pathlib import Path
from unittest.mock import patch

import pymupdf
import yaml

import app as service
from fixtures import ServiceTestCase, verification_result


class RequestTests(ServiceTestCase):
    """Validate incoming requests before invoking document verification."""

    def test_form_ruleset_takes_precedence_over_query(self):
        with patch.object(service, "load_rules", return_value={"selected": "guide"}) as load, patch.object(
                service, "verify_pdf", return_value=verification_result()):
            response = self.client.post("/verify?ruleset=sep-regulation", data={
                "ruleset": "sep-guide.yaml", "captcha_token": "token",
                "file": (io.BytesIO(self.pdf.read_bytes()), "sample.pdf")})
        self.assertEqual(response.status_code, 200)
        load.assert_called_once_with(service.RULESETS["sep-guide"])

    def test_extension_is_case_insensitive_and_mime_is_not_trusted(self):
        with patch.object(service, "verify_pdf", return_value=verification_result()) as verify:
            response = self.client.post("/verify", data={
                "ruleset": "sep-regulation", "captcha_token": "token",
                "file": (io.BytesIO(self.pdf.read_bytes()), "THESIS.PDF", "text/plain")})
        self.assertEqual(response.status_code, 200)
        verify.assert_called_once()

    def test_empty_upload_is_rejected_before_captcha(self):
        with patch.object(service, "verify_pdf") as verify:
            self.assertEqual(self.submission(content=b"").status_code, 400)
            verify.assert_not_called()
        self.captcha.assert_not_called()

    def test_file_limit_is_checked_independently_of_request_limit(self):
        with patch.dict(service.app.config, MAX_FILE_BYTES=len(self.pdf.read_bytes()) - 1), patch.object(service, "verify_pdf") as verify:
            self.assertEqual(self.submission().status_code, 413)
            verify.assert_not_called()
        self.captcha.assert_not_called()

    def test_file_size_limit_is_inclusive(self):
        with patch.dict(service.app.config, MAX_FILE_BYTES=len(self.pdf.read_bytes())), patch.object(service, "verify_pdf", return_value=verification_result()):
            self.assertEqual(self.submission().status_code, 200)

    def test_unknown_ruleset_never_opens_pdf_or_calls_provider(self):
        with patch.object(service.pymupdf, "open") as open_pdf, patch.object(service, "verify_pdf") as verify:
            self.assertEqual(self.submission(ruleset="../../secret.yaml").status_code, 400)
            open_pdf.assert_not_called()
            verify.assert_not_called()
        self.captcha.assert_not_called()

    def test_invalid_captcha_never_loads_rules_or_opens_pdf(self):
        self.captcha.return_value.json.return_value = {"success": False}
        with patch.object(service, "load_rules") as load, patch.object(service.pymupdf, "open") as open_pdf:
            self.assertEqual(self.submission().status_code, 400)
            load.assert_not_called()
            open_pdf.assert_not_called()

    def test_spoofed_pdf_mime_cannot_bypass_content_validation(self):
        with patch.object(service, "verify_pdf") as verify:
            response = self.client.post("/verify", data={
                "ruleset": "sep-regulation", "captcha_token": "token",
                "file": (io.BytesIO(b"<html>not a PDF</html>"), "sample.pdf", "application/pdf")})
        self.assertEqual(response.status_code, 400)
        verify.assert_not_called()

    def test_password_protected_pdf_is_rejected(self):
        with pymupdf.open(self.pdf) as document:
            content = document.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                                       owner_pw="owner", user_pw="password")
        with patch.object(service, "verify_pdf") as verify:
            self.assertEqual(self.submission(content=content).status_code, 400)
            verify.assert_not_called()

    def test_non_pdf_document_supported_by_pymupdf_is_rejected(self):
        with pymupdf.open(self.pdf) as document:
            image = document[0].get_pixmap().tobytes("png")
        with patch.object(service, "verify_pdf") as verify:
            self.assertEqual(self.submission(content=image).status_code, 400)
            verify.assert_not_called()

    def test_extra_file_field_is_rejected(self):
        response = self.client.post("/verify", data={"ruleset": "sep-regulation",
            "file": (io.BytesIO(b"pdf"), "one.pdf"),
            "extra": (io.BytesIO(b"pdf"), "two.pdf")})
        self.assertEqual(response.status_code, 400)
        self.captcha.assert_not_called()

    def test_json_body_is_not_accepted_as_upload(self):
        response = self.client.post("/verify?ruleset=sep-regulation", json={"file": "content"})
        self.assertEqual(response.status_code, 400)
        self.captcha.assert_not_called()

    def test_windows_upload_name_is_reduced_to_basename(self):
        with patch.object(service, "verify_pdf", return_value=verification_result()):
            # Quoted multipart filenames escape each literal backslash.
            response = self.submission(filename=r"C:\\private\\tesis.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["documents"][0]["file"], "tesis.pdf")

    def test_excessive_multipart_parts_are_rejected(self):
        with patch.object(service, "verify_pdf") as verify:
            response = self.client.post("/verify", data={
                "ruleset": "sep-regulation", "captcha_token": "token",
                "file": (io.BytesIO(self.pdf.read_bytes()), "sample.pdf"),
                **{f"extra_{index}": "value" for index in range(service.app.config["MAX_FORM_PARTS"])}})
        self.assertEqual(response.status_code, 413)
        verify.assert_not_called()
        self.captcha.assert_not_called()

    def test_document_without_pages_is_rejected(self):
        with patch.object(service.pymupdf, "open") as open_pdf, patch.object(service, "verify_pdf") as verify:
            document = open_pdf.return_value.__enter__.return_value
            document.is_pdf = True
            document.needs_pass = False
            document.__len__.return_value = 0
            self.assertEqual(self.submission().status_code, 400)
            verify.assert_not_called()

    def test_authentication_precedes_payload_parsing_on_all_routes(self):
        self.client.environ_base["HTTP_AUTHORIZATION"] = "Bearer wrong"
        with patch.object(service, "verify_pdf") as verify:
            for route in ("/verify", "/config", "/unknown"):
                response = self.client.post(route, data=b"x" * 200,
                                            content_type="multipart/form-data; boundary=invalid")
                self.assertEqual(response.status_code, 401)
            verify.assert_not_called()
        self.captcha.assert_not_called()

    def test_unconfigured_service_fails_before_authentication(self):
        with patch.dict(service.app.config, API_TOKEN=""), patch.object(service, "authorized") as authorize:
            self.assertEqual(self.client.get("/config").status_code, 503)
            authorize.assert_not_called()


class ResponseTests(ServiceTestCase):
    """Keep the JSON contract equivalent to the verifier report."""

    def test_each_document_decision_is_http_success(self):
        for decision, key in (("PASS", "passed"), ("FAIL", "failed"), ("UNCERTAIN", "uncertain")):
            with self.subTest(decision=decision), patch.object(service, "verify_pdf", return_value=verification_result(decision)):
                response = self.submission()
                report = response.get_json()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(report["schema_version"], "1.0")
                self.assertEqual(report["summary"], {"total": 1, "passed": int(key == "passed"),
                                                      "failed": int(key == "failed"), "uncertain": int(key == "uncertain")})
                self.assertEqual(report["documents"][0]["decision"], decision)

    def test_evidence_and_spanish_messages_are_preserved(self):
        result = verification_result("FAIL")
        finding = {"rule": "margin", "violation_id": "margin.outer.too_small",
                   "violation_numeric_id": 123, "message": "Margen insuficiente: página física 3.",
                   "evidence": [{"page": 3, "logical_page": "ii", "description": "Márgenes: 1,5 cm."}]}
        result["violations"] = [deepcopy(finding)]
        with patch.object(service, "verify_pdf", return_value=result):
            response = self.submission(filename="tesis_á.pdf")
        self.assertEqual(response.get_json()["documents"][0]["violations"], [finding])
        self.assertIn("Márgenes", response.get_data(as_text=True))
        self.assertEqual(response.get_json()["documents"][0]["file"], "tesis_á.pdf")

    def test_processing_details_are_sanitized(self):
        result = verification_result("UNCERTAIN")
        result["uncertainties"] = [{"rule": "pdf_processing", "message": "secret /private/path",
                                     "evidence": [{"page": 1, "description": "internal trace"}]}]
        with patch.object(service, "verify_pdf", return_value=result):
            response = self.submission()
        text = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("/private/path", text)
        self.assertNotIn("internal trace", text)
        finding = response.get_json()["documents"][0]["uncertainties"][0]
        self.assertEqual(finding["evidence"], [{"page": None, "logical_page": None, "description": finding["message"]}])

    def test_pdf_is_temporary_and_only_rules_and_path_are_passed(self):
        captured = []
        sentinel = {"test": "selected rules"}

        def verify(path, rules):
            """Inspect the upload while it exists inside verification."""
            self.assertIsInstance(path, Path)
            self.assertEqual(path.name, "input.pdf")
            self.assertEqual(path.read_bytes(), self.pdf.read_bytes())
            self.assertIs(rules, sentinel)
            captured.append(path)
            return verification_result()

        with patch.object(service, "load_rules", return_value=sentinel), patch.object(service, "verify_pdf", side_effect=verify):
            response = self.submission(filename="../../tesis.pdf")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(captured[0].exists())
        self.assertFalse(captured[0].parent.exists())

    def test_temporary_pdf_is_removed_on_verifier_exception(self):
        captured = []

        def fail(path, rules):
            """Record the temporary path before emulating an internal failure."""
            captured.append(path)
            raise RuntimeError("secret internal path")

        with patch.object(service, "verify_pdf", side_effect=fail), self.assertLogs(service.app.logger, level="ERROR"):
            response = self.submission()
        self.assertEqual(response.status_code, 500)
        self.assertFalse(captured[0].parent.exists())
        self.assertNotIn("secret internal path", response.get_data(as_text=True))

    def test_temporary_directory_is_removed_for_invalid_pdf(self):
        paths = []
        real_directory = service.TemporaryDirectory

        def directory(*args, **kwargs):
            """Track a real temporary directory without replacing its cleanup."""
            temporary = real_directory(*args, **kwargs)
            paths.append(Path(temporary.name))
            return temporary

        with patch.object(service, "TemporaryDirectory", side_effect=directory):
            response = self.submission(content=b"invalid PDF")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(len(paths), 1)
        self.assertFalse(paths[0].exists())

    def test_rules_loading_failures_are_generic_json(self):
        for exception in (OSError("secret path"), ValueError("secret config"), yaml.YAMLError("secret syntax")):
            with self.subTest(exception=type(exception).__name__), patch.object(service, "load_rules", side_effect=exception), patch.object(service, "verify_pdf") as verify, self.assertLogs(service.app.logger, level="ERROR"):
                response = self.submission()
                self.assertEqual(response.status_code, 500)
                self.assertNotIn("secret", response.get_data(as_text=True))
                verify.assert_not_called()

    def test_unknown_routes_and_wrong_methods_return_json(self):
        for method, path, status in (("get", "/unknown", 404), ("get", "/verify", 405), ("post", "/config", 405)):
            response = getattr(self.client, method)(path)
            self.assertEqual(response.status_code, status)
            self.assertEqual(set(response.get_json()), {"error"})

    def test_security_headers_cover_success_and_error_responses(self):
        responses = [self.client.get("/config"), self.client.get("/unknown"),
                     self.submission(content=b"invalid")]
        self.client.environ_base["HTTP_AUTHORIZATION"] = ""
        responses.append(self.client.get("/config"))
        for response in responses:
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertTrue(response.is_json)
            self.assertNotIn("Access-Control-Allow-Origin", response.headers)


class ConfigurationTests(ServiceTestCase):
    """Expose rule-driven public settings, never credentials or filesystem paths."""

    def test_config_uses_configured_limit_and_public_site_key(self):
        with patch.dict(service.app.config, MAX_FILE_BYTES=12345):
            response = self.client.get("/config")
        self.assertEqual(response.get_json()["max_file_bytes"], 12345)
        self.assertEqual(response.get_json()["turnstile_site_key"], "unit-test-site")
        self.captcha.assert_not_called()

    def test_additional_profiles_use_their_name_and_configured_categories(self):
        with patch.dict(service.RULESETS, {"custom": Path("/private/custom.yaml")}, clear=True), patch.object(
                service, "load_rules", return_value={"margin": {}, "typography": None}):
            response = self.client.get("/config")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["rulesets"], [{"id": "custom", "label": "custom",
                          "categories": [{"id": "margin", "label": "Márgenes"}]}])
        self.assertNotIn("/private", response.get_data(as_text=True))

    def test_inherited_guide_categories_are_loaded_from_rules(self):
        profiles = {profile["id"]: profile for profile in self.client.get("/config").get_json()["rulesets"]}
        for name, path in service.RULESETS.items():
            rules = service.load_rules(path)
            expected = {key for key in service.CATEGORY_LABELS if rules.get(key) is not None}
            self.assertEqual({item["id"] for item in profiles[name]["categories"]}, expected)

    def test_config_loading_errors_do_not_leak_secrets(self):
        with patch.object(service, "load_rules", side_effect=OSError("secret rules path")), self.assertLogs(service.app.logger, level="ERROR"):
            response = self.client.get("/config")
        self.assertEqual(response.status_code, 500)
        self.assertNotIn("secret rules path", response.get_data(as_text=True))
