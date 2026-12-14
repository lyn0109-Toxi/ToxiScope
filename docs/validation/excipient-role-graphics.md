# Excipient formulation role graphics

Date: 2026-12-14 (America/Chicago).

## Source and display contract

The selected material starts with its exact authored functions, a conceptual
role illustration, its original purpose summary and separate dosage-form
context cards. The original grade note is expandable immediately below.
No generic scientific definitions, extra functions, dosage recommendations or
approved role/form pairs were added to the catalogue.

The current catalogue has 100 materials, 83 distinct English function labels,
162 function assignments and 64 distinct English dosage-form context strings.
Composite functions and candidate qualifiers remain whole labels. Materials
such as PVP and crospovidone retain their distinct binder and disintegrant
records; MCC does not acquire a binder role from its compaction summary.
Selected-grade and low-endotoxin restrictions remain in the displayed form
contexts.

The comparison is an exact-function-by-material matrix for the existing
two-to-five-material comparison selection. A recorded function is distinct
from a complete record that does not list it, and from unavailable or malformed
function data. Absence from the record is not a suitability decision. The
English function identity supplies the y-axis domain, so different functions
with the same Korean wording remain separate rows. Source IDs are resolved only
when explicitly attached to that function; the result is linked reference
metadata, not independent verification of the documents' functional claims.

All source labels, summaries and grade notes are HTML escaped. Fixed local SVG
drawings are decorative conceptual images. They do not depict chemical
structures, quantitative measurements, process results or role-to-form links.
The role/form model, existing review checklists, project notes and export
payloads are unchanged by the new display.

## Verification scope

The selected automated checks cover all 100 records in both languages, exact
role and form labels, source fields, candidate/grade qualifiers, unknown data,
same-Korean/different-English function identities, HTML escaping, canonical
selection and review export contents (apart from regenerated creation times).
Existing excipient, material, chart, asset
and motion regressions are included. Browser checks cover actual SVG rendering
and chart rows on desktop and a 390-pixel-wide viewport.

These checks validate presentation and source preservation. They do not verify
functional performance, material identity, formulation compatibility, permitted
exposure or regulatory acceptance.

## Recorded checks

The new role-focused suite passed 108 cases. Existing excipient, visual,
material, expansion, chart, PNG-asset and motion suites passed 171 cases.
Together these are **279 distinct selected cases**, with no failures, errors or
skips. Compilation and whitespace checks also passed. The existing anyio
pytest-plugin deprecation warning remains. Run counts and source hashes are in
`excipient-role-graphics-validation-summary.json`.

The local browser displayed the PVP binder illustration and original granulation
summary before material properties. Actual decorative SVGs rendered in the DOM.
Korean/English switching retained the selected material, function filter and
PVP/crospovidone comparison. At 390 × 844, the overview and role chart were 326
pixels wide without page horizontal overflow. The two comparison rows each had
40-pixel cells; Binder and Disintegrant remained on separate rows. The temporary
viewport override was reset.

Initial browser inspection exposed a fixed-height chart problem: long diagonal
material labels consumed the 90-pixel total canvas, collapsing the two plot rows.
The final chart allocates a 40-pixel step per exact function row. A regression
test now requires this row-step contract, and browser geometry confirmed the
corrected separation. Fixed drawings are escaped, local conceptual SVG rather
than external images; no uploaded book or project file was transmitted.
