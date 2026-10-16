"""Small, independent examples of ground truth and verifier reports."""


def finding(identifier: str | None, pages: tuple = (None,), rule: str = "margin") -> dict:
    """Build a finding with physical-page evidence and Spanish observations."""

    return {
        "rule": rule,
        "violation_id": identifier,
        "violation_numeric_id": None,
        "message": "Observación de prueba.",
        "evidence": [{"page": page, "logical_page": None, "description": "El margen no cumple."}
                     for page in pages],
    }


def document(name: str = "thesis_0001", violations: list | None = None,
             uncertainties: list | None = None, decision: str | None = None) -> dict:
    """Build a document with a decision consistent with its findings by default."""

    violations = violations if violations is not None else []
    uncertainties = uncertainties if uncertainties is not None else []
    return {
        "file": name + ".pdf",
        "decision": decision or ("FAIL" if violations else "UNCERTAIN" if uncertainties else "PASS"),
        "violations": violations,
        "uncertainties": uncertainties,
    }


def report(*documents: dict) -> dict:
    """Build the versioned report without importing verifier code."""

    return {
        "schema_version": "1.0",
        "summary": {
            "total": len(documents),
            "passed": sum(item["decision"] == "PASS" for item in documents),
            "failed": sum(item["decision"] == "FAIL" for item in documents),
            "uncertain": sum(item["decision"] == "UNCERTAIN" for item in documents),
        },
        "documents": list(documents),
    }


def truth(*errors: dict, name: str = "thesis_0001") -> list[dict]:
    """Build one expected document, with an empty error list for a valid thesis."""

    return [{"document_id": name, "errors": list(errors)}]


def expected_error(identifier: str, pages: tuple | None = None) -> dict:
    """Use document scope unless physical pages are explicitly supplied."""

    if pages is None:
        return {"id": identifier, "scope": "document"}
    return {"id": identifier, "scope": "page", "pages": list(pages)}
