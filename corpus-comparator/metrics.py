"""Evaluate explicit document/code units, preserving abstentions and physical-page evidence."""

from collections import Counter
from itertools import combinations
from pathlib import Path
import statistics


def ratio(numerator, denominator):
    """Use null, not an invented zero or perfect score, for undefined metrics."""
    return numerator / denominator if denominator else None


def scores(rows):
    """Summarize decided and abstained units without counting abstentions as true negatives."""
    counts = Counter(row["outcome"] for row in rows)
    tp, fp, fn, tn, ap, an = (counts[key] for key in ("TP", "FP", "FN", "TN", "AP", "AN"))
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "abstained_positive": ap, "abstained_negative": an,
        "units": len(rows), "positive_support": tp + fn + ap,
        "negative_support": tn + fp + an,
        "coverage": ratio(tp + fp + fn + tn, len(rows)),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn + ap),
        "f1": ratio(2 * tp, 2 * tp + fp + fn + ap),
        "decided_recall": ratio(tp, tp + fn),
        "decided_f1": ratio(2 * tp, 2 * tp + fp + fn),
    }


def positive_pages(values):
    """Require actual positive integer page numbers rather than booleans or logical labels."""
    if not isinstance(values, list) or any(type(value) is not int or value < 1 for value in values):
        raise ValueError("Physical pages must be lists of positive integers")
    return set(values)


def index_truth(truth):
    """Validate annotations and reject duplicate document or error identities."""
    if not isinstance(truth, list) or not truth:
        raise ValueError("Ground truth must be a nonempty list")
    result = {}
    for record in truth:
        name = record["document_id"]
        if not isinstance(name, str) or not name or name in result:
            raise ValueError(f"Invalid or duplicate ground-truth document: {name}")
        errors = {}
        if not isinstance(record["errors"], list):
            raise ValueError("Ground-truth errors must be a list")
        for error in record["errors"]:
            code = error["id"]
            if not isinstance(code, str) or not code or code in errors:
                raise ValueError(f"Invalid or duplicate error: {name}/{code}")
            if error["scope"] == "page":
                if not positive_pages(error.get("pages")):
                    raise ValueError("Page-scoped errors need physical pages")
            elif error["scope"] != "document" or "pages" in error:
                raise ValueError("Document-scoped errors must omit pages")
            errors[code] = error
        result[name] = errors
    return result


def index_report(report, catalog, optional_page_findings=()):
    """Validate reports, allowing empty evidence for explicitly global layout errors."""
    if not isinstance(report, dict) or report.get("schema_version") not in ("1.0", "1.2") or not isinstance(report.get("documents"), list):
        raise ValueError("Expected a version 1.0 or 1.2 verification report")
    result = {}
    for document in report["documents"]:
        filename = document["file"]
        if not isinstance(filename, str) or Path(filename).name != filename or "\\" in filename:
            raise ValueError("Reports must use filenames, not paths")
        name = Path(filename).stem
        if not name or name in result:
            raise ValueError(f"Duplicate or empty report document: {name}")
        for kind in ("violations", "uncertainties"):
            if not isinstance(document.get(kind), list):
                raise ValueError(f"{kind} must be a list")
            for finding in document[kind]:
                code = finding["violation_id"]
                numeric = finding["violation_numeric_id"]
                if code is not None and (not isinstance(code, str) or not code):
                    raise ValueError("Invalid noncompliance code")
                if numeric is not None and (type(numeric) is not int or numeric < 1):
                    raise ValueError("Invalid numeric error ID")
                if numeric is not None and numeric != catalog.get(code):
                    raise ValueError(f"Numeric ID disagrees with catalog: {code}")
                for field in ("rule", "message"):
                    if not isinstance(finding.get(field), str) or not finding[field].strip():
                        raise ValueError(f"Finding requires {field}")
                evidence = finding.get("evidence")
                pages_optional = kind == "violations" and (name, code) in optional_page_findings
                if not isinstance(evidence, list) or (not evidence and not pages_optional):
                    raise ValueError("Findings require nonempty evidence")
                for item in evidence:
                    page = item["page"]
                    if page is not None:
                        positive_pages([page])
                    label = item.get("logical_page")
                    if label is not None and (not isinstance(label, str) or not label):
                        raise ValueError("Invalid logical page label")
                    if not isinstance(item.get("description"), str) or not item["description"].strip():
                        raise ValueError("Evidence requires a description")
        decision = "FAIL" if document["violations"] else "UNCERTAIN" if document["uncertainties"] else "PASS"
        if document["decision"] != decision:
            raise ValueError(f"Inconsistent document decision: {name}")
        result[name] = document
    expected_summary = {"total": len(result), **{
        key: sum(document["decision"] == decision for document in result.values())
        for key, decision in (("passed", "PASS"), ("failed", "FAIL"), ("uncertain", "UNCERTAIN"))}}
    summary = report.get("summary")
    if (not isinstance(summary, dict) or any(type(value) is not int or value < 0 for value in summary.values())
            or summary != expected_summary):
        raise ValueError("Report summary does not match documents")
    return result


