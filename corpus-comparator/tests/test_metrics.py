"""Independent examples for detection, abstention and physical-page metrics."""

from copy import deepcopy
import unittest

from fixtures import document, expected_error, finding, report, truth
from metrics import evaluate, scores

A = "margin.inner.too_small"
B = "numbering.main.wrong_position"
CATALOG = {A: 1, B: 2}


class NeutralCaseTests(unittest.TestCase):
    """Accept either prediction on explicitly neutral document/code cases."""

    def test_neutral_detection_and_absence_are_neither_right_nor_wrong(self):
        """Exclude the same units for every model while retaining genuine misses."""
        neutral = [{"document_id": "thesis_0001", "code": A, "reason": "Ambiguous applicability"}]
        result = evaluate(truth(expected_error(B)), {
            "reported": report(document(violations=[finding(A), finding(B)])),
            "not_reported": report(document()),
        }, [A, B], CATALOG, neutral_cases=neutral)
        first, second = result["models"].values()
        self.assertEqual(first["micro"]["tp"], 1)
        self.assertEqual(first["micro"]["fp"], 0)
        self.assertEqual(second["micro"]["fn"], 1)
        for model in (first, second):
            self.assertEqual(model["micro"]["units"], 1)
            self.assertEqual(model["micro"]["tn"], 0)
            self.assertEqual(model["by_code"][0]["units"], 0)
            self.assertIsNone(model["by_code"][0]["f1"])
            self.assertEqual(len(model["neutral_cases"]), 1)
        self.assertEqual(first["neutral_cases"][0]["prediction"], "positive")
        self.assertEqual(second["neutral_cases"][0]["prediction"], "negative")
        self.assertEqual(result["paired"][0]["only_first"], 1)
        self.assertEqual(result["paired"][0]["both_correct"], 0)

    def test_neutral_abstention_is_not_counted_as_coverage_or_success(self):
        """A document with no scored units is not classified as perfectly checked."""
        result = evaluate(truth(), {"test": report(document(uncertainties=[finding(A)]))},
                          [A], CATALOG, neutral_cases=[{
                              "document_id": "thesis_0001", "code": A, "reason": "Ambiguous"}])
        model = result["models"]["test"]
        self.assertEqual(model["micro"]["units"], 0)
        self.assertIsNone(model["micro"]["coverage"])
        self.assertEqual(model["exact_coded_documents"], 0)
        self.assertEqual(model["neutral_cases"][0]["prediction"], "abstain")

    def test_reference_violations_cannot_be_silently_ignored(self):
        """Keep required-list omissions evaluable when the reference records them."""
        with self.assertRaisesRegex(ValueError, "reference violation"):
            evaluate(truth(expected_error(A)), {"test": report(document())}, [A], CATALOG,
                     neutral_cases=[{"document_id": "thesis_0001", "code": A, "reason": "Ambiguous"}])

    def test_neutral_cases_reject_unknown_duplicate_or_unexplained_units(self):
        """Require explicit, unique and auditable case identities."""
        good = {"document_id": "thesis_0001", "code": A, "reason": "Ambiguous"}
        for bad in ({}, [None], [{**good, "document_id": "unknown"}],
                    [{**good, "code": "unknown"}], [{**good, "reason": ""}], [good, good]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                evaluate(truth(), {"test": report(document())}, [A], CATALOG, neutral_cases=bad)


def evaluation(errors=(), violations=(), uncertainties=(), codes=(A, B), mappings=None):
    """Build one tiny experiment without either verifier or the corpus generator."""
    return evaluate(truth(*errors), {"test": report(document(violations=list(violations),
                    uncertainties=list(uncertainties)))}, codes, CATALOG, mappings)["models"]["test"]


class MetricTests(unittest.TestCase):
    """Protect denominators, true negatives and null metrics."""

    def test_current_and_legacy_schema_versions_are_readable(self):
        """Keep historical reports usable without rewriting their version."""
        for version in ("1.0", "1.2"):
            data = report(document())
            data["schema_version"] = version
            result = evaluate(truth(), {"test": data}, [A], CATALOG)
            self.assertEqual(result["models"]["test"]["micro"]["tn"], 1)

    def test_unknown_schema_versions_are_rejected(self):
        """Do not silently interpret unsupported output formats."""
        for version in (None, "1.1", "2.0"):
            data = report(document())
            data["schema_version"] = version
            with self.assertRaisesRegex(ValueError, "verification report"):
                evaluate(truth(), {"test": data}, [A], CATALOG)

    def test_all_four_confusion_states(self):
        cases = [((expected_error(A),), (finding(A),), "tp"),
                 ((), (finding(A),), "fp"), ((expected_error(A),), (), "fn"), ((), (), "tn")]
        for errors, violations, key in cases:
            with self.subTest(key=key):
                result = evaluation(errors, violations, codes=(A,))["micro"]
                self.assertEqual(result[key], 1)
                self.assertEqual(result["units"], 1)

    def test_empty_denominators_are_null(self):
        result = scores([])
        for key in ("coverage", "precision", "recall", "f1", "decided_f1"):
            self.assertIsNone(result[key])

    def test_absent_code_units_are_true_negatives(self):
        result = evaluation()["micro"]
        self.assertEqual(result["tn"], 2)
        self.assertIsNone(result["f1"])
        self.assertEqual(result["coverage"], 1)

    def test_duplicate_findings_and_evidence_do_not_multiply_tp(self):
        result = evaluation((expected_error(A),), (finding(A, (1, 1)), finding(A, (2,))))
        self.assertEqual(result["micro"]["tp"], 1)

    def test_coded_abstention_on_positive_is_not_a_decided_false_negative(self):
        result = evaluation((expected_error(A),), uncertainties=(finding(A),))["micro"]
        self.assertEqual((result["abstained_positive"], result["fn"], result["tn"]), (1, 0, 1))
        self.assertEqual(result["recall"], 0)
        self.assertEqual(result["f1"], 0)
        self.assertIsNone(result["decided_recall"])
        self.assertEqual(result["coverage"], .5)

    def test_general_uncertainty_abstains_over_category_not_other_codes(self):
        result = evaluation(uncertainties=(finding(None),), mappings={"margin": "margin"})["micro"]
        self.assertEqual((result["abstained_negative"], result["tn"]), (1, 1))

    def test_processing_uncertainty_abstains_over_all_codes(self):
        result = evaluation(uncertainties=(finding(None, rule="pdf_processing"),),
                            mappings={"pdf_processing": "*"})["micro"]
        self.assertEqual(result["abstained_negative"], 2)
        self.assertEqual(result["tn"], 0)

    def test_confirmed_detection_takes_priority_over_uncertainty(self):
        result = evaluation((expected_error(A),), (finding(A),), (finding(None),),
                            mappings={"margin": "margin"})["micro"]
        self.assertEqual(result["tp"], 1)
        self.assertEqual(result["abstained_positive"], 0)

    def test_unmapped_general_uncertainty_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Configure uncertainty"):
            evaluation(uncertainties=(finding(None, rule="SEP-unknown"),))

    def test_out_of_scope_uncertainty_does_not_abstain_selected_category(self):
        result = evaluation(codes=(A,), uncertainties=(finding(None, rule="numbers"),),
                            mappings={"numbers": "numbering"})["micro"]
        self.assertEqual(result["tn"], 1)
        self.assertEqual(result["coverage"], 1)

    def test_uncoded_violation_is_preserved_without_inventing_a_code(self):
        result = evaluation((expected_error(A),), (finding(None),))
        self.assertEqual(len(result["uncoded_violations"]), 1)
        self.assertEqual(result["micro"]["fp"], 0)
        self.assertEqual(result["micro"]["fn"], 1)

    def test_out_of_scope_findings_are_exposed_not_scored(self):
        result = evaluation((expected_error(A),), (finding(B),), codes=(A,))
        self.assertEqual(len(result["out_of_scope_violations"]), 1)
        self.assertEqual(result["micro"]["fp"], 0)

    def test_macro_differs_from_micro_and_counts_defined_codes(self):
        gold = [*truth(expected_error(A), name="first"), *truth(expected_error(A), name="second"),
                *truth(expected_error(B), name="third")]
        prediction = report(document("first", [finding(A)]), document("second", [finding(A)]), document("third"))
        result = evaluate(gold, {"model": prediction}, [A, B], CATALOG)["models"]["model"]
        self.assertAlmostEqual(result["micro"]["f1"], .8)
        self.assertAlmostEqual(result["macro"]["f1"], .5)
        self.assertEqual(result["macro"]["precision_defined_codes"], 1)

    def test_complexity_depends_on_ground_truth_not_predictions(self):
        result = evaluation((expected_error(A), expected_error(B)), ())
        self.assertEqual(result["by_complexity"][2]["fn"], 2)
        self.assertEqual(result["by_complexity"][1]["units"], 0)

    def test_pairing_uses_identical_units_and_separates_abstentions(self):
        result = evaluate(truth(expected_error(A)), {
            "first": report(document(violations=[finding(A)])),
            "second": report(document(uncertainties=[finding(A)])),
        }, [A, B], CATALOG)
        total = result["paired"][0]
        self.assertEqual(total["both_correct"], 1)
        self.assertEqual(total["with_abstention"], 1)
        self.assertEqual(total["neither"], 0)

    def test_inputs_are_not_mutated(self):
        gold, prediction = truth(expected_error(A, (1, 2))), report(document(violations=[finding(A, (2,))]))
        original = deepcopy((gold, prediction))
        evaluate(gold, {"test": prediction}, [A, B], CATALOG)
        self.assertEqual((gold, prediction), original)


class LocalizationTests(unittest.TestCase):
    """Distinguish detecting an error from locating all its physical pages."""

    def test_wrong_pages_have_missing_and_extra_page_counts(self):
        result = evaluation((expected_error(A, (1, 2)),), (finding(A, (2, 3)),))["localization"]
        self.assertEqual((result["tp"], result["fp"], result["fn"]), (1, 1, 1))
        self.assertEqual(result["f1"], .5)
        self.assertEqual(result["exact_cases"], 0)

    def test_missing_code_lowers_all_case_exactness(self):
        result = evaluation((expected_error(A, (1, 2)),))["localization"]
        self.assertEqual((result["expected_cases"], result["detected_cases"], result["fn"]), (1, 0, 2))
        self.assertEqual(result["exact_all"], 0)
        self.assertIsNone(result["exact_detected"])

    def test_unlocated_evidence_prevents_exact_match(self):
        result = evaluation((expected_error(A, (1,)),), (finding(A, (1, None)),))["localization"]
        self.assertEqual(result["exact_cases"], 0)
        self.assertEqual(result["unlocated_cases"], 1)

    def test_document_scope_is_not_given_invented_pages(self):
        result = evaluation((expected_error(A),), (finding(A, (1,)),))["localization"]
        self.assertEqual(result["expected_cases"], 0)
        self.assertIsNone(result["exact_all"])


class ValidationTests(unittest.TestCase):
    """Reject incompatible inventories and malformed annotations before scoring."""

    def test_document_layout_errors_accept_partial_or_empty_page_lists(self):
        """Scope comes from ground truth, not the number of reported pages."""
        for code in (A, "page_size.not_letter", "line_spacing.too_large"):
            for pages in ((), (None,), (1,), (1, 4)):
                with self.subTest(code=code, pages=pages):
                    data = report(document(violations=[finding(code, pages, rule=code.split('.')[0])]))
                    result = evaluate(truth(expected_error(code)), {"test": data}, [code], {code: 1})
                    model = result["models"]["test"]
                    self.assertEqual(model["micro"]["tp"], 1)
                    self.assertEqual(model["micro"]["f1"], 1)
                    self.assertEqual(model["localization"]["expected_cases"], 0)

    def test_empty_page_exception_is_limited_to_expected_global_layout_errors(self):
        """Other categories, page scope and unexpected codes retain evidence validation."""
        for code, expected in ((A, truth(expected_error(A, (1,)))),
                               (A, truth()), (B, truth(expected_error(B)))):
            data = report(document(violations=[finding(code, ())]))
            with self.subTest(code=code, expected=expected), self.assertRaisesRegex(ValueError, "nonempty evidence"):
                evaluate(expected, {"test": data}, [code], CATALOG)

    def test_document_exception_does_not_turn_an_abstention_into_detection(self):
        """Only confirmed violations may use empty document-level evidence."""
        data = report(document(uncertainties=[finding(A, ())]))
        with self.assertRaisesRegex(ValueError, "nonempty evidence"):
            evaluate(truth(expected_error(A)), {"test": data}, [A], CATALOG)

    def test_document_exception_still_requires_an_evidence_list(self):
        """Missing or malformed evidence is not an empty page list."""
        for evidence in (None, {}, ""):
            violation = finding(A)
            violation["evidence"] = evidence
            with self.subTest(evidence=evidence), self.assertRaisesRegex(ValueError, "nonempty evidence"):
                evaluate(truth(expected_error(A)), {"test": report(document(violations=[violation]))}, [A], CATALOG)

    def test_missing_and_extra_documents_are_rejected(self):
        for prediction in (report(), report(document("other"))):
            with self.assertRaisesRegex(ValueError, "inventory"):
                evaluate(truth(), {"test": prediction}, [A], CATALOG)

    def test_duplicate_document_names_are_rejected(self):
        with self.assertRaises(ValueError):
            evaluate(truth(), {"test": report(document(), document())}, [A], CATALOG)

    def test_duplicate_expected_codes_are_rejected(self):
        with self.assertRaises(ValueError):
            evaluation((expected_error(A), expected_error(A)))

    def test_boolean_and_nonpositive_pages_are_rejected(self):
        for page in (True, 0, -1, "ii"):
            with self.subTest(page=page), self.assertRaises(ValueError):
                evaluation((expected_error(A, (page,)),))

    def test_summary_and_decision_inconsistency_are_rejected(self):
        for field in ("summary", "decision"):
            prediction = report(document())
            if field == "summary":
                prediction["summary"]["total"] = 2
            else:
                prediction["documents"][0]["decision"] = "FAIL"
            with self.assertRaises(ValueError):
                evaluate(truth(), {"test": prediction}, [A], CATALOG)

    def test_boolean_summary_counts_are_not_accepted_as_integers(self):
        prediction = report(document())
        prediction["summary"]["total"] = True
        with self.assertRaises(ValueError):
            evaluate(truth(), {"test": prediction}, [A], CATALOG)

    def test_scope_must_be_explicit_and_valid(self):
        for codes in ([], [A, A], ["unknown"]):
            with self.assertRaises(ValueError):
                evaluation(codes=codes)

    def test_numeric_id_disagreement_is_rejected(self):
        violation = finding(A)
        violation["violation_numeric_id"] = 999
        with self.assertRaises(ValueError):
            evaluation(violations=(violation,))

    def test_missing_legacy_logical_page_is_accepted(self):
        violation = finding(A)
        del violation["evidence"][0]["logical_page"]
        self.assertEqual(evaluation((expected_error(A),), (violation,))["micro"]["tp"], 1)
