"""Business checks for matching documents, error IDs, decisions and physical pages."""

from copy import deepcopy
import unittest

from main import compare_records
from fixtures import document, expected_error, finding, report, truth

INNER = "margin.inner.too_small"
OUTER = "margin.outer.too_large"


class ComparisonTests(unittest.TestCase):
    """Compare independently specified expectations, not verifier-generated truth."""

    def test_empty_inputs_have_zero_counts(self) -> None:
        """An empty comparison has no mismatches or fabricated findings."""

        self.assertEqual(compare_records([], report()), {
            "summary": {"documents": 0, "matched_errors": 0, "compared_page_errors": 0,
                        "differences": 0, "documents_with_uncertainties": 0},
            "differences": [], "uncertainties": [],
        })

    def test_valid_document_matches_pass(self) -> None:
        """A valid thesis needs PASS and no confirmed violations."""

        result = compare_records(truth(), report(document()))
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["summary"]["documents"], 1)
        self.assertEqual(result["summary"]["matched_errors"], 0)

    def test_document_scope_matches_id_without_requiring_pages(self) -> None:
        """Global errors may have either global or page-local evidence."""

        for pages in ((None,), (1, 2, 3), (None, 3)):
            with self.subTest(pages=pages):
                result = compare_records(truth(expected_error(INNER)),
                                         report(document(violations=[finding(INNER, pages)])))
                self.assertEqual(result["differences"], [])
                self.assertEqual(result["summary"]["matched_errors"], 1)
                self.assertEqual(result["summary"]["compared_page_errors"], 0)

    def test_page_scope_requires_exact_physical_page_set(self) -> None:
        """Order does not matter, but every expected physical page must match."""

        result = compare_records(truth(expected_error(INNER, (1, 2, 10))),
                                 report(document(violations=[finding(INNER, (10, 1, 2))])))
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["summary"]["matched_errors"], 1)
        self.assertEqual(result["summary"]["compared_page_errors"], 1)

    def test_global_layout_errors_accept_any_or_no_pages(self) -> None:
        """A global margin, size or spacing error only requires the matching code."""
        for code in (INNER, "page_size.not_letter", "line_spacing.too_small"):
            for pages in ((), (None,), (1,), (1, 3), (None, 2)):
                with self.subTest(code=code, pages=pages):
                    result = compare_records(truth(expected_error(code)),
                                             report(document(violations=[finding(code, pages)])))
                    self.assertEqual(result["differences"], [])
                    self.assertEqual(result["summary"]["matched_errors"], 1)
                    self.assertEqual(result["summary"]["compared_page_errors"], 0)

    def test_page_scoped_layout_errors_still_require_pages(self) -> None:
        """Empty localization cannot satisfy ground truth listing affected pages."""
        for code in (INNER, "page_size.not_letter", "line_spacing.too_small"):
            with self.subTest(code=code):
                result = compare_records(truth(expected_error(code, (1, 2))),
                                         report(document(violations=[finding(code, ())])))
                self.assertEqual(result["summary"]["matched_errors"], 0)
                self.assertEqual(result["differences"][0]["problem"], "page_mismatch")
                self.assertEqual(result["differences"][0]["missing_pages"], [1, 2])

    def test_page_mismatches_identify_missing_and_extra_pages(self) -> None:
        """Subsets, supersets and disjoint page sets must not count as matches."""

        cases = [((2,), [3], []), ((2, 3, 4), [], [4]), ((4, 5), [2, 3], [4, 5])]
        for pages, missing, extra in cases:
            with self.subTest(pages=pages):
                result = compare_records(truth(expected_error(INNER, (2, 3))),
                                         report(document(violations=[finding(INNER, pages)])))
                self.assertEqual(result["differences"], [{
                    "document_id": "thesis_0001", "id": INNER, "problem": "page_mismatch",
                    "expected_pages": [2, 3], "reported_pages": sorted(pages),
                    "missing_pages": missing, "extra_pages": extra, "unlocated_evidence": False,
                }])
                self.assertEqual(result["summary"]["matched_errors"], 0)
                self.assertEqual(result["summary"]["compared_page_errors"], 1)

    def test_null_page_is_not_a_localized_match(self) -> None:
        """Global evidence cannot replace required physical-page localization."""

        result = compare_records(truth(expected_error(INNER, (2, 3))),
                                 report(document(violations=[finding(INNER)])))
        difference = result["differences"][0]
        self.assertEqual(difference["reported_pages"], [])
        self.assertEqual(difference["missing_pages"], [2, 3])
        self.assertTrue(difference["unlocated_evidence"])
        self.assertEqual(result["summary"]["matched_errors"], 0)

    def test_extra_unlocated_evidence_still_marks_page_mismatch(self) -> None:
        """Matching numeric pages must not hide additional unlocated evidence."""

        result = compare_records(truth(expected_error(INNER, (2, 3))),
                                 report(document(violations=[finding(INNER, (2, 3, None))])))
        difference = result["differences"][0]
        self.assertEqual(difference["missing_pages"], [])
        self.assertEqual(difference["extra_pages"], [])
        self.assertTrue(difference["unlocated_evidence"])

    def test_repeated_evidence_does_not_duplicate_errors(self) -> None:
        """Multiple measurements on the same page still identify one error-page pair."""

        result = compare_records(truth(expected_error(INNER, (2, 3))),
                                 report(document(violations=[finding(INNER, (3, 2, 2, 3))])))
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["summary"]["matched_errors"], 1)

    def test_split_findings_are_aggregated_by_error_id(self) -> None:
        """Separate groups of evidence for one error are combined before comparison."""

        result = compare_records(truth(expected_error(INNER, (2, 3))), report(document(
            violations=[finding(INNER, (2,)), finding(INNER, (3,))])))
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["summary"]["matched_errors"], 1)

    def test_different_error_ids_remain_separate(self) -> None:
        """Errors in the same rule and page do not collapse into one match."""

        result = compare_records(truth(expected_error(INNER, (2,)), expected_error(OUTER, (2,))),
                                 report(document(violations=[finding(INNER, (2,)), finding(OUTER, (2,))])))
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["summary"]["matched_errors"], 2)
        self.assertEqual(result["summary"]["compared_page_errors"], 2)

    def test_missing_error_is_reported_even_when_other_errors_match(self) -> None:
        """A failing document alone is not proof that all its expected errors were found."""

        result = compare_records(truth(expected_error(INNER), expected_error(OUTER)),
                                 report(document(violations=[finding(INNER)])))
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "id": OUTER, "problem": "missing_error"}])
        self.assertEqual(result["summary"]["matched_errors"], 1)

    def test_unexpected_error_is_reported_even_when_decision_matches(self) -> None:
        """Additional confirmed errors cannot be hidden by an overall FAIL decision."""

        result = compare_records(truth(expected_error(INNER)),
                                 report(document(violations=[finding(INNER), finding(OUTER)])))
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "id": OUTER, "problem": "unexpected_error"}])

    def test_unknown_error_ids_are_compared_without_loading_catalog(self) -> None:
        """The comparator treats textual IDs as opaque and needs no external catalog."""

        identifier = "future_requirement.example"
        result = compare_records(truth(expected_error(identifier)),
                                 report(document(violations=[finding(identifier, rule="future_requirement")])))
        self.assertEqual(result["differences"], [])

    def test_uncoded_confirmed_violation_is_not_discarded(self) -> None:
        """A null error ID still represents an unexpected confirmed finding."""

        result = compare_records(truth(expected_error(INNER)),
                                 report(document(violations=[finding(INNER), finding(None)])))
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "id": None, "problem": "unexpected_error"}])

    def test_uncertainty_with_expected_id_is_not_a_confirmed_error(self) -> None:
        """An uncertain result cannot satisfy an expected infringement."""

        uncertainty = finding(INNER)
        result = compare_records(truth(expected_error(INNER)),
                                 report(document(uncertainties=[uncertainty])))
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "id": INNER, "problem": "missing_error"},
            {"document_id": "thesis_0001", "problem": "decision_mismatch",
             "expected": "FAIL", "reported": "UNCERTAIN"},
        ])
        self.assertEqual(result["uncertainties"], [
            {"document_id": "thesis_0001", "findings": [uncertainty]}])

    def test_matching_fail_preserves_uncertainties_separately(self) -> None:
        """Known limitations are retained without being counted as extra violations."""

        uncertainty = finding(None, rule="page_numbering")
        result = compare_records(truth(expected_error(INNER)),
                                 report(document(violations=[finding(INNER)], uncertainties=[uncertainty])))
        self.assertEqual(result["differences"], [])
        self.assertEqual(result["summary"]["matched_errors"], 1)
        self.assertEqual(result["summary"]["documents_with_uncertainties"], 1)
        self.assertEqual(result["uncertainties"][0]["findings"], [uncertainty])

    def test_uncertain_valid_document_is_not_a_pass(self) -> None:
        """A valid thesis evaluated inconclusively is a decision mismatch, not a match."""

        result = compare_records(truth(), report(document(uncertainties=[finding(None)])))
        self.assertEqual(result["differences"], [{"document_id": "thesis_0001",
            "problem": "decision_mismatch", "expected": "PASS", "reported": "UNCERTAIN"}])

    def test_pass_cannot_replace_expected_fail(self) -> None:
        """Missing detection and wrong decision are both visible in the comparison."""

        result = compare_records(truth(expected_error(INNER)), report(document()))
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "id": INNER, "problem": "missing_error"},
            {"document_id": "thesis_0001", "problem": "decision_mismatch",
             "expected": "FAIL", "reported": "PASS"},
        ])

    def test_fail_cannot_replace_expected_pass(self) -> None:
        """A false positive changes both the error set and the overall decision."""

        result = compare_records(truth(), report(document(violations=[finding(INNER)])))
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "id": INNER, "problem": "unexpected_error"},
            {"document_id": "thesis_0001", "problem": "decision_mismatch",
             "expected": "PASS", "reported": "FAIL"},
        ])

    def test_documents_are_matched_by_filename_stem(self) -> None:
        """Spaces and internal dots in a document ID are preserved."""

        name = "tesis revisión.final 01"
        result = compare_records(truth(name=name), report(document(name=name)))
        self.assertEqual(result["differences"], [])

    def test_missing_document_is_not_silently_skipped(self) -> None:
        """Every expected document must be present in the verifier report."""

        result = compare_records(truth(), report())
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "problem": "missing_document"}])
        self.assertEqual(result["summary"]["documents"], 1)

    def test_unexpected_document_is_reported(self) -> None:
        """Documents outside the ground truth are not counted as valid matches."""

        result = compare_records([], report(document()))
        self.assertEqual(result["differences"], [
            {"document_id": "thesis_0001", "problem": "unexpected_document"}])
        self.assertEqual(result["summary"]["documents"], 0)

    def test_document_and_error_order_do_not_change_results(self) -> None:
        """Differences are ordered deterministically rather than by input order."""

        expected = truth(expected_error(OUTER), expected_error(INNER), name="thesis_0002") + truth()
        actual = report(document(name="thesis_0003"), document(name="thesis_0002"))
        result = compare_records(expected, actual)
        reversed_expected = deepcopy(expected[::-1])
        reversed_expected[1]["errors"].reverse()
        self.assertEqual(result, compare_records(reversed_expected, report(*actual["documents"][::-1])))
        self.assertEqual(result["summary"]["differences"], len(result["differences"]))

    def test_physical_pages_not_logical_labels_drive_comparison(self) -> None:
        """A logical label equal to the expected physical page cannot hide a mismatch."""

        violation = finding(INNER, (9,))
        violation["evidence"][0]["logical_page"] = "2"
        result = compare_records(truth(expected_error(INNER, (2,))),
                                 report(document(violations=[violation])))
        self.assertEqual(result["differences"][0]["missing_pages"], [2])
        self.assertEqual(result["differences"][0]["extra_pages"], [9])

    def test_descriptions_numeric_ids_and_logical_labels_are_not_comparison_keys(self) -> None:
        """Presentation changes must not affect matching IDs and physical pages."""

        violation = finding(INNER, (9,))
        violation.update(message="Descripción modificada.", violation_numeric_id=99, rule="otra_categoria")
        violation["evidence"][0].update(description="Otra explicación.", logical_page="iii")
        result = compare_records(truth(expected_error(INNER, (9,))),
                                 report(document(violations=[violation])))
        self.assertEqual(result["differences"], [])

    def test_comparison_does_not_mutate_inputs(self) -> None:
        """Aggregation and sorting leave callers' dictionaries and lists intact."""

        expected = truth(expected_error(INNER, (2, 3)))
        actual = report(document(violations=[finding(INNER, (3, 2, 2))], uncertainties=[finding(None)]))
        before = deepcopy((expected, actual))
        compare_records(expected, actual)
        self.assertEqual((expected, actual), before)


if __name__ == "__main__":
    unittest.main()