def localization(expected, documents, codes):
    """Evaluate annotated page-scoped errors, including missed codes in the all-case denominator."""
    records = []
    for name, errors in expected.items():
        for code, error in errors.items():
            if code not in codes or error["scope"] != "page":
                continue
            evidence = [item for finding in documents[name]["violations"]
                        if finding["violation_id"] == code for item in finding["evidence"]]
            reported = {item["page"] for item in evidence if item["page"] is not None}
            gold = set(error["pages"])
            unlocated = any(item["page"] is None for item in evidence)
            records.append({"document_id": name, "code": code, "category": code.split(".")[0],
                            "expected_pages": sorted(gold), "reported_pages": sorted(reported),
                            "detected": bool(evidence), "unlocated": unlocated,
                            "exact": gold == reported and not unlocated,
                            "tp": len(gold & reported), "fp": len(reported - gold), "fn": len(gold - reported)})
    tp, fp, fn = (sum(row[key] for row in records) for key in ("tp", "fp", "fn"))
    exact, detected = sum(row["exact"] for row in records), sum(row["detected"] for row in records)
    return {"records": records, "expected_cases": len(records), "detected_cases": detected,
            "exact_cases": exact, "exact_all": ratio(exact, len(records)),
            "exact_detected": ratio(exact, detected), "tp": tp, "fp": fp, "fn": fn,
            "precision": ratio(tp, tp + fp), "recall": ratio(tp, tp + fn),
            "f1": ratio(2 * tp, 2 * tp + fp + fn),
            "unlocated_cases": sum(row["unlocated"] for row in records)}


def evaluate_model(expected, documents, codes, uncertainty_categories, neutral_cases=None):
    """Build one auditable row per document/code and preserve uncoded/out-of-scope findings."""
    rows, uncoded, uncertainties, out_of_scope = [], [], [], []
    neutral_cases = neutral_cases or {}
    neutral = []
    categories = {code.split(".")[0] for code in codes}
    for name, errors in expected.items():
        document = documents[name]
        detected = {finding["violation_id"] for finding in document["violations"]}
        abstained = set()
        for finding in document["uncertainties"]:
            uncertainties.append({"document_id": name, **finding})
            code = finding["violation_id"]
            if code is not None:
                abstained.add(code)
            else:
                category = uncertainty_categories.get(finding["rule"])
                if category is None:
                    raise ValueError(f"Configure uncertainty category for rule: {finding['rule']}")
                abstained.update(code for code in codes if category == "*" or code.split(".")[0] == category)
        for finding in document["violations"]:
            if finding["violation_id"] is None:
                uncoded.append({"document_id": name, **finding})
            elif finding["violation_id"] not in codes:
                out_of_scope.append({"document_id": name, **finding})
        active = {code for code in errors if code in codes}
        complexity = "valid" if not active else "single" if len(active) == 1 else "multiple"
        for code in codes:
            positive = code in errors
            prediction = "positive" if code in detected else "abstain" if code in abstained else "negative"
            if (name, code) in neutral_cases:
                neutral.append({"document_id": name, "code": code, "prediction": prediction,
                                "reason": neutral_cases[name, code]})
                continue
            outcome = ("TP" if positive else "FP") if prediction == "positive" else (
                ("AP" if positive else "AN") if prediction == "abstain" else ("FN" if positive else "TN"))
            rows.append({"document_id": name, "code": code, "category": code.split(".")[0],
                         "positive": positive, "prediction": prediction, "outcome": outcome,
                         "complexity": complexity})
    per_code = [{"code": code, "category": code.split(".")[0],
                 **scores([row for row in rows if row["code"] == code])} for code in codes]
    macro = {}
    for metric in ("precision", "recall", "f1", "coverage"):
        values = [row[metric] for row in per_code if row[metric] is not None]
        macro[metric] = statistics.mean(values) if values else None
        macro[metric + "_defined_codes"] = len(values)
    result = {"micro": scores(rows), "macro": macro, "units": rows, "by_code": per_code,
            "by_category": [{"category": category, **scores([row for row in rows if row["category"] == category])}
                            for category in sorted(categories)],
            "by_complexity": [{"complexity": kind, **scores([row for row in rows if row["complexity"] == kind])}
                              for kind in ("valid", "single", "multiple")],
            "localization": localization(expected, documents, codes),
            "uncertainties": uncertainties, "uncoded_violations": uncoded,
            "out_of_scope_violations": out_of_scope,
            "documents_with_uncertainties": sum(bool(document["uncertainties"]) for document in documents.values()),
            "exact_coded_documents": sum(any(row["document_id"] == name for row in rows)
                                         and all(row["outcome"] in {"TP", "TN"}
                                                 for row in rows if row["document_id"] == name)
                                         for name in expected)}
    if neutral_cases:
        result["neutral_cases"] = neutral
    return result


