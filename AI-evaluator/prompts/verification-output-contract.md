# Verifier Output Contract

## Structure

```yaml
schema_version: "1.2"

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
        message: Dos páginas tienen dimensiones diferentes de las requeridas.
        evidence:
          - page: 1
            logical_page: i
            description: "Tamaño: 21.00 × 29.70 cm; se esperaba: 21.59 × 27.94 cm."
          - page: 2
            logical_page: ii
            description: "Tamaño: 21.00 × 29.70 cm; se esperaba: 21.59 × 27.94 cm."
    uncertainties: []

  - file: thesis_0003.pdf
    decision: UNCERTAIN
    violations: []
    uncertainties:
      - rule: document_structure
        violation_id: null
        violation_numeric_id: null
        message: No se pudo confirmar el inicio del cuerpo del documento.
        evidence:
          - page: null
            logical_page: null
            description: La evidencia disponible no permite identificar el inicio del cuerpo.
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
| `rule` | String enum | Required category: one of the five values listed below. |
| `violation_id` | Nonempty string or `null` | Textual noncompliance code; `null` when no specific code is assigned. |
| `violation_numeric_id` | Positive integer or `null` | Numeric ID resolved from `errors.yaml`; `null` when the textual code is absent or not cataloged. |
| `message` | Nonempty string | Human-readable summary of the finding. |
| `evidence` | Nonempty list | Observations supporting the finding or explaining the uncertainty. |

#### Rule categories

For both `violations` and `uncertainties`, `rule` must be exactly one of:

| `rule` | Category | Catalog code prefix |
| --- | --- | --- |
| `page_size` | Page size | `page_size` |
| `margin` | Margins | `margin` |
| `line_spacing` | Line spacing | `line_spacing` |
| `page_numbering` | Page numbering | `numbering` |
| `document_structure` | Document structure | `structure` |

The field cannot be omitted, empty or `null`. Other values, including internal
check names and regulation article identifiers, are not valid categories.
When `violation_id` belongs to the catalog, its prefix must match the category
using the mapping above. A specific code is optional; the category is not.

A reader validating this contract must flag an unknown or missing category
instead of silently excluding the finding from evaluation. Categories must not
be inferred from message wording. An unclassifiable processing failure does not
justify inventing an additional `rule` value.

#### Evidence

Each evidence entry contains:

| Field | Type | Meaning |
| --- | --- | --- |
| `page` | Positive integer or `null` | Physical PDF page number, starting at 1; `null` for document-level evidence. |
| `logical_page` | Nonempty string or `null` | PDF page label, or an unambiguous visible page number when no label exists; `null` when unavailable or the evidence is document-level. |
| `description` | Nonempty string | Description of the observation, measurement, or limitation. |

Messages and descriptions are written in Spanish. Logical labels describe the
document's numbering, not the number prescribed by a rule; Roman numerals and
prefixes are preserved. Reports produced before `logical_page` was added may omit
that field; readers should treat an absent value as `null`.

`rule` identifies a category, not a specific error type. Its allowed values are
fixed above; `errors.yaml` defines the separate, more specific noncompliance codes.
A finding is not rejected solely because its code is absent from `errors.yaml`,
provided it has a valid category.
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
