# SAR result graphics and PNG section design

Date: 2026-12-13 (America/Chicago).

The existing Evidence inventory, Structure and properties, Degradation and
impurities, and Review and export tabs now use four labelled PNG cards. Their
native labels, locale selection, tab index and keyboard behavior are preserved.
The design uses four desktop columns and two narrow-screen columns. Decorative
PNG section headings and small card accents organize the data beneath the tabs.
The four generated PNGs are preserved byte for byte; exact prompts, dimensions,
source basenames and hashes are in `assets/result-prompts.json`.

Evidence inventory shows the actual package record-slot counts in a static
composition strip and three labelled count cards. Segment widths are calculated
from the supplied bucket counts and total; no displayed percentage, risk,
confidence or independent-study count is inferred. A confirmed empty list shows
three zeros and an empty strip, while unavailable data retain the original
unavailable message. Existing scientific wording and original record tables
remain available.

Structure properties are grouped into molecular composition, partition/polarity
and bonds/size cards. The same seven original metrics and values remain native
Streamlit metrics, with units and the original calculated-descriptor caveat.
The original canonical SMILES is one expansion away. Reaction details retain
their hypothesis/reference badge, pathway, condition, explanation, class, source,
raw JSON and bound graph audit within a clearer card. Export has three file
cards, retaining filenames, serialization and payloads; current and stored
source/audit/narrative records stay separate.

Selected tab PNGs move for 2.6 seconds, section PNGs for 2.8 seconds and empty
card-border overlays for 3 seconds, each once. The active native panel controls
when the result decoration applies. Text, values, chemical drawings, composition
widths and category colors remain stationary. Motion OFF and reduced-motion CSS
stop every new effect and keep the PNG artwork visible.

## Verification

Two frozen-source runs passed **143 distinct selected tests**: 123 existing
screening/data/SAR/structure-review/language/impurity UI checks and 20 focused
result-design/motion checks, including nine new result-design cases. No failures,
errors or skips remain. The exact file counts, times and environment are in
`sar-result-graphics-validation-summary.json`. Test sources were frozen before
the runs; no assertions about scientific state, raw data or exports were removed.

Desktop browser inspection with an acetaminophen example confirmed the four
PNGs, 4-column cards, record counts 1/0/0 and a static one-record strip. The
original property values remained C8H9NO2, 151.16, 1.35, 49.33, 2/2, 1 and 1/11.
The native Streamlit 1.68 tab markup uses `role=tablist` and direct `role=tab`
elements; only the active result panel has `role=tabpanel`. The CSS was aligned
with that observed DOM rather than an older BaseWeb-only selector.

At 390 × 844, all four result tabs appeared in two columns without text or page
horizontal overflow. English switching retained Review and export selection.
The three download controls remained reachable and unclipped. With motion OFF,
computed tab-icon, heading-image and card-border animations were all `none`;
the evidence-segment width, opacity and transform remained static. The temporary
viewport override was reset. Reduced motion was verified through CSS tests
without changing the operating system preference.

Compilation, whitespace checks and independent source review pass. These are
selected software/presentation regressions and targeted visual checks, not the
historical full suite, a formal accessibility audit or scientific/formulation
validation. The existing anyio pytest-plugin deprecation warning is unrelated.
