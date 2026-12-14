# Scene PNG artwork and interface motion

Date: 2026-12-13 (America/Chicago).

Five transparent PNG illustrations now accompany structure exploration,
impurity search, excipient review, dissolution comparison and project review.
The evidence workspace shares the impurity illustration. All files are bundled
locally, retain their generated alpha channel and use contain-fit display.
The prompt set, dimensions and SHA-256 values are recorded in
`assets/visual-scene-prompts.json`. The existing hero and NORA PNGs are preserved.

Each scene has a small inward movement, decorative ambient highlights and a
light sweep. NORA greets the reader and card edges briefly highlight; desktop
hover and keyboard focus provide feedback. Effects settle within 12 seconds.
The motion switch and reduced-motion CSS disable the added effects. Banner text,
data cards, scientific values, chemical graphs and charts remain stationary and
opaque from the first frame. The illustrations do not report scientific results
or indicate that an analysis is running.

The presentation changes no catalogue, structure, mass, source or calculation
record. Shorter brand headers in secondary views reserve space for the new
scene graphics. The structure view retains its full initial header.

## Verification

The selected run passed **171 tests**, with no failures, errors or skips:

```
python -m pytest tests/test_visual_assets_ui.py tests/test_motion_ui.py \
  tests/test_excipient_visual_ui.py tests/test_excipient_expansion_ui.py \
  tests/test_language_ui.py tests/test_workbench_ui.py -q
```

The 32 new tests cover the six registered scenes, five workbench views and the
evidence workspace; static PNG decoding, invalid-file fallback, local-file
scope, accessibility, language and motion combinations, reduced-motion CSS,
and preservation of current excipient review state and downloaded JSON. The
11 existing motion tests also preserve SAR/BE/NTR export and evidence behavior.
The remaining selected tests cover the expanded catalogue, visual locale and
workbench behavior. This is a selected regression run, not the historical full
suite or scientific/formulation validation. One existing anyio pytest-plugin
deprecation warning remains.

Desktop browser inspection of the local app confirmed the 1536 × 1024 PNGs load
from data URIs and use `object-fit: contain`. Structure and excipient banners
rendered without exceptions. Disabling motion produced computed
`animation-name: none` for scene artwork, its halo/sweep and excipient card
edges. Card contents retained opacity 1 and transform none. Reduced motion was
checked by CSS tests rather than by changing the computer's system preference.

Compilation and `git diff --check` also passed. Machine-readable results are in
`visual-assets-motion-validation-summary.json`.
