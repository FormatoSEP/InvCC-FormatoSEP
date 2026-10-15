"""Authenticate server integrations and validate Turnstile tokens server-side."""

import hmac

import requests
from flask import current_app, request

TEST_SITE_KEYS = {
    "1x00000000000000000000AA", "2x00000000000000000000AB",
    "1x00000000000000000000BB", "2x00000000000000000000BB",
    "3x00000000000000000000FF",
}
TEST_SECRET_KEYS = {
    "1x0000000000000000000000000000000AA",
    "2x0000000000000000000000000000000AA",
    "3x0000000000000000000000000000000AA",
}


def configuration_ready() -> bool:
    """Require secrets and forbid provider test keys outside development."""

    config = current_app.config
    if not all(config.get(key) for key in (
        "API_TOKEN", "TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY", "TURNSTILE_HOSTNAMES",
    )) or len(config["API_TOKEN"]) < 32 or config["API_TOKEN"].startswith("replace-"):
        return False
    test_keys = (config["TURNSTILE_SITE_KEY"] in TEST_SITE_KEYS
                 or config["TURNSTILE_SECRET_KEY"] in TEST_SECRET_KEYS)
    return not test_keys or config["APP_ENV"] == "development"


def authorized() -> bool:
    """Accept only the private integration's bearer credential."""

    supplied = request.headers.get("Authorization", "")
    expected = "Bearer " + current_app.config["API_TOKEN"]
    return hmac.compare_digest(supplied.encode(), expected.encode())


def validate_captcha(token: str) -> tuple[bool, bool]:
    """Return (accepted, provider_available); never accept a token locally."""

    if not token or len(token) > 2048:
        return False, True
    config = current_app.config
    try:
        response = requests.post(
            "https://challenges.cloudflare.com/turnstile/v0/siteverify",
            data={"secret": config["TURNSTILE_SECRET_KEY"], "response": token},
            timeout=10,
        )
        response.raise_for_status()
        result = response.json()
        if not isinstance(result, dict):
            return False, False
    except (requests.RequestException, ValueError):
        return False, False
    if result.get("success") is not True:
        return False, True
    if (config["APP_ENV"] == "development"
            and config["TURNSTILE_SECRET_KEY"] in TEST_SECRET_KEYS):
        return True, True
    return (result.get("hostname") in config["TURNSTILE_HOSTNAMES"]
            and result.get("action") == "verify-document"), True
