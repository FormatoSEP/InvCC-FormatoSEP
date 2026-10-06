"""Load verifier configuration from YAML."""

from pathlib import Path
from typing import Any

import yaml


def load_rules(yaml_path: str | Path) -> dict[str, Any]:
    """Read a YAML rule file and require a top-level mapping."""

    with open(yaml_path, encoding="utf-8") as file:
        rules = yaml.safe_load(file)

    if not isinstance(rules, dict):
        raise ValueError("The YAML file must contain a mapping of rules")

    return rules
