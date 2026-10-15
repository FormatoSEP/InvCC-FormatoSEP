"""Accept one uploaded PDF and return the rule-based verifier report as JSON."""

import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import yaml
from flask import Flask, jsonify, request
from werkzeug.exceptions import RequestEntityTooLarge

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "rule-based-verifier"))

from main import build_report, verify_pdf
from rules_reader import load_rules


app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
app.json.ensure_ascii = False
RULESETS = {
    path.stem: path for path in PROJECT_ROOT.glob("*.yaml")
    if path.name != "errors.yaml" and not path.name.endswith(".out.yaml")
}


@app.post("/verify")
def verify():
    """Verify multipart field file using a ruleset supplied in form or query."""

    ruleset = request.form.get("ruleset") or request.args.get("ruleset", "")
    if ruleset.endswith(".yaml"):
        ruleset = ruleset[:-5]
    if ruleset not in RULESETS:
        return jsonify(error="Unknown or missing ruleset", rulesets=sorted(RULESETS)), 400

    uploads = list(request.files.items(multi=True))
    if len(uploads) != 1 or uploads[0][0] != "file":
        return jsonify(error="Provide exactly one PDF in the file field"), 400
    upload = uploads[0][1]
    filename = Path((upload.filename or "").replace("\\", "/")).name
    if not filename or Path(filename).suffix.lower() != ".pdf":
        return jsonify(error="The uploaded file must have a .pdf filename"), 400

    try:
        rules = load_rules(RULESETS[ruleset])
    except (OSError, ValueError, yaml.YAMLError):
        app.logger.exception("Could not load ruleset %s", ruleset)
        return jsonify(error="Could not load the selected ruleset"), 500

    with TemporaryDirectory(prefix="pdf-verification-") as directory:
        # The upload name is used only in the report, never as a disk path.
        pdf_path = Path(directory) / "input.pdf"
        upload.save(pdf_path)
        result = verify_pdf(pdf_path, rules)
    result["file"] = filename
    return jsonify(build_report([result]))


@app.errorhandler(RequestEntityTooLarge)
def upload_too_large(error):
    """Return a JSON error when the request exceeds the upload limit."""

    return jsonify(error="Request exceeds the 25 MiB upload limit"), 413
