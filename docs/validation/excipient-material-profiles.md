# Excipient material-profile validation

Date: 2026-12-11. Scope: the material-profile extension to the deployed excipient
review feature. This record is separate from the earlier textbook-summary
validation in `excipient-review.md`.

The subsequent [catalogue expansion](excipient-catalogue-expansion.md) has a
separate report. The counts and test results below describe the original
15-material profile extension.

## Content and provenance checks

- All 15 catalogue IDs have a matching material profile; no extra IDs exist.
- The profiles contain 80 physicochemical property rows, 26 reference forms or
  grades, and 90 environmental-factor entries. There are 61 unique source URLs.
- Every material covers moisture, heat, light, oxidation, pH and processing.
  The dataset has 6 reported sensitivities, 46 conditional effects and 38
  not-established entries. Missing evidence does not establish stability.
- Property values retain their grade, measurement conditions and supporting
  sources. Comparison tables retain environmental conditions, handling advice,
  molecular-weight basis and primary links.
- The historical Gibson source/PDF identity remains unchanged. Additional
  manufacturer, official-monograph and chemical-database sources are separate.
  No source-book text or pages are distributed by this extension.
- An independent source audit checked selected JRS, BASF, Merck, WHO/JECFA,
  PubChem/NIST and primary literature claims. No mandatory material factual
  correction remained in the audited claims. This was a targeted audit, not
  exhaustive verification of every source document or commercial grade.

## Chemical representation checks

All reference forms generate a parseable RDKit graph and accessible SVG.
Seven discrete reference-species graphs have computed molecular weights within
0.2 g/mol of the rounded source values. Hydration states remain distinct.
Commercial magnesium stearate and sodium lauryl sulfate are identified as
mixtures; their illustrated pure reference species are not treated as a
complete commercial composition.

Whole-polymer molecular weight remains unspecified for generic polymer entries.
PEG nominal averages and PVP grade-specific weight-average ranges retain their
manufacturer and analytical basis. Repeat-unit and parent-backbone-fragment
masses are never substituted for whole-polymer molecular weight. Polymer
diagrams disclose omitted chain lengths, end groups, substitutions, branching
and crosslinks as applicable.

## Software checks

The selected regression run covers material profiles, forms and structure
rendering, condition-preserving comparisons, export provenance, excipient
review state, Korean/English switching, project/view state, runtime reload and
adjacent impurity-search interfaces. **118 tests passed, with zero failures,
errors or skips**, in 164.50 seconds of pytest execution. One dependency warning
reported anyio's deprecated pytest `CallSpec2` import. The accompanying
`excipient-material-validation-summary.json` records the exact file selection
and machine-readable result. This is a selected regression run, not a rerun of
the historical full-suite report.

The test run uses Python 3.14.4, Streamlit 1.68.0 and RDKit 2026.3.1. Python
compilation and `git diff --check` passed.

Local browser inspection confirmed the lactose hydrate structure and molecular
weight, environmental cards with explicit unknown-evidence wording, and the
PVP Kollidon 30 range alongside its labelled repeat-backbone diagram.

## Limits

Software checks establish the described application behavior. They do not
establish the identity, purity, compatibility, shelf life, safety or regulatory
acceptability of an actual excipient lot or formulation. The reference-form
selector is an exploration choice, explicitly exported with
`material_identity_verified: false`. Lot-specific specifications, supplier CoA
and formulation studies remain necessary inputs to a material review.

Primary sources can be revised after the recorded access dates. Unknown
environmental effects remain explicit; the app does not infer universal
temperature, humidity or pH acceptance limits from product-specific examples.
