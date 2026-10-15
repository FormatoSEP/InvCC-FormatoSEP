"""Exercise the local proxy without contacting a CAPTCHA provider or private API."""

import http.client
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dev_server import FrontendHandler


class ProxyTests(unittest.TestCase):
    """Check the public asset boundary, fixed routes, and server-only credential."""

    @classmethod
    def setUpClass(cls):
        """Start one ephemeral localhost server for the test suite."""

        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FrontendHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        """Close the test server and its worker thread."""

        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def request(self, method, path, body=None, headers=None):
        """Read one complete HTTP response from the local server."""

        connection = http.client.HTTPConnection(*self.server.server_address, timeout=5)
        try:
            connection.request(method, path, body=body, headers=headers or {})
            response = connection.getresponse()
            return response.status, response.read()
        finally:
            connection.close()

    def test_only_public_assets_are_served(self):
        """Never expose environment files, paths outside public, or proxy secrets."""

        for path in ("/", "/styles.css", "/app.js"):
            self.assertEqual(self.request("GET", path)[0], 200)
        for path in ("/.env", "/../.env", "/dev_server.py", "/api/anything"):
            self.assertEqual(self.request("GET", path)[0], 404)
        self.assertEqual(self.request("POST", "/api/config")[0], 404)

    def test_proxy_fails_closed_without_configuration(self):
        """Missing credentials must not lead to unauthenticated upstream calls."""

        with patch.dict(os.environ, {"VERIFICATION_API_TOKEN": ""}):
            self.assertEqual(self.request("GET", "/api/config")[0], 503)

    def test_proxy_forwards_only_fixed_target_and_server_auth(self):
        """Ignore browser credentials and preserve multipart data exactly."""

        # Bind the real client above before replacing the upstream constructor.
        client_type = http.client.HTTPConnection
        upstream = Mock()
        response = upstream.getresponse.return_value
        response.status = 200
        response.getheader.return_value = "application/json"
        response.read.return_value = b'{"summary": {}}'
        headers = {"Content-Type": "multipart/form-data; boundary=test",
                   "Authorization": "Bearer browser-supplied-secret"}
        with patch.dict(os.environ, {"VERIFICATION_API_TOKEN": "a" * 40,
                                    "API_BASE_URL": "http://private-api:8000"}):
            connection = client_type(*self.server.server_address, timeout=5)
            try:
                with patch("dev_server.http.client.HTTPConnection", return_value=upstream):
                    connection.request("POST", "/api/verify?target=https://evil.example", body=b"raw multipart", headers=headers)
                    result = connection.getresponse()
                    self.assertEqual(result.status, 200)
                    self.assertEqual(result.read(), b'{"summary": {}}')
                arguments = upstream.request.call_args
                self.assertEqual(arguments.args, ("POST", "/verify"))
                self.assertEqual(arguments.kwargs["body"], b"raw multipart")
                self.assertEqual(arguments.kwargs["headers"]["Authorization"], "Bearer " + "a" * 40)
            finally:
                connection.close()

    def test_proxy_rejects_foreign_origins_and_non_multipart_uploads(self):
        """Reject browser cross-origin submissions before contacting the API."""

        with patch.dict(os.environ, {"VERIFICATION_API_TOKEN": "a" * 40}):
            status, _ = self.request("POST", "/api/verify", b"body", {"Origin": "https://evil.example"})
            self.assertEqual(status, 403)
            self.assertEqual(self.request("POST", "/api/verify", b"body")[0], 400)


if __name__ == "__main__":
    unittest.main()
