# TOxiScope decorative artwork

`toxiscope-motion-hero.png` is generated abstract brand artwork (2172 × 724).
It is decorative, with no chemical structures, measured values or scientific
results. Actual chemical drawings continue to come from their bound RDKit
graphs; this artwork is never used to establish identity or interpret evidence.

The interface keeps readable text in a separate layer above a navy veil. Motion
can be disabled in the interface and follows the system's reduced-motion
preference. No external image or font request is needed.

Original PNG SHA-256:
`1160ac92f9d0048ee039a5158988f4f84a1e174ab9287d1178715e00bccf4700`.

`nora-guide.png` preserves the existing NORA blue-glass shield character: a blue
S-shaped ribbon, white hands and feet, and a small card. It is copied without
re-encoding from the `nora` image in the existing public
[ToxiGuard/MediLens web artwork](https://github.com/lyn0109-Toxi/ToxiGuard-MediLens/blob/de34e65a1665ed22fd860920ce59c960b0c38f71/assets/quick-motion-png.json),
a 320 × 320 indexed PNG with transparency. This is the established web copy;
the full-resolution uploaded image is not bundled here.

The character is interface decoration, never a representation of a chemical
structure, measured result, expert review, model activity or autonomous analysis.
Its greeting does not indicate that a calculation or network request is running.
The interface provides a simplified local shield vector when the PNG is absent.

Preserved web PNG SHA-256:
`aa4263e768c7b4a1cf9773004080605983d4ee2fb3c7aa9b6d6338093f4a0e19`.

## Scene artwork v1

Five transparent PNG illustrations provide decorative context for six views:

| PNG | Views |
| --- | --- |
| `scene-structure-v1.png` | Structure |
| `scene-impurity-v1.png` | Impurity and evidence |
| `scene-excipient-v1.png` | Excipient |
| `scene-dissolution-v1.png` | Dissolution |
| `scene-project-v1.png` | Project |

Each is a 1536 × 1024 RGBA PNG, 1,512,876–1,823,825 bytes. The original
generated PNGs are preserved byte for byte, without resizing or re-encoding.
[visual-scene-prompts.json](visual-scene-prompts.json) records the built-in
`image_gen__imagegen` mode, exact common prefix, five motifs, common suffix and
assembled prompts, generated source basenames, dimensions and matching source
and repository SHA-256 hashes. Private absolute generation paths are omitted.
Generation used `transparent_background: true`, with no reference images.

Scene banners use `object-fit: contain` so the complete illustration remains
visible. Text, molecular graphs, charts and scientific data occupy separate,
stationary layers. Main-workspace decorative effects finish within 12 seconds;
the motion toggle and `prefers-reduced-motion` stop them. Artwork is loaded from
registered local files as data URIs, with no external image request. Missing or
invalid files use an abstract CSS background. These illustrations do not encode
chemical identity, measured outcomes, approval or analysis progress.

## Navigation icons v1

Five transparent 1254 × 1254 RGBA PNGs decorate the existing native controls:

| PNG | Menu and workspace use |
| --- | --- |
| `nav-structure-v1.png` | Structure menu and strategy workspace |
| `nav-impurity-v1.png` | Impurity menu and evidence workspace |
| `nav-excipient-v1.png` | Excipient menu |
| `nav-dissolution-v1.png` | Dissolution menu |
| `nav-project-v1.png` | Project menu |

The generated originals are preserved byte for byte.
[navigation-prompts.json](navigation-prompts.json) records the built-in
`image_gen__imagegen` settings, exact prompts, source basenames, dimensions and
SHA-256 hashes. The icons load from local files as data URIs; there is no image
network request.

The main menu shows five cards on desktop and two columns on mobile. Every
label remains visible and wraps without horizontal scrolling. Both sidebar
workspace choices have an icon and retain their native radio controls. PNG
decoration pulses once over three seconds. The result-reading guide keeps all
three text steps stationary while an outline highlights 1 → 2 → 3, finishing
within five seconds. The motion toggle and `prefers-reduced-motion` stop these
effects while preserving the icons and text. Scientific values, statuses and
source data remain unchanged.

## SAR result artwork v1

Four transparent 1254 × 1254 RGBA PNGs decorate the existing SAR result tabs
and their section headings:

| PNG | Result section |
| --- | --- |
| `result-evidence-v1.png` | Evidence composition |
| `result-properties-v1.png` | Structure and properties |
| `result-impurities-v1.png` | Degradation and impurities |
| `result-export-v1.png` | Review and export |

The generated originals are copied byte for byte, without resizing or
re-encoding. [result-prompts.json](result-prompts.json) records the built-in
image-generation settings, exact prompts, source basenames, dimensions and
SHA-256 hashes. These are registered local PNGs embedded as data URIs; they
require no external image request and do not represent real molecular graphs,
measured results, predictions or regulatory approval.

Responsive styles target four native tab cards on desktop and two columns on
narrow screens. Matching artwork accompanies the three property groups and
three export cards. The evidence composition bar uses actual package-record
counts and static count/total segment widths, with distinct empty and
unavailable states. Source wording, conditions and supporting details remain
available; the graphics do not imply risk, probability or source independence.

The selected tab PNG greets once over 2.6 seconds, the active section PNG over
2.8 seconds, and empty card-border decoration over three seconds. The motion
toggle and `prefers-reduced-motion` stop these effects while preserving the
icons, text and static data. Scientific values, reported statuses, molecular
drawings and JSON/TXT download payloads are unchanged.
