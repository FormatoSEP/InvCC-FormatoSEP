"""Command-line entry point for single-PDF and folder verification."""

import sys
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from shared.error_catalog import load_error_ids
from extractor import extract_document
from models import Page, VerificationResult, Violation
from page_numbering_verifier import find_number_candidates
from rules_reader import load_rules
from verifier import verify_document


def reported_page_label(page: Page) -> str | None:
    """Prefer PDF labels, otherwise use an unambiguous visible edge number."""

    if page.logical_label:
        return page.logical_label
    candidates = {line.text.strip() for line in find_number_candidates(page)
                  if not (page.number <= 2 and line.text.strip().isdigit()
                          and len(line.text.strip()) == 4)}
    return next(iter(candidates)) if len(candidates) == 1 else None


def findings_to_report(findings: list[Violation], page_labels: dict[int, str | None] | None = None) -> list[dict[str, Any]]:
    """Group by rule and noncompliance code, resolving numeric IDs from YAML."""

    error_ids = load_error_ids()

    groups: dict[tuple[str, str | None], dict[str, Any]] = {}
    for finding in findings:
        group = groups.setdefault(
            (finding.rule, finding.violation_id),
            {
                "rule": finding.rule,
                "violation_id": finding.violation_id,
                "violation_numeric_id": error_ids.get(finding.violation_id),
                "message": finding.message,
                "evidence": [],
            },
        )
        group["evidence"].append(
            {"page": finding.page_number,
             "logical_page": (page_labels or {}).get(finding.page_number),
             "description": finding.message}
        )
    for group in groups.values():
        if len(group["evidence"]) > 1:
            group["message"] = (
                f"{len(group['evidence'])} hallazgos para la regla {group['rule']}."
            )
    return list(groups.values())


def verify_pdf(pdf_path: Path, rules: dict[str, Any]) -> dict[str, Any]:
    """Verify one PDF and convert its result to the version 1.0 contract."""

    page_labels = {}
    try:
        document = extract_document(pdf_path)
        page_labels = {page.number: reported_page_label(page) for page in document.pages}
        result = verify_document(document, rules)
    except Exception:
        result = VerificationResult(
            violations=[],
            uncertainties=[
                Violation(None, "pdf_processing", "No fue posible completar el análisis del PDF.")
            ],
        )

    return {
        "file": pdf_path.name,
        "decision": result.decision,
        "violations": findings_to_report(result.violations, page_labels),
        "uncertainties": findings_to_report(result.uncertainties, page_labels),
    }


def print_pdf_result(pdf_result: dict[str, Any]) -> None:
    """Print the decision and both kinds of findings."""

    if pdf_result["decision"] == "PASS":
        print("Verification passed")
        return

    print(f"Verification: {pdf_result['decision']}")
    for kind in ("violations", "uncertainties"):
        for finding in pdf_result[kind]:
            for evidence in finding["evidence"]:
                location = (
                    f"Page {evidence['page']}"
                    if evidence["page"] is not None
                    else "Document"
                )
                print(
                    f"- {location} [{kind}: {finding['rule']}; "
                    f"violation_id={finding['violation_id']}; "
                    f"violation_numeric_id={finding['violation_numeric_id']}]: "
                    f"{evidence['description']}"
                )


def summarize_results(pdf_results: list[dict[str, Any]]) -> dict[str, int]:
    """Count mutually exclusive document decisions."""

    return {
        "total": len(pdf_results),
        "passed": sum(result["decision"] == "PASS" for result in pdf_results),
        "failed": sum(result["decision"] == "FAIL" for result in pdf_results),
        "uncertain": sum(result["decision"] == "UNCERTAIN" for result in pdf_results),
    }


def build_report(pdf_results: list[dict[str, Any]]) -> dict[str, Any]:
    """Build a versioned report from document verification results."""

    return {
        "schema_version": "1.0",
        "summary": summarize_results(pdf_results),
        "documents": pdf_results,
    }


def write_yaml_report(
    pdf_results: list[dict[str, Any]], output_path: Path
) -> Path:
    """Write a versioned report with an .out.yaml suffix and return its path."""

    if not output_path.name.endswith(".out.yaml"):
        if output_path.suffix.lower() in {".yaml", ".yml"}:
            output_path = output_path.with_suffix(".out.yaml")
        else:
            output_path = output_path.with_name(output_path.name + ".out.yaml")

    report = build_report(pdf_results)
    with output_path.open("w", encoding="utf-8") as output_file:
        yaml.safe_dump(
            report,
            output_file,
            allow_unicode=True,
            sort_keys=False,
        )

    return output_path


def main() -> None:
    """Parse command-line paths and run single or batch verification."""

    if len(sys.argv) not in (3, 4):
        print(
            "Usage: python main.py <rules-file.yaml> "
            "<pdf-file-or-folder> [output.out.yaml]"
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
            output_path = write_yaml_report([pdf_result], output_path)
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
        else Path("verification-results.out.yaml")
    )
    output_path = write_yaml_report(pdf_results, output_path)

    summary = summarize_results(pdf_results)
    print(
        f"Verified {summary['total']} PDFs: {summary['passed']} passed, "
        f"{summary['failed']} failed, {summary['uncertain']} uncertain"
    )
    print(f"Report written to {output_path}")


if __name__ == "__main__":
    main()
