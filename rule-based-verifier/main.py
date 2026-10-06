"""Command-line entry point for single-PDF and folder verification."""

import sys
from pathlib import Path
from typing import Any

import yaml

from extractor import extract_document
from rules_reader import load_rules
from verifier import verify_document


def verify_pdf(pdf_path: Path, rules: dict[str, Any]) -> dict[str, Any]:
    """Verify one PDF and convert its result to report-ready data."""

    try:
        document = extract_document(pdf_path)
        result = verify_document(document, rules)
        violations = [
            {
                "rule": violation.rule,
                "page": violation.page_number,
                "message": violation.message,
            }
            for violation in result.violations
        ]
    except Exception as error:
        violations = [
            {
                "rule": "pdf_processing",
                "page": None,
                "message": f"Could not process PDF: {error}",
            }
        ]

    return {
        "file": pdf_path.name,
        "passed": not violations,
        "violations": violations,
    }


def print_pdf_result(pdf_result: dict[str, Any]) -> None:
    """Print one PDF result in a compact human-readable form."""

    if pdf_result["passed"]:
        print("Verification passed")
        return

    for violation in pdf_result["violations"]:
        location = (
            f"Page {violation['page']}"
            if violation["page"] is not None
            else "Document"
        )
        print(
            f"- {location} [{violation['rule']}]: "
            f"{violation['message']}"
        )


def write_yaml_report(
    pdf_results: list[dict[str, Any]], output_path: Path
) -> None:
    """Write deterministic verification results as a YAML report."""

    passed = sum(result["passed"] for result in pdf_results)
    report = {
        "summary": {
            "total": len(pdf_results),
            "passed": passed,
            "failed": len(pdf_results) - passed,
        },
        "documents": pdf_results,
    }
    with output_path.open("w", encoding="utf-8") as output_file:
        yaml.safe_dump(
            report,
            output_file,
            allow_unicode=True,
            sort_keys=False,
        )


def main() -> None:
    """Parse command-line paths and run single or batch verification."""

    if len(sys.argv) not in (3, 4):
        print(
            "Usage: python main.py <rules.yaml> "
            "<pdf-file-or-folder> [output.yaml]"
        )
        raise SystemExit(1)

    rules = load_rules(sys.argv[1])
    input_path = Path(sys.argv[2])

    if input_path.is_file():
        if input_path.suffix.lower() != ".pdf":
            print(f"Input file is not a PDF: {input_path}")
            raise SystemExit(1)

        pdf_result = verify_pdf(input_path, rules)
        if len(sys.argv) == 4:
            output_path = Path(sys.argv[3])
            write_yaml_report([pdf_result], output_path)
            print(f"Report written to {output_path}")
        else:
            print_pdf_result(pdf_result)
        return

    if not input_path.is_dir():
        print(f"Input path does not exist: {input_path}")
        raise SystemExit(1)

    pdf_paths = sorted(
        (
            path
            for path in input_path.iterdir()
            if path.is_file() and path.suffix.lower() == ".pdf"
        ),
        key=lambda path: path.name.casefold(),
    )
    if not pdf_paths:
        print(f"No PDF files found in: {input_path}")
        raise SystemExit(1)

    pdf_results = [verify_pdf(path, rules) for path in pdf_paths]
    output_path = (
        Path(sys.argv[3])
        if len(sys.argv) == 4
        else Path("verification-results.yaml")
    )
    write_yaml_report(pdf_results, output_path)

    passed = sum(result["passed"] for result in pdf_results)
    print(
        f"Verified {len(pdf_results)} PDFs: {passed} passed, "
        f"{len(pdf_results) - passed} failed"
    )
    print(f"Report written to {output_path}")


if __name__ == "__main__":
    main()
