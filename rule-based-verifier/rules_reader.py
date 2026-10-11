"""Load verifier configuration from YAML."""

from pathlib import Path
from typing import Any

import yaml


def load_rules(yaml_path: str | Path) -> dict[str, Any]:
    """Load rules, resolving an optional parent relative to the child file."""

    rules = _load_rules(Path(yaml_path).resolve(), ())
    structure = rules.get("document_structure", {})
    sections = structure.get("presentation_sections")
    if isinstance(sections, dict):
        order = structure["presentation_order"]
        if len(order) != len(set(order)) or set(order) != set(sections):
            raise ValueError("presentation_order must list each presentation section exactly once")
        structure["presentation_sections"] = [
            {**sections[section_id], "id": section_id}
            for section_id in order
        ]
    return rules


def merge_rules(parent: dict[str, Any], child: dict[str, Any]) -> dict[str, Any]:
    """Merge mappings recursively; child scalars and lists replace parents."""

    merged = parent.copy()
    for key, value in child.items():
        if isinstance(merged.get(key), dict) and isinstance(value, dict):
            merged[key] = merge_rules(merged[key], value)
        else:
            merged[key] = value
    return merged


def _load_rules(path: Path, ancestors: tuple[Path, ...]) -> dict[str, Any]:
    """Resolve one inheritance chain, rejecting repeated paths and bad YAML."""

    if path in ancestors:
        chain = " -> ".join(str(item) for item in (*ancestors, path))
        raise ValueError(f"Circular rule inheritance: {chain}")

    with path.open(encoding="utf-8") as file:
        rules = yaml.safe_load(file)

    if not isinstance(rules, dict):
        raise ValueError(f"The YAML file must contain a mapping of rules: {path}")

    if "extends" not in rules:
        return rules

    parent_reference = rules.pop("extends")
    if not isinstance(parent_reference, str) or not parent_reference.strip():
        raise ValueError(f"'extends' must be a non-empty path string: {path}")

    parent_path = (path.parent / parent_reference).resolve()
    parent_rules = _load_rules(parent_path, (*ancestors, path))
    return merge_rules(parent_rules, rules)
