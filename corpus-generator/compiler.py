"""Compile temporary LaTeX sources into final PDF files."""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess


def compile_thesis(document_dir: Path, output_pdf: Path) -> tuple[bool, str]:
    """Compile a temporary thesis project and copy its PDF on success."""
    build_dir = document_dir / ".build"
    build_dir.mkdir(exist_ok=True)
    environment = os.environ.copy()
    environment.update(
        {
            "FORCE_SOURCE_DATE": "1",
            "SOURCE_DATE_EPOCH": "946684800",
            "TZ": "UTC",
        }
    )
    command = [
        "latexmk",
        "-pdf",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        f"-outdir={build_dir}",
        "thesis.tex",
    ]
    completed = subprocess.run(
        command,
        cwd=document_dir,
        env=environment,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    log = completed.stdout
    built_pdf = build_dir / "thesis.pdf"
    if completed.returncode == 0 and built_pdf.exists():
        shutil.copyfile(built_pdf, output_pdf)
        return True, log
    return False, log
