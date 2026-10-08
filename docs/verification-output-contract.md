# Verifier Output Contract

## Scope and version

This contract defines the YAML output of the rule-based and
learning-based verifiers. The current version is `"1.1"` (a string).

The contract describes output data, not the detection method or a closed catalog
of rules or errors. Existing rule identifiers are preserved. Recognized
noncompliance codes and numeric IDs come from the root `errors.yaml` catalog.
Messages and descriptions must be written in English. Quoted source text and
required Spanish wording or patterns are preserved in their original language.

## Structure

```yaml
schema_version: "1.1"

summary:
  total: 3
  passed: 1
  failed: 1
  uncertain: 1

documents:
  - file: thesis_0001.pdf
    decision: PASS
    violations: []
    uncertainties: []

  - file: thesis_0002.pdf
    decision: FAIL
    violations:
      - rule: page_size
        violation_id: page_size.not_letter
        violation_numeric_id: 1
        message: Two pages have dimensions different from those required.
        evidence:
          - page: 1
            description: "Size: 21.00 × 29.70 cm; expected: 21.59 × 27.94 cm."
          - page: 2
            description: "Size: 21.00 × 29.70 cm; expected: 21.59 × 27.94 cm."
    uncertainties: []

  - file: thesis_0003.pdf
    decision: UNCERTAIN
    violations: []
    uncertainties:
      - rule: document_structure
        violation_id: null
        violation_numeric_id: null
        message: The start of the document body could not be confirmed.
        evidence:
          - page: null
            description: Bookmarks and page labels do not identify the start.
```

All fields shown in the example are required. Empty lists are written as `[]`;
they are neither omitted nor replaced with `null`. The previous format's `passed`
boolean is replaced with `decision` in each document.

### Summary

| Field | Type | Meaning |
| --- | --- | --- |
| `total` | Nonnegative integer | Number of reported documents. |
| `passed` | Nonnegative integer | Documents whose decision is `PASS`. |
| `failed` | Nonnegative integer | Documents whose decision is `FAIL`. |
| `uncertain` | Nonnegative integer | Documents whose decision is `UNCERTAIN`. |

The report must satisfy `total = passed + failed + uncertain = len(documents)`.
These counts refer to documents, not rules or evidence entries.

### Document

| Field | Type | Meaning |
| --- | --- | --- |
| `file` | String | PDF filename, without its path. |
| `decision` | String | `PASS`, `FAIL`, or `UNCERTAIN`. |
| `violations` | List of findings | Detected violations. |
| `uncertainties` | List of findings | Inconclusive checks. |

Decisions are determined in this order:

1. If at least one violation exists, the decision is `FAIL`, even if uncertainties also exist.
2. If no violations exist but at least one uncertainty exists, the decision is `UNCERTAIN`.
3. If both lists are empty, the decision is `PASS`.

`PASS` refers to enabled checks within the verifier's scope; it does not certify
requirements the verifier does not evaluate. An enabled check that cannot be
completed because of insufficient evidence must report an uncertainty. A rule
that is not enabled does not, by itself, generate an uncertainty.

### Finding and evidence

Entries in both lists have the same structure:

| Field | Type | Meaning |
| --- | --- | --- |
| `rule` | Nonempty string | Identifier of the rule being evaluated. |
| `violation_id` | Nonempty string or `null` | Textual noncompliance code; `null` when no specific code is assigned. |
| `violation_numeric_id` | Positive integer or `null` | Numeric ID resolved from `errors.yaml`; `null` when the textual code is absent or not cataloged. |
| `message` | Nonempty string | Human-readable summary of the finding. |
| `evidence` | Nonempty list | Observations supporting the finding or explaining the uncertainty. |

Each evidence entry contains:

| Field | Type | Meaning |
| --- | --- | --- |
| `page` | Positive integer or `null` | Physical PDF page number, starting at 1; `null` for document-level evidence. |
| `description` | Nonempty string | Description of the observation, measurement, or limitation. |

`rule` does not identify an error type or require membership in a catalog.
A finding is not rejected because its identifier is absent from `errors.yaml`.
The rule-based verifier preserves `page_size`, `margin`, `line_spacing`,
`document_structure`, and `page_numbering`. It uses `pdf_processing` for processing
uncertainties.

Within each list, the rule-based verifier groups findings by the pair
(`rule`, `violation_id`) and preserves
all observations as evidence entries in detection order. For a single observation,
the summary matches its description; for multiple observations, the summary states
the number of findings for that rule. The contract allows multiple findings for
the same rule if another verifier needs to distinguish them. Messages are not
stable identifiers and must not be used as keys for comparing results.

The textual ID matches the corpus CSV's `violation_ids` values, and the numeric
ID matches `violation_numeric_ids`. For example, `margin.inner.too_small` has
numeric ID `2`. Numeric IDs are read from the catalog, not hardcoded in the
verifier. Different noncompliance codes for the same rule are separate findings.

If a finding has no specific code, both ID fields are `null`; it remains in the
report with its message and evidence. If a tool supplies an uncataloged textual
code, that code is preserved and its numeric ID is `null`. No ID is invented or
inferred from message wording. These fields do not determine the decision:
an uncataloged violation can still produce `FAIL`. General uncertainties use
null IDs; a future verifier may associate an uncertainty with a specific code
without claiming that the violation was confirmed.

The rule-based verifier assigns codes to matching page-size, margin, numbering,
and structure checks. Missing required text is not labeled as a missing section.
Mixed or intermediate line-spacing failures without a matching catalog category
keep null IDs. This change does not add detection logic for catalog categories
that the verifier does not already check.

## Rule-based uncertainties

This version reports the following cases as uncertainties:

- The start of the body cannot be determined from bookmarks and page labels.
- Page numbering cannot be checked because the body start, a valid title page, or the necessary structure configuration is unavailable.
- Line spacing cannot be measured because sufficient text, the body start, or the necessary structure configuration is unavailable.
- The horizontal margin layout cannot be determined, or vertical maximum margins cannot be checked, because structure or sufficient text is unavailable.
- An exception occurs during PDF extraction or verification. The finding uses `pdf_processing` and `page: null`.

Failure to complete a check does not establish a formatting violation.
Existing measurements, patterns, and detection thresholds are preserved.
Other checks retain their current criteria; this change does not redesign
heuristics or introduce OCR or confidence probabilities.

## Usage and compatibility

The rule-based verifier preserves its command-line interface. From its directory:

```sh
python main.py ../rules.yaml thesis.pdf report.out.yaml
python main.py ../rules.yaml path/to/theses report.out.yaml
```

Without an output path, a single PDF prints a human-readable console summary.
A folder generates `verification-results.out.yaml` by default and processes its PDFs
in alphabetical order. Console output is not the contract's YAML representation.

All generated YAML reports use the `.out.yaml` suffix and are ignored by Git.
An explicit output path ending in `.yaml` or `.yml` is changed to `.out.yaml`
(e.g. `report.yaml` becomes `report.out.yaml`). Other filenames receive the
`.out.yaml` suffix; names already ending in `.out.yaml` are preserved.
The console displays the actual report path.

Consumers of the previous format must read `decision` instead of `passed` and
obtain page numbers from `evidence` instead of a finding-level `page` field.
The future learning-based verifier must emit these same fields and follow the
same decision and counting rules.

Version 1.1 adds the required `violation_id` and `violation_numeric_id` fields to
every finding, including uncertainties, and separates grouping by noncompliance
code. Consumers of version 1.0 must accept the new fields and must not assume
that all findings for one rule are combined into a single entry.
