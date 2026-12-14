# Property and impurity comparison charts

Date: 2026-12-14 (America/Chicago).

## Data contract

The SAR comparison derives each displayed descriptor from the same technically
bound graph used for that row's structure display. The assessed parent remains
the assessment snapshot, even when the user has typed a different pending input.
Reference, candidate and predicted graphs retain their scope. A missing graph,
identity conflict or failed graph binding does not produce a numeric zero.

Each numeric property has its own unit and axis. Negative cLogP values remain
negative. Formula weights, repeat-unit masses and whole-chain molecular-weight
statistics do not become an interchangeable generic score. Excipient numeric
claims are compared only within a compatible definition, unit and stated
condition. Qualitative or unparseable claims remain available with their source
and explanation. No min-max normalization, inferred percentage or composite
ranking is added.

The impurity coverage matrix follows the existing name/source filters. Its
cells describe the displayed graph and loaded record linkage, not sample
occurrence, independent-study counts or biological confidence. Individual
reported assay outcomes retain their endpoint, test system, metabolic
activation, dose, exposure, reporter qualifications, limitations and source.
Different endpoint results are not pooled into a toxicity conclusion.

Environmental factors use nominal categories with explicit unknown states.
Chart values and outcome colors are stationary; the existing optional PNG
decoration remains separate from quantitative encodings.

## Verification scope

Validation checks the plotting data against the current source records and
RDKit calculations, unit/condition separation, graph-binding failure behavior,
empty and unavailable data, canonical control state across language changes,
and exact evidence exports. Existing tests cover source scopes, project and
review boundaries, checklist behavior and historical-source handling.

Targeted browser checks cover actual chart rendering, comparison controls,
Korean and English labels, and narrow-screen layout. These software and
presentation checks do not establish chemical identity, experimental property
accuracy, formulation suitability or regulatory acceptance.

## Recorded results

The selected runs passed **466 distinct tests**, including 45 new chart and
integration cases, with no failures, errors or skips. Repeated cases are counted
once. The run/file counts and final production-file SHA-256 values are in
`comparison-charts-validation-summary.json`. An existing anyio pytest-plugin
deprecation warning remains. Compilation, whitespace checks and independent
source review passed.

Desktop and 390 × 844 browser checks confirmed actual chart rendering and PNG
download controls. The acetaminophen example shows the parent plus five eligible
reference graphs, with three unavailable graphs explicitly excluded from the
numeric comparison. The impurity matrix reconciles exactly to five depicted and
three unknown structures. Five source assay reports remain in four endpoint
views. Korean/English switching retains the selected result context.

For mannitol and sorbitol, the browser displays the reported pH ranges 5–6.5 and
5–7 under their common 25°C, 182 g/L condition. The environment matrix retains
each factor's original category. Native chart/SVG widths fit the phone viewport
without page horizontal overflow. A long source tooltip was observed at x=12,
width=366 within the 390-pixel viewport, with wrapping and scrollable overflow.
The temporary viewport override was reset.

Browser inspection found and corrected three display defects: missing Pandas
string cells had been treated as truthy NaN values in the new structure matrix;
long labels and padding squeezed the mobile property bars; and long source
tooltips could extend beyond the phone viewport. Added regression checks bind
the matrix to actual depiction output (including NaN/None/empty cases) and bound
the bar-chart margins and legend. Constant-only numeric views also now include
zero to avoid a degenerate axis, while nonconstant reported ranges retain their
existing scale and unchanged endpoints.
