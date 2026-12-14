# Readability and review layout

Date: 2026-12-13 (America/Chicago).

The review layout now has a compact brand header, a semantic scene heading and
grouped browsing controls. The five-stage guide is in a collapsed sidebar
section. Excipient and impurity views suppress their repeated module heading
when the scene heading is present; the standalone renderers retain their default
introductory heading. The selected excipient and comparison have distinct
containers. The molecular-weight metric is bordered, larger and allowed to wrap.

Body text, captions, labels and card conditions use larger type and line spacing.
Excipient properties use two desktop columns and one narrow-screen column.
Environmental categories retain their three original meanings, glyphs and
colors in three desktop columns or two narrow-screen columns. Native navigation
and tabs use minimum 44px controls and horizontal scrolling when needed.
Source and measurement qualifications are not line-clamped or truncated.

No catalogue, source record, chemical identity, molecular weight, structure,
calculation, PNG asset or scientific status was revised. Original widget keys,
canonical values, review-state callbacks and export construction remain in use.
Motion behavior and its opt-outs are retained. An independent diff review found
one duplicate impurity heading, which was removed using the same optional-intro
pattern as the excipient view.

## Browser verification

At the existing desktop viewport (1280 × 720), the excipient scene description
changed from 12.8px to 15px. Property headings are 16px, details are 14px,
environmental labels are 14px and the selected molecular weight is 30px.
Navigation controls measure 44px high. The view has one excipient heading and
one impurity heading; the sidebar guide opens as five vertical steps. Header
controls remain below Streamlit's toolbar. PNG artwork still loads locally.

The 390 × 844 responsive check confirmed a single property column, two
environmental columns and no document or main-content horizontal overflow in
Korean and English. Navigation overflow is confined to its own horizontal
scroller. The viewport override was reset after verification. Decorative
pseudo-element borders extend 3px past cards, while text remains within each
card. This is a targeted visual check, not a formal accessibility audit.

## Regression verification

The selected run passed 195 tests. These application tests cover search, empty results, all catalogue entries,
material variants, comparison, bilingual rendering, source/PDF scope, review
notes and checklist invalidation, current JSON downloads, local scene assets,
motion opt-outs and existing SAR/BE/NTR state and exports. The final CSS metric
adjustment additionally passed 54 repeated motion, visual-asset and workbench
tests. Repeated tests are not counted as new coverage. Exact results are in
`readability-design-validation-summary.json`.

Python compilation and whitespace checks pass. These are software and
presentation regressions, not scientific/formulation validation or a rerun of
the historical full suite. The existing anyio pytest-plugin deprecation warning
is unrelated to this change.
