"""Compatibility import for the shared noncompliance catalog loader."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shared.error_catalog import DEFAULT_ERRORS, load_error_ids
