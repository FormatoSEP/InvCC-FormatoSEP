"""Serve static assets and a fixed local API proxy without exposing credentials."""

import argparse
import http.client
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

PUBLIC = Path(__file__).resolve().parent / "public"
ASSETS = {"/": ("index.html", "text/html; charset=utf-8"),
          "/index.html": ("index.html", "text/html; charset=utf-8"),
          "/styles.css": ("styles.css", "text/css; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8")}


class FrontendHandler(BaseHTTPRequestHandler):
    """Serve only public assets and proxy two explicitly allowed API endpoints."""

    def reply(self, status: int, data: bytes, content_type: str = "application/json") -> None:
        """Send a bounded response without caching PDF findings."""

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.end_headers()
        self.wfile.write(data)

    def error_json(self, status: int, message: str) -> None:
        """Return a short error without disclosing private upstream information."""

        self.reply(status, json.dumps({"error": message}, ensure_ascii=False).encode())

    def proxy(self, method: str, target: str) -> None:
        """Forward a request to the configured backend with server-only auth."""

        token = os.environ.get("VERIFICATION_API_TOKEN", "")
        if len(token) < 32 or token.startswith("replace-"):
            self.error_json(503, "El proxy no está configurado.")
            return
        try:
            upstream = urlsplit(os.environ.get("API_BASE_URL", "http://127.0.0.1:8000"))
            upstream_port = upstream.port
        except ValueError:
            self.error_json(503, "El proxy no está configurado.")
            return
        if upstream.scheme not in ("http", "https") or not upstream.hostname or upstream.username or upstream.password:
            self.error_json(503, "El proxy no está configurado.")
            return
        body = None
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        if method == "POST":
            origin = self.headers.get("Origin")
            if origin and origin != "http://" + self.headers.get("Host", ""):
                self.error_json(403, "Origen no autorizado.")
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self.error_json(400, "Petición no válida.")
                return
            limit = (int(os.environ.get("MAX_FILE_SIZE_MB", "25")) + 1) * 1024 * 1024
            if length <= 0 or self.headers.get("Transfer-Encoding"):
                self.error_json(400, "Petición no válida.")
                return
            if length > limit:
                self.error_json(413, "El archivo supera el tamaño máximo permitido.")
                return
            content_type = self.headers.get("Content-Type", "")
            if not content_type.startswith("multipart/form-data;"):
                self.error_json(400, "Envía el documento como formulario multipart.")
                return
            body = self.rfile.read(length)
            if len(body) != length:
                self.error_json(400, "La carga del documento no se completó.")
                return
            headers["Content-Type"] = content_type
        connection_type = http.client.HTTPSConnection if upstream.scheme == "https" else http.client.HTTPConnection
        connection = connection_type(upstream.hostname, upstream_port, timeout=130)
        try:
            connection.request(method, upstream.path.rstrip("/") + target, body=body, headers=headers)
            response = connection.getresponse()
            data = response.read(16 * 1024 * 1024 + 1)
            if len(data) > 16 * 1024 * 1024 or "application/json" not in response.getheader("Content-Type", ""):
                self.error_json(502, "El servicio devolvió una respuesta no válida.")
                return
            # Redirects and upstream cookies are intentionally never forwarded.
            if 300 <= response.status < 400:
                self.error_json(502, "No se pudo contactar con el servicio.")
                return
            self.reply(response.status, data)
        except (OSError, http.client.HTTPException):
            self.error_json(502, "No se pudo conectar con el servicio de verificación.")
        finally:
            connection.close()

    def do_GET(self) -> None:
        """Serve an asset or the browser-safe configuration endpoint."""

        path = urlsplit(self.path).path
        if path == "/api/config":
            self.proxy("GET", "/config")
        elif path in ASSETS:
            filename, content_type = ASSETS[path]
            self.reply(200, (PUBLIC / filename).read_bytes(), content_type)
        else:
            self.error_json(404, "Recurso no encontrado.")

    def do_POST(self) -> None:
        """Proxy verification requests only; client-provided targets are ignored."""

        if urlsplit(self.path).path == "/api/verify":
            self.proxy("POST", "/verify")
        else:
            self.error_json(404, "Recurso no encontrado.")


def main() -> None:
    """Start the development server on configurable localhost coordinates."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.environ.get("FRONTEND_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("FRONTEND_PORT", "8080")))
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), FrontendHandler) as server:
        print(f"Frontend: http://{args.host}:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
