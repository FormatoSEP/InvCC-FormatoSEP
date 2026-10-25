"""Compare corpus ground truth with a verifier YAML report independently."""

import argparse
from pathlib import Path

import yaml


def compare_records(truth: list[dict], report: dict) -> dict:
    """Require identical IDs and page sets; keep uncertainties separate from matches."""

    expected = {record["document_id"]: record for record in truth}
    actual = {Path(record["file"]).stem: record for record in report["documents"]}
    differences = []
    matched_errors = 0
    page_errors = 0
    uncertainties = []
    for document_id in sorted(expected.keys() | actual.keys()):
        if document_id not in expected or document_id not in actual:
            differences.append({"document_id": document_id,
                                "problem": "unexpected_document" if document_id not in expected else "missing_document"})
            continue
        document = actual[document_id]
        if document["uncertainties"]:
            uncertainties.append({"document_id": document_id, "findings": document["uncertainties"]})
        findings = {}
        for finding in document["violations"]:
            findings.setdefault(finding["violation_id"], []).extend(finding["evidence"])
        errors = {error["id"]: error for error in expected[document_id]["errors"]}
        for identifier in sorted(errors.keys() | findings.keys(), key=str):
            difference = {"document_id": document_id, "id": identifier}
            if identifier not in errors:
                differences.append({**difference, "problem": "unexpected_error"})
            elif identifier not in findings:
                differences.append({**difference, "problem": "missing_error"})
            elif errors[identifier]["scope"] == "document":
                # A global expected error matches its code even if the verifier
                # only lists some affected pages or provides no page evidence.
                matched_errors += 1
            else:
                page_errors += 1
                expected_pages = set(errors[identifier]["pages"])
                reported_pages = {item["page"] for item in findings[identifier] if item["page"] is not None}
                unlocated = any(item["page"] is None for item in findings[identifier])
                if expected_pages != reported_pages or unlocated:
                    differences.append({**difference, "problem": "page_mismatch",
                                        "expected_pages": sorted(expected_pages),
                                        "reported_pages": sorted(reported_pages),
                                        "missing_pages": sorted(expected_pages - reported_pages),
                                        "extra_pages": sorted(reported_pages - expected_pages),
                                        "unlocated_evidence": unlocated})
                else:
                    matched_errors += 1
        expected_decision = "FAIL" if errors else "PASS"
        if document["decision"] != expected_decision:
            differences.append({"document_id": document_id, "problem": "decision_mismatch",
                                "expected": expected_decision, "reported": document["decision"]})
    return {"summary": {"documents": len(expected), "matched_errors": matched_errors,
                        "compared_page_errors": page_errors, "differences": len(differences),
                        "documents_with_uncertainties": len(uncertainties)},
            "differences": differences, "uncertainties": uncertainties}


def main() -> int:
    """Write a comparison report and fail the command when a mismatch exists."""

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ground_truth", type=Path)
    parser.add_argument("verification_results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    truth = yaml.safe_load(args.ground_truth.read_text(encoding="utf-8"))
    report = yaml.safe_load(args.verification_results.read_text(encoding="utf-8"))
    comparison = compare_records(truth, report)
    args.output.write_text(yaml.safe_dump(comparison, sort_keys=False, allow_unicode=True), encoding="utf-8")
    print(yaml.safe_dump(comparison["summary"], sort_keys=False).strip())
    return int(bool(comparison["differences"]))


if __name__ == "__main__":
    raise SystemExit(main())
