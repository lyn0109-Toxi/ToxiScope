# Graphics and motion refresh

Date: 2026-12-16 (America/Chicago).

The refresh enlarges the existing static PNG artwork and separates scene
illustrations from the reading surface. Each scene has three localized review
topics. Native menu keys, labels, focus behavior and selection values are
unchanged. The compact NORA illustration is larger and its caption remains
inside the header.

Reading guides retain their original three-step semantic lists, numbers and
descriptions, adding fixed pictograms, connectors and decorative halos.
Excipient role diagrams, property icons and environment badges have stronger
visual hierarchy. No source role, formula, molecular drawing, property value,
condition, source link, environmental category or export content was rewritten.
The existing PNG files are unchanged; no remote image requests were introduced.

Motion applies only to empty decorative elements, existing artwork and card
edges. Guide accents settle within five seconds; the scene orbit dot follows
an ellipse once over eight seconds; role halos and card accents play once for
2.6 seconds. Numeric labels, text, scientific SVG paths and plotted values do
not animate. The global toggle, explicit per-section disabled attributes and
`prefers-reduced-motion` rules stop new effects. Role HTML has a strict boolean
opt-in; pure builder calls default to still decoration.

Responsive behavior uses available container width as well as viewport width.
The navigation becomes two columns below 650px of available width, guides
become vertical below 720px, and scene art moves below its copy below 520px.
At 380px and below the first four navigation cards put icons above text to
keep English words readable. Environmental tiles become a single column on
the smallest screens. Role cards stack according to their available width.

Validation passed **280 distinct selected tests** across scene artwork,
motion/navigation, excipient roles, source-preserving graphics and new motion
state checks. Checks include local static PNG integrity, invalid/APNG fallback,
immediate text visibility, finite decoration, disabled/reduced-motion rules,
language and motion cycles, scientific state and fresh download preservation.
Independent code review and syntax/whitespace checks passed.

The local Chromium browser confirmed the desktop scene/role/guide layouts,
Korean/English labels, the NORA caption bounds and actual motion-OFF computed
styles (`animation: none`, zero transition, no transform). At 768px the sidebar
was explicitly opened: menus used two columns and guides one column without
document overflow. At 320px the sidebar was collapsed: navigation labels,
role panels and single-column environment/guide layouts stayed within the
viewport. Temporary viewport overrides were reset. The operating-system
reduced-motion preference was checked in automated CSS tests, not changed in
the user's system settings.

Initial scene checks encountered macOS cloud-only PNG placeholders. Tracked
PNG bytes were restored from the unchanged Git objects, with no asset changes
in the final diff. The final scene suite passed using actual local PNGs;
production asset loading and fallback logic were not changed.

Machine-readable results are in `graphics-motion-refresh-validation-summary.json`.
These are focused software and browser checks, not the full historical suite,
every device/browser combination or a formal accessibility certification.
