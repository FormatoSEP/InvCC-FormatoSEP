"""Read shared noncompliance codes without defining detection or mutations."""

from pathlib import Path

import yaml

DEFAULT_ERRORS = Path(__file__).resolve().parent.parent / "errors.yaml"


def load_error_ids(path: Path = DEFAULT_ERRORS) -> dict[str, int]:
    """Flatten nested catalog paths and require unique positive numeric IDs."""

    catalog = yaml.safe_load(path.read_text(encoding="utf-8"))
    result: dict[str, int] = {}

    def visit(node: dict, prefix: str = "") -> None:
        if not isinstance(node, dict) or not node:
            raise ValueError(f"The error catalog must contain nonempty mappings: {prefix}")
        for key, value in node.items():
            if not isinstance(key, str) or not key or "." in key:
                raise ValueError(f"Invalid error catalog key: {key!r}")
            code = f"{prefix}.{key}" if prefix else key
            if isinstance(value, dict):
                visit(value, code)
            elif type(value) is int and value > 0:
                result[code] = value
            else:
                raise ValueError(f"Error ID must be a positive integer: {code}")

    visit(catalog)
    if len(set(result.values())) != len(result):
        raise ValueError("Numeric error IDs must be unique")
    return result