def evaluate(truth, reports, codes, catalog, uncertainty_categories=None, *, neutral_cases=None):
    """Compare the same explicit code universe and document inventory for every model."""
    if not codes or len(codes) != len(set(codes)) or any(code not in catalog for code in codes):
        raise ValueError("Evaluated codes must be nonempty, unique and present in the catalog")
    if not reports:
        raise ValueError("At least one report is required")
    if any(category not in {code.split('.')[0] for code in catalog} | {"*"}
           for category in (uncertainty_categories or {}).values()):
        raise ValueError("Uncertainty mappings must use catalog categories or '*'")
    expected = index_truth(truth)
    unknown = {code for errors in expected.values() for code in errors} - set(catalog)
    if unknown:
        raise ValueError(f"Unknown ground-truth codes: {sorted(unknown)}")
    neutral = {}
    if neutral_cases is not None and not isinstance(neutral_cases, list):
        raise ValueError("Neutral cases must be a list")
    for case in neutral_cases or []:
        if not isinstance(case, dict):
            raise ValueError("Each neutral case requires document_id, code and reason")
        name, code, reason = (case.get(key) for key in ("document_id", "code", "reason"))
        if (not isinstance(name, str) or name not in expected
                or not isinstance(code, str) or code not in codes):
            raise ValueError("Neutral cases must identify an evaluated document and code")
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Neutral cases require a reason")
        if (name, code) in neutral:
            raise ValueError("Duplicate neutral case")
        if code in expected[name]:
            raise ValueError("A recorded reference violation cannot be made neutral")
        neutral[name, code] = reason
    optional_page_findings = {
        (name, code) for name, errors in expected.items() for code, error in errors.items()
        if error["scope"] == "document" and code.split(".")[0] in {"margin", "page_size", "line_spacing"}
    }
    models = {}
    for name, report in reports.items():
        documents = index_report(report, catalog, optional_page_findings)
        if documents.keys() != expected.keys():
            raise ValueError(f"Document inventory differs for {name}; missing={sorted(expected.keys() - documents.keys())}, "
                             f"unexpected={sorted(documents.keys() - expected.keys())}")
        models[name] = evaluate_model(expected, documents, codes, uncertainty_categories or {}, neutral)
    paired = []
    for first, second in combinations(models, 2):
        for category in ["all", *sorted({code.split('.')[0] for code in codes})]:
            counts = Counter()
            for left, right in zip(models[first]["units"], models[second]["units"]):
                if category != "all" and left["category"] != category:
                    continue
                if "abstain" in (left["prediction"], right["prediction"]):
                    counts["with_abstention"] += 1
                else:
                    a, b = left["outcome"] in {"TP", "TN"}, right["outcome"] in {"TP", "TN"}
                    counts["both_correct" if a and b else "only_first" if a else "only_second" if b else "neither"] += 1
            paired.append({"first": first, "second": second, "category": category,
                           **{key: counts[key] for key in ("both_correct", "only_first", "only_second", "neither", "with_abstention")}})
    return {"documents": len(expected), "evaluated_codes": list(codes), "models": models, "paired": paired,
            "truth_out_of_scope": sorted({code for errors in expected.values() for code in errors} - set(codes))}
