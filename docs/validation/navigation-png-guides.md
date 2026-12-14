# PNG navigation and result-reading guides

Date: 2026-12-13 (America/Chicago).

The existing five-view segmented control is presented as labelled PNG cards.
Desktop uses five columns; narrow screens use two columns with the final item
spanning the row. Labels wrap without horizontal scrolling. The two workspace
radio options use matching PNG cards and retain their native inputs, circles,
keyboard behavior and accessible names. Current and older Streamlit radio markup
are supported. Selection has a border, background and small underline; focus and
disabled styling remain native.

Five new transparent 1254 × 1254 PNGs were generated with the built-in imagegen
tool and copied byte for byte into `assets/nav-*-v1.png`. Exact prompts, original
basenames, sizes and hashes are in `assets/navigation-prompts.json`. Existing
PNG artwork and scientific records are unchanged. Validated local PNGs are
embedded through CSS variables; each image payload occurs once in the navigation
stylesheet. No external image request is added. Missing art leaves a simple
decorative background and fully functional native labels.

Six context-specific guides show an ordered, three-step way to read the existing
view. They do not derive a result, indicate execution or certify a review. SAR
guidance accompanies a non-error stored result; impurity guidance accompanies a
matched inventory; excipient guidance follows the selected reference form;
dissolution guidance accompanies a valid input summary. Project and NTR guides
describe their review panels, including unconfirmed or absent evidence.

Only empty decorative pseudo-elements animate. Menu PNGs have a single three-
second pulse. Guide borders highlight stages with two-second effects starting
at 0, 1.5 and 3 seconds, ending by five seconds. Text, molecular drawings, values,
plots, source records and category meanings remain stationary and fully visible.
The interface motion switch and reduced-motion CSS stop all new effects while
retaining the PNGs and all readable content.

## Verification

Latest results per test case pass **212 distinct selected tests**, with zero
unresolved failures or skips. The existing 195-case application run was started
while its motion-test source was being edited: eight AppTest fixtures captured
moved source lines and failed with fixture NameErrors. After the test files were
frozen, all 11 motion cases and 17 new navigation cases passed in a 28-case
recheck. The machine-readable report retains both runs and deduplicates by test
case using its latest result. No assertion about scientific state, exports,
stationary content or motion opt-outs was removed. The CSS selector parser now
preserves commas inside `:is()` when checking the exact decorative targets.

Desktop browser inspection confirmed all five PNG menu cards and two equally
wide workspace cards. A 320px check in Korean and English showed all five menu
names without text or page overflow. The final Korean item spans the row, and
the viewport override was reset. Arrow keys move native menu focus; Enter
activates the focused item. Computed guide timings match 0/1.5/3-second delays
and two-second durations. With motion disabled, all seven menu icon animations
and all three guide borders report `animation-name: none`; text retains opacity
1 and transform none, and the PNG backgrounds remain present.

Compilation, whitespace checks and independent source review pass. These are
selected software/presentation checks, not the historical full suite, a formal
accessibility audit or scientific/formulation validation. The existing anyio
pytest-plugin deprecation warning remains unrelated to this change.
