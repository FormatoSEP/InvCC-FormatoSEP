# Verifier Output Contract

## Scope and version

This contract defines YAML verification reports. The current version is
`"1.1"` (a string).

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
            description: Available evidence is insufficient to identify the body start.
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
Findings may be grouped by (`rule`, `violation_id`), retaining every observation
as an evidence entry. Different noncompliance codes must remain separate.
Multiple findings for the same rule and code are allowed. Messages are not stable
identifiers and must not be used as keys for comparing results.

## Noncompliance IDs

The available textual codes and their numeric IDs are defined in
[errors.yaml](../errors.yaml) at the repository root. A textual code is the dotted
path to a leaf; the leaf value is its numeric ID. For example:

```yaml
margin:
  inner:
    too_small: 2
```

This defines `violation_id: margin.inner.too_small` and
`violation_numeric_id: 2`. Resolve numeric IDs from the catalog rather than
maintaining a separate mapping. Catalog availability does not imply that every
report producer evaluates every category.

If a finding has no specific code, both ID fields are `null`; it remains in the
report with its message and evidence. If a tool supplies an uncataloged textual
code, that code is preserved and its numeric ID is `null`. No ID is invented or
inferred from message wording. These fields do not determine the decision:
an uncataloged violation can still produce `FAIL`. General uncertainties use
null IDs; an uncertainty may be associated with a specific code
without claiming that the violation was confirmed.

## Report files

Generated YAML reports use the `.out.yaml` suffix and are ignored by Git.
Command-line interfaces, default filenames, detection methods, and processing
behavior are outside the scope of this contract.

## Compatibility

Consumers of the previous format must read `decision` instead of `passed` and
obtain page numbers from `evidence` instead of a finding-level `page` field.

Version 1.1 adds the required `violation_id` and `violation_numeric_id` fields to
every finding, including uncertainties, and separates grouping by noncompliance
code. Consumers of version 1.0 must accept the new fields and must not assume
that all findings for one rule are combined into a single entry.
