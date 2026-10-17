"""Test proxy boundaries and failures without sockets or an upstream service."""

from contextlib import redirect_stdout
from email.message import Message
import http.client
import io
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import dev_server


class ProxyUnitTests(unittest.TestCase):
    """Keep HTTP validation real while mocking only the upstream connection."""

    def setUp(self):
        """Create a handler with in-memory request streams."""
        environment = patch.dict(os.environ, {
            "VERIFICATION_API_TOKEN": "s" * 40,
            "API_BASE_URL": "http://private-api:8000/base/",
            "MAX_FILE_SIZE_MB": "1",
        })
        environment.start()
        self.addCleanup(environment.stop)
        self.handler = object.__new__(dev_server.FrontendHandler)
        self.handler.headers = Message()
        self.handler.headers["Host"] = "localhost:8080"
        self.handler.headers["Content-Type"] = "multipart/form-data; boundary=test"
        self.handler.headers["Content-Length"] = "4"
        self.handler.rfile = io.BytesIO(b"body")
        self.handler.reply = Mock()
        connection = patch("dev_server.http.client.HTTPConnection")
        self.connection_type = connection.start()
        self.addCleanup(connection.stop)
        self.connection = self.connection_type.return_value
        self.response = self.connection.getresponse.return_value
        self.response.status = 200
        self.response.getheader.return_value = "application/json; charset=utf-8"
        self.response.read.return_value = b'{"documents": []}'

    def status(self):
        """Read the last response status from the handler's output boundary."""
        return self.handler.reply.call_args.args[0]

    def header(self, key, value):
        """Replace rather than duplicate a request header."""
        if key in self.handler.headers:
            del self.handler.headers[key]
        if value is not None:
            self.handler.headers[key] = value

    def test_get_forwards_fixed_path_and_only_server_authorization(self):
        self.header("Authorization", "Bearer browser-secret")
        self.header("Cookie", "session=private")
        self.handler.proxy("GET", "/config")
        self.assertEqual(self.status(), 200)
        self.connection_type.assert_called_once_with("private-api", 8000, timeout=130)
        self.connection.request.assert_called_once_with("GET", "/base/config", body=None,
            headers={"Authorization": "Bearer " + "s" * 40, "Accept": "application/json"})
        self.connection.close.assert_called_once_with()

    def test_post_preserves_multipart_bytes_and_content_type(self):
        self.handler.proxy("POST", "/verify")
        arguments = self.connection.request.call_args
        self.assertEqual(arguments.args, ("POST", "/base/verify"))
        self.assertEqual(arguments.kwargs["body"], b"body")
        self.assertEqual(arguments.kwargs["headers"]["Content-Type"], "multipart/form-data; boundary=test")

    def test_https_uses_tls_connection(self):
        with patch.dict(os.environ, API_BASE_URL="https://private-api:8443"), patch(
                "dev_server.http.client.HTTPSConnection", return_value=self.connection) as connection:
            self.handler.proxy("GET", "/config")
        connection.assert_called_once_with("private-api", 8443, timeout=130)
        self.connection_type.assert_not_called()

    def test_missing_short_and_placeholder_tokens_fail_closed(self):
        for token in ("", "x" * 31, "replace-" + "x" * 40):
            with self.subTest(token=token), patch.dict(os.environ, VERIFICATION_API_TOKEN=token):
                self.handler.proxy("GET", "/config")
                self.assertEqual(self.status(), 503)
        self.connection_type.assert_not_called()

    def test_invalid_upstream_configuration_fails_closed(self):
        for address in ("file:///etc/passwd", "http:///missing-host", "http://user:secret@host",
                        "http://host:bad", "http://host:99999", "http://[invalid"):
            with self.subTest(address=address), patch.dict(os.environ, API_BASE_URL=address):
                self.handler.proxy("GET", "/config")
                self.assertEqual(self.status(), 503)
        self.connection_type.assert_not_called()

    def test_foreign_origin_is_rejected(self):
        for origin in ("http://localhost:8080.evil", "https://evil.example", "null"):
            self.header("Origin", origin)
            self.handler.proxy("POST", "/verify")
            self.assertEqual(self.status(), 403)
        self.connection_type.assert_not_called()

    def test_same_origin_and_absent_origin_are_supported(self):
        for origin in ("http://localhost:8080", None):
            self.header("Origin", origin)
            self.handler.rfile = io.BytesIO(b"body")
            self.handler.proxy("POST", "/verify")
            self.assertEqual(self.status(), 200)

    def test_invalid_content_lengths_are_rejected(self):
        for length in (None, "bad", "0", "-1"):
            self.header("Content-Length", length)
            self.handler.proxy("POST", "/verify")
            self.assertEqual(self.status(), 400)
        self.connection_type.assert_not_called()

    def test_transfer_encoding_is_not_supported(self):
        self.header("Transfer-Encoding", "chunked")
        self.handler.proxy("POST", "/verify")
        self.assertEqual(self.status(), 400)
        self.connection_type.assert_not_called()

    def test_oversized_request_is_rejected_before_reading_body(self):
        self.header("Content-Length", str(2 * 1024 * 1024 + 1))
        self.handler.rfile = Mock()
        self.handler.proxy("POST", "/verify")
        self.assertEqual(self.status(), 413)
        self.handler.rfile.read.assert_not_called()
        self.connection_type.assert_not_called()

    def test_truncated_request_is_rejected(self):
        self.header("Content-Length", "5")
        self.handler.proxy("POST", "/verify")
        self.assertEqual(self.status(), 400)
        self.connection_type.assert_not_called()

    def test_non_multipart_content_types_are_rejected(self):
        for content_type in (None, "application/json", "text/plain", "multipart/form-data"):
            self.header("Content-Type", content_type)
            self.handler.proxy("POST", "/verify")
            self.assertEqual(self.status(), 400)
        self.connection_type.assert_not_called()

    def test_backend_error_status_and_json_are_preserved(self):
        for status in (400, 401, 413, 500, 503):
            self.response.status = status
            self.response.read.return_value = b'{"error": "upstream error"}'
            self.handler.proxy("GET", "/config")
            self.assertEqual(self.handler.reply.call_args.args, (status, b'{"error": "upstream error"}'))

    def test_redirects_are_not_forwarded(self):
        for status in (301, 302, 307, 308):
            self.response.status = status
            self.handler.proxy("GET", "/config")
            self.assertEqual(self.status(), 502)
        self.assertEqual(self.connection.request.call_count, 4)

    def test_non_json_responses_are_rejected(self):
        for content_type in ("", "text/html", "application/pdf"):
            self.response.getheader.return_value = content_type
            self.handler.proxy("GET", "/config")
            self.assertEqual(self.status(), 502)

    def test_response_read_is_bounded(self):
        self.handler.proxy("GET", "/config")
        self.response.read.assert_called_once_with(16 * 1024 * 1024 + 1)
        self.response.read.return_value = b"x" * (16 * 1024 * 1024 + 1)
        self.handler.proxy("GET", "/config")
        self.assertEqual(self.status(), 502)
        self.connection.close.assert_called()

    def test_upstream_errors_return_generic_json_and_close_connection(self):
        for operation in (self.connection.request, self.connection.getresponse, self.response.read):
            for exception in (OSError("secret host"), http.client.HTTPException("secret path")):
                with self.subTest(operation=operation, exception=type(exception).__name__):
                    operation.side_effect = exception
                    self.handler.proxy("GET", "/config")
                    self.assertEqual(self.status(), 502)
                    self.assertNotIn(b"secret", self.handler.reply.call_args.args[1])
                    self.connection.close.assert_called()
                    operation.side_effect = None

    def test_browser_query_cannot_choose_proxy_target(self):
        self.handler.path = "/api/verify?target=https://evil.example&ruleset=other"
        self.handler.do_POST()
        self.assertEqual(self.connection.request.call_args.args, ("POST", "/base/verify"))

    def test_unknown_and_traversal_routes_do_not_contact_upstream(self):
        for path in ("/.env", "/../.env", "/%2e%2e/.env", "/dev_server.py", "/api/unknown"):
            self.handler.path = path
            self.handler.do_GET()
            self.assertEqual(self.status(), 404)
        self.connection_type.assert_not_called()

    def test_static_assets_serve_exact_public_content(self):
        for path, (filename, content_type) in dev_server.ASSETS.items():
            self.handler.path = path + "?cache=no"
            self.handler.do_GET()
            self.assertEqual(self.handler.reply.call_args.args,
                             (200, (dev_server.PUBLIC / filename).read_bytes(), content_type))
        self.connection_type.assert_not_called()

    def test_reply_sets_security_headers_without_upstream_cookies(self):
        handler = object.__new__(dev_server.FrontendHandler)
        handler.send_response = Mock()
        handler.send_header = Mock()
        handler.end_headers = Mock()
        handler.wfile = io.BytesIO()
        handler.reply(200, b"{}")
        headers = dict(call.args for call in handler.send_header.call_args_list)
        self.assertEqual(headers["Content-Length"], "2")
        self.assertEqual(headers["Cache-Control"], "no-store")
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")
        self.assertEqual(headers["Referrer-Policy"], "strict-origin-when-cross-origin")
        self.assertNotIn("Set-Cookie", headers)
        self.assertEqual(handler.wfile.getvalue(), b"{}")

    def test_error_json_is_safe_utf8(self):
        self.handler.error_json(400, "Petición inválida.")
        self.assertEqual(json.loads(self.handler.reply.call_args.args[1]), {"error": "Petición inválida."})


class ServerCliTests(unittest.TestCase):
    """Check bind configuration without starting an actual listener."""

    def test_environment_defaults_and_explicit_cli_overrides(self):
        for arguments, address in ((["dev_server.py"], ("127.0.0.2", 9090)),
                                    (["dev_server.py", "--host", "localhost", "--port", "9091"], ("localhost", 9091))):
            with patch.dict(os.environ, FRONTEND_HOST="127.0.0.2", FRONTEND_PORT="9090"), patch.object(
                    sys, "argv", arguments), patch.object(dev_server, "ThreadingHTTPServer") as server, redirect_stdout(io.StringIO()):
                dev_server.main()
                server.assert_called_once_with(address, dev_server.FrontendHandler)
                server.return_value.__enter__.return_value.serve_forever.assert_called_once_with()
