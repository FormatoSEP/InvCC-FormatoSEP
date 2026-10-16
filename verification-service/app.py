"""Accept one uploaded PDF and return the rule-based verifier report as JSON."""

import sys
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
import pymupdf
from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from security import authorized, configuration_ready, validate_captcha

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "rule-based-verifier"))

from main import build_report, verify_pdf
from rules_reader import load_rules


app = Flask(__name__)
app.config.update(
    MAX_FILE_BYTES=int(os.environ.get("MAX_FILE_SIZE_MB", "25")) * 1024 * 1024,
    APP_ENV=os.environ.get("APP_ENV", "production"),
    API_TOKEN=os.environ.get("VERIFICATION_API_TOKEN", ""),
    TURNSTILE_SITE_KEY=os.environ.get("TURNSTILE_SITE_KEY", ""),
    TURNSTILE_SECRET_KEY=os.environ.get("TURNSTILE_SECRET_KEY", ""),
    TURNSTILE_HOSTNAMES={name.strip() for name in os.environ.get("TURNSTILE_HOSTNAMES", "").split(",") if name.strip()},
    MAX_FORM_PARTS=10,
)
app.config["MAX_CONTENT_LENGTH"] = app.config["MAX_FILE_BYTES"] + 1024 * 1024
app.json.ensure_ascii = False
RULESETS = {
    path.stem: path for path in PROJECT_ROOT.glob("*.yaml")
    if path.name != "errors.yaml" and not path.name.endswith(".out.yaml")
}
CATEGORY_LABELS = {
    "document_structure": "Estructura del documento", "page_size": "Tamaño de página",
    "margin": "Márgenes", "page_numbering": "Numeración", "line_spacing": "Interlineado",
    "typography": "Tipografía",
}


@app.before_request
def authenticate():
    """Fail closed before parsing uploads when integration settings are missing."""

    if not configuration_ready():
        return jsonify(error="El servicio no está configurado. Contacta con la administración."), 503
    if not authorized():
        return jsonify(error="Acceso no autorizado."), 401


@app.after_request
def response_headers(response):
    """Prevent caching of document results and content-type guessing."""

    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/config")
def public_config():
    """Expose only browser-safe settings through the authenticated proxy."""

    profiles = []
    for name, path in sorted(RULESETS.items()):
        rules = load_rules(path)
        profiles.append({
            "id": name,
            "label": {"sep-regulation": "Reglamento SEP", "sep-guide": "Guía SEP"}.get(name, name),
            "categories": [{"id": key, "label": label} for key, label in CATEGORY_LABELS.items()
                           if rules.get(key) is not None],
        })
    return jsonify(max_file_bytes=app.config["MAX_FILE_BYTES"],
                   turnstile_site_key=app.config["TURNSTILE_SITE_KEY"], rulesets=profiles)


@app.post("/verify")
def verify():
    """Verify multipart field file using a ruleset supplied in form or query."""

    ruleset = request.form.get("ruleset") or request.args.get("ruleset", "")
    if ruleset.endswith(".yaml"):
        ruleset = ruleset[:-5]
    if ruleset not in RULESETS:
        return jsonify(error="Selecciona un conjunto de reglas válido."), 400

    uploads = list(request.files.items(multi=True))
    if len(uploads) != 1 or uploads[0][0] != "file":
        return jsonify(error="Envía exactamente un PDF en el campo file."), 400
    upload = uploads[0][1]
    filename = Path((upload.filename or "").replace("\\", "/")).name
    if not filename or Path(filename).suffix.lower() != ".pdf":
        return jsonify(error="El archivo debe tener extensión .pdf."), 400

    upload.stream.seek(0, 2)
    size = upload.stream.tell()
    upload.stream.seek(0)
    if size == 0:
        return jsonify(error="El PDF está vacío."), 400
    if size > app.config["MAX_FILE_BYTES"]:
        return jsonify(error="El PDF supera el tamaño máximo permitido."), 413

    accepted, available = validate_captcha(request.form.get("captcha_token", ""))
    if not available:
        return jsonify(error="No se pudo validar el CAPTCHA. Inténtalo nuevamente."), 503
    if not accepted:
        return jsonify(error="Completa nuevamente el CAPTCHA antes de enviar."), 400

    try:
        rules = load_rules(RULESETS[ruleset])
    except (OSError, ValueError, yaml.YAMLError):
        app.logger.exception("Could not load ruleset %s", ruleset)
        return jsonify(error="No se pudieron cargar las reglas seleccionadas."), 500

    with TemporaryDirectory(prefix="pdf-verification-") as directory:
        # The upload name is used only in the report, never as a disk path.
        pdf_path = Path(directory) / "input.pdf"
        upload.save(pdf_path)
        try:
            with pymupdf.open(pdf_path) as pdf:
                if not pdf.is_pdf or pdf.needs_pass or len(pdf) == 0:
                    return jsonify(error="Envía un PDF legible, con páginas y sin contraseña."), 400
        except (RuntimeError, ValueError):
            return jsonify(error="El archivo no es un PDF válido o está dañado."), 400
        result = verify_pdf(pdf_path, rules)
    for finding in result["uncertainties"]:
        if finding["rule"] == "pdf_processing":
            finding["message"] = "No fue posible completar el análisis del PDF."
            finding["evidence"] = [{"page": None, "logical_page": None, "description": finding["message"]}]
    result["file"] = filename
    return jsonify(build_report([result]))


@app.errorhandler(RequestEntityTooLarge)
def upload_too_large(error):
    """Return a JSON error when the request exceeds the upload limit."""

    return jsonify(error="La petición supera el tamaño máximo permitido."), 413


@app.errorhandler(Exception)
def unexpected_error(error):
    """Keep internal paths and exception details out of HTTP responses."""

    if isinstance(error, HTTPException):
        return jsonify(error="Petición no válida."), error.code
    app.logger.error("Verification request failed (%s)", type(error).__name__)
    return jsonify(error="No se pudo completar la petición."), 500
