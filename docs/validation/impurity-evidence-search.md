# Impurity evidence search: feature and validation handoff

- Base: `810830261be8698da5fd1b0f6166c6f278ad1982`.
- Branch: `feat/impurity-evidence-search`.
- Entry: run the existing Streamlit app, then select **Analysis view → Impurity search**.
- Existing structural assessment is not required before searching.
- Final full suite: **1570 passed, 3 skipped, 27 subtests passed in 503.74 seconds**.
- Skips are the three optional R numeric checks (`Rscript` is not installed).
- Final outbound network attempts: **0**. All modified code was frozen for this run.

## Local search and selection

`core/impurity_search.py` exposes `search_impurity_evidence(query, *, query_type="text")`.
The response schema is `impurity-evidence-search.v1`; statuses are `empty`,
`matches`, `not_loaded`, and `invalid_input`. The search scope is `local_catalogue`
and `automatic_external_lookup` remains false.

The bounded catalogue contains seven parents: Acetaminophen / Paracetamol,
Aspirin / Acetylsalicylic acid, Telmisartan, Caffeine, Atorvastatin, Rosuvastatin,
and Brivaracetam. Existing official references and unverified legacy records
retain their distinct origin and identity states. Recorded source-check dates
are snapshot metadata (latest loaded date: 2026-12-04), not live currentness.

Text search indexes loaded names, aliases, CAS identifiers, source designations,
and selected assay/source titles. NFKC/case/spacing normalization is typographic;
it does not authenticate identity. Exact impurity terms outrank partial parent
names; an exact parent name returns its whole inventory. Inputs must be valid
UTF-8 text, contain no control/format characters, and be at most 4096 characters.
Only `text` and `smiles` query types are accepted.

SMILES search uses exact supported canonical graphs. Salts, fragments, isotopes,
and specified stereochemistry are preserved. No similarity, substructure,
tautomer, or salt normalization is added. Unresolved source letters receive no
inferred structure, and the existing Brivaracetam identity-conflict graph stays
withheld. Parent ownership is explicit; foreign legacy graph hits are not merged.

Each match retains a detached full parent inventory plus `matched_row_ids`.
`matched_inventory(match)` creates a separate display selection, retaining the
original digest as `source_inventory_fingerprint` and recomputing a subset digest.
Original source scope, assay conditions, qualifications, and candidate limits remain.

## Presentation, optional literature lookup, and compatibility

- `presentation/impurity_search.py`: search controls, selected inventory, local JSON
  download, and a separate unreviewed PubMed candidate panel.
- `core/impurity_literature.py`: `search_impurity_literature(query,
  allow_external=False, limit=5)`; external lookup requires explicit opt-in and
  submission of a bounded text query (maximum 512 characters).
- PubMed returns bibliographic metadata only. It does not retrieve abstracts or
  full studies, extract assay outcomes, or populate the curated study inventory.
  Live PubMed availability was not validated within this environment's network allowance.
- External errors and empty results preserve the local results and original evidence.
- Search uses separate UI/filter state. Existing SAR, descriptive BE, NTR review,
  provenance, and exports remain available; existing datasets and engines are unchanged.

## Targeted validation evidence

| Run | Passed | Evidence |
| --- | ---: | --- |
| Existing impurity/source regression | 135 | Inventory, impurity UI, structure search, and genotoxicity-source checks |
| Local search backend | 80 | `tests/test_impurity_search.py` |
| Search UI and integration | 19 | `tests/test_impurity_search_ui.py`, `tests/test_impurity_search_integration.py` |
| Optional literature client | 58 | `tests/test_impurity_literature.py` |

These are separate targeted runs; the final combined count belongs in the full-suite result.
The combined search-UI/integration/literature run passed 77 checks with zero
outbound attempts. An initial full run exposed 12 UI-test failures from a
collection-time module reference made stale by the existing bootstrap refresh;
the tests now patch the current imported component. No production reload change
was needed. The final full-suite run passes with that test fixture correction.
Backend tests block requests/urllib/socket networking and check names/CAS/Korean/
fullwidth text, strict inputs, exact graphs, unresolved/conflicted identities,
parent isolation, deterministic detached results, source preservation, and digests.
Literature-client tests use controlled responses and failure cases, not live-provider validation.

Executable local smoke checks: `카페인` returns its five linked reference entries;
`123-30-8` selects 4-Aminophenol (five individually qualified study records);
`살리실산` selects Salicylic Acid rather than the entire aspirin inventory.
These record counts describe loaded data, not a toxicological conclusion.

Full validation command: `PYTHON=/workspace/.venvs/toxiscope-impurity-search/bin/python bash scripts/validate.sh -q -p no:cacheprovider`.
The run additionally sets `PYTHONDONTWRITEBYTECODE=1` and
`PYTHONPATH=/workspace/.cache/toxiscope-search-offline` to block outbound requests.
Full log: `/workspace/toxiscope-impurity-search-validation.log`.

No ML or scientific validation claim is made. Search matches, record counts,
software tests, and bibliographic candidates do not establish impurity occurrence,
absence, negative genotoxicity, safety, an ICH M7 class, or regulatory acceptance.
No remote push, deployment, or merge is part of this handoff.
