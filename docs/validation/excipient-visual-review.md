# Excipient visual review and language consistency

Date: 2026-12-12. This update changes the presentation of the 100-material
catalogue and corrects language mixing. It does not add materials or revise
chemical identities, molecular weights, structures or source records.

## Result

The main view uses a larger structure panel, form-specific mass and formula,
six environmental evidence tiles, property cards and a comparison matrix.
Lengthy descriptions, source documents, full tables and project review fields
are collapsed by default. Each property card has a native expandable control
retaining the complete grade/measurement conditions and clickable source links.
Comparison cards respond to the selected factor or molecular-weight field.

Names, selector options, measurement-basis explanations, formula/composition
display prose and SVG accessibility descriptions follow the session language.
Original source titles, chemical notation, technical acronyms and user-entered
notes remain original. Raw formula/repeat-unit fields are preserved in exports;
separate bilingual display fields handle explanatory prose.

Environmental symbols encode the loaded evidence category, not numerical risk.
Missing evidence remains explicitly unknown, with a question mark and grey
category. No safe category, zero-risk value, radar score, inferred stability pH
window or allowable temperature was introduced. Structure scope and multi-formula
unit notes remain visible beside the drawing, including when details are closed.

## Verification

The three selected runs pass 254 unique tests: 138 data/i18n tests, 12 existing
excipient UI regressions and 104 new graphics/language tests. The exact results
are recorded in `excipient-visual-validation-summary.json`. These are selected
regressions rather than a rerun of the historical full test suite.

The new checks cover all 100 materials in both languages, complete card values,
conditions and sources, qualitative environment categories, scoped mass data,
HTML escaping and HTTPS links. Real Streamlit UI tests cover language cycles,
canonical selections, grade variants, comparison fields, notes, checks, project
separation, book/external source scope and downloaded JSON equality with the
current export. Timestamp regeneration is distinguished from content changes.

The locale audit corrected 51 translated text fields and added 70 bilingual
display pairs. Independent comparison with the previous commit verified 2,151
protected original fields, including formulas, repeat units, molecular-weight
objects, SMILES and source objects/references, remained unchanged. All 100
profiles validate; no Hangul remains in English translation fields. The new
profile fingerprints and file digests are in `excipient-visual-locale-audit.json`.

Desktop browser inspection confirmed visible SVG icons, the property grid,
Korean/English name switching and native detail expansion with a working source
link. Graphics use escaped Markdown HTML because this Streamlit version strips
inline SVG from `st.html`. Python compilation and whitespace checks also pass.
