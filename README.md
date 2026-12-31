# TOxiScope

Structural alert screening, optional local Ames read-across kNN and regulatory
evidence review with impurity evidence, degradation profiling and draft narratives.

The SAR screen executes **20 versioned SMARTS alert/context rules**, including
N-nitroso motifs and separately labelled nitrosation-precursor context. An optional
**VEGA Ames kNN 1.0.1** statistical read-across model runs locally on explicit request.
The app does not establish calibrated mutagenicity probabilities or independent
validated complementarity between the model and the expert rules. No alert is an
unknown finding within this limited screen, not proof of safety, negative
mutagenicity or ICH M7 Class 5. A shared
drug-substance alert does not establish control or Class 4. The app leaves the
ICH M7 class unassigned for qualified review. Local historical dossier assertions
are unverified source leads; records with identified identity/source errors are
quarantined, excluded from normal assay/class evidence, and retained for audit.
Workflow checks assess software output completeness and traceability, not
scientific validation or regulatory acceptance.

The application reviews supplied molecular graphs and linked source records.
It does not identify or quantify constituents or related substances in a physical
sample from HPLC, LC-MS or NMR raw data. Peak integration, calibration, response
factors, recovery, precision and LOD/LOQ validation are not implemented. The
hand-authored SMARTS rules have no established external predictive performance
or validated applicability domain. Technical model-execution checks do not
reproduce the developer's external model validation. No match, no source record
or no generated product is not
a negative assay, absence of impurities or evidence of stability. Disconnected
graphs retain all fragments and withhold cLogP because a salt/mixture partition
model is not established.

The [structure-based validation review](docs/validation/structure-based-validation-2026-12-31.md)
records the supported uses, source/identity quarantines, withheld reaction rules,
software checks and remaining scientific/analytical validation gaps.

## Nitrosamine intake and ICH M7 evidence review

The **Acceptable intake and ICH M7** tab matches six curated nitrosamines to
12 separate FDA/EMA lifetime references by exact molecular graph. It shows the
published ng/day value, basis, source location and snapshot date; a match does
not verify a customer sample or adopt a product specification. Confirmed
single-impurity scenarios compare entered ppm × recorded mg/day with the
reference in ng/day. No CPCA, less-than-lifetime adjustment or combined-impurity
allocation is calculated.

Reviewers can record source URLs, study/search findings and adequacy assertions.
A five-class evidence matrix shows conditional review paths and missing data.
These assertions are not independently verified studies. Class 4 requires a
reviewed reference compound and alert environment; local QSAR cannot establish
Class 5. Specialist nitrosamine/cohort Class 4/5 and certain negative
carcinogenicity/external-QSAR paths are not automated. Final ICH M7 class and
project-adopted intake remain unassigned. Saved reviews are rebound to the
structure, dose and source snapshot before charts and JSON/TXT/worker reports.

See the [source review](docs/validation/nitrosamine-ai-source-review.md),
[ICH evidence framework](docs/validation/ich-m7-evidence-framework.md) and
[validation record](docs/validation/nitrosamine-ai-m7-validation-2026-12-31.md).

## Optional local Ames statistical model

After assessing a current structure, explicitly request **VEGA Ames kNN** from
the genotoxicity review. Ordinary rule screening, reports and automated tests
do not download or run this model. The first explicit preparation retrieves the
official VEGA GUI 1.2.6 software archive (about **218 MiB**) and verifies its fixed
SHA-256 before extracting the reviewed engine. The app launches only the selected
model in a headless local Java process; it does not launch the desktop GUI or
download unrelated Python/Conda models. The upstream engine is not rehosted in
this repository. See [the official distribution and GPL statement](https://www.vegahub.eu/download/vega-qsar-download/)
and [third-party notices](scripts/vega/THIRD_PARTY_NOTICES.md).

Deployment requires **Java 17 or newer**. Streamlit Community Cloud uses
`default-jdk-headless` from `packages.txt` (Java 17 on Debian 12, Java 21 on Debian 13); the JDK compiles the small bridge
in `scripts/vega/`. A local JRE-only installation may explicitly prepare the
SHA-pinned Eclipse ECJ compiler (about 3.2 MiB). Administrators can configure
`TOXISCOPE_VEGA_JAVA` and `TOXISCOPE_VEGA_CACHE` for an existing Java executable
and persistent runtime cache. Downloads request fixed public software URLs;
the submitted structure is passed to the local engine on standard input and
is not sent to a QSAR service. One engine process per Python worker is allowed,
with a 384 MiB Java heap limit, bounded output and a timeout. Initial preparation,
runtime availability and individual execution failures remain explicit states.

The endpoint is **bacterial reverse mutation (Ames)**. This is a statistical
read-across kNN model with up to four model-selected neighbours, not an
experimental assay or an overall genotoxicity assessment. The displayed raw
model class is separate from the applicability-qualified model signal. Following
the [model's QMRF 1.0.1](https://www.vegahub.eu/vegahub-dwn/qmrf/QMRF_KNN_MUTA.pdf),
ADI ≥0.9 is the model's in-domain category; ADI from 0.65 to below 0.9 is potentially
outside and below 0.65 is outside. This integration withholds the usable signal
unless ADI ≥0.9. **ADI is not a toxicity or safety probability.** Missing or
unsupported outputs remain undetermined. Bundled reference-data observations,
when returned, retain a separate label and unreviewed-original-study status.

Input is bound to the current canonical graph and model/adapter versions. The
adapter preserves the submitted structure: it does not remove salts, neutralize,
select a parent or restore stereochemistry. Disconnected graphs, isotopic labels,
net-charged structures, unsupported elements and graphs beyond the execution
size bound are withheld. Net-neutral charge-separated nitro representations may
run. If the engine's returned graph loses stereochemistry or otherwise differs,
no model prediction is interpreted. A graph match checks technical consistency;
it does not establish stereochemical predictive specificity.

Current QA includes packet/input/version/applicability failure cases, successful
official runtime installation and public-structure engine probes. These are
software checks, **not an external sensitivity/specificity validation**. A public
nitrobenzene probe produced a negative kNN class while the expert nitro motif
matched; both findings remain visible for review. Nitrosamine-specific coverage,
chromosomal damage and other genotoxic mechanisms require separate evidence.
No automated CPCA category, enhanced-Ames finding, acceptable intake or final
ICH M7 class is assigned. N-nitroso/high-potency cohort context withholds the
generic TTC; a negative model output does not remove that guard. The official
QMRF also contains inconsistent rat-carcinogenicity wording in section 3.5;
the executed endpoint and this limitation remain explicit in the audit/export.
See [implementation evidence and limits](outputs/validation/genotox-expansion/model-feasibility.md).

## Interface language

Use **언어 / Language → 한국어 / English** at the top of any workspace.
Korean is the default, and the choice belongs to the current session. Menus,
controls, charts, structure/impurity cards and authored review guidance switch
languages. Frozen public-source summaries have explicit, source-scoped English
display translations; modified or unknown source text retains its original
wording. Scientific names, SMILES/CAS identifiers, customer input, uploaded
documents, source excerpts, original audit tables and report/export payloads
retain their original values and language. No translation service is called.

Language changes preserve canonical widget values, analysis snapshots,
dissolution profiles/settings/results and NTR source/review state. Translations
are resolved per session at render time. Native widget formatters capture the
current render's labels; their keys and internal option values stay stable.
Native choice values are re-emitted when their wire labels change, and tabs
retain a language-independent selection index. Pending dissolution edits are
committed through the original editor before its translated columns change;
actual input edits still invalidate stale calculations or review approvals.
Localized editor column labels use native formatting over the original rows,
so review approvals and calculation/review fingerprints remain language-free.

## Graphic design and motion

The main workspace uses a compact brand header and one scene title per review
view. The five-stage guide is available in the sidebar's collapsed **검토 흐름 /
Review flow** section. Excipient search, function filtering and selection share
one browsing card; the selected profile and comparison occupy separate cards.
This reduces repeated introductions before the material information.

Main body text is 16px, captions and input labels are 15px, and excipient
conditions, sources and category labels are at least 14px. Molecular-weight
values are larger and wrap rather than hiding long ranges or scope text.
Property cards use two columns on desktop and one on narrow screens;
environmental tiles use three or two columns. Long native tab labels remain
accessible through horizontal scrolling with 44px minimum controls. Main view
navigation instead uses five cards on desktop and two columns on mobile, with
all five labels visible and wrapped without horizontal scrolling. Full scientific
wording, units, conditions and sources remain available.

The header uses the local decorative PNG in `assets/toxiscope-motion-hero.png`
beside a quiet, opaque reading area. White information cards, clear borders and
darker secondary text separate the evidence from the decorative background.
Source notes, assay conditions and interpretation limits use at least 14px text
with wider line spacing. Native main/sidebar captions use opaque text, without
changing disabled controls or the meaning of reported outcome colors.
Actual molecular graphs, reported outcomes, charts and numerical labels remain
the underlying scientific display, with no animated risk or progress values.
The generated background artwork contains no chemical structures or study data.

Five transparent scene PNGs in `assets/scene-*-v1.png` decorate the structure,
impurity, excipient, dissolution and project views; the evidence view reuses the
impurity illustration. Scene banners use `contain` to display the complete art.
The original PNGs are preserved without re-encoding. Exact generation prompts,
source basenames, dimensions and SHA-256 hashes are recorded in
[the scene asset manifest](assets/visual-scene-prompts.json). Images are embedded
from local files, without external image requests, and remain separate from the
stationary scientific graphs, text and data.

Five transparent navigation PNGs in `assets/nav-*-v1.png` accompany the native
menu cards. The sidebar's two workspace choices reuse the structure and impurity
icons, with the native radio controls retained. The original 1254 × 1254 PNGs
are preserved byte for byte. The built-in image-generation settings, exact
prompts and hashes are recorded in
[the navigation icon manifest](assets/navigation-prompts.json).

The three-step result-reading guide displays all text from the first frame.
An outline highlights steps 1 → 2 → 3 and settles within five seconds; menu PNGs
pulse once over three seconds. These effects share the motion toggle and
reduced-motion setting. Scientific values, statuses and source data do not change.

Text, cards and navigation labels remain fully visible and stationary from the
first frame. Short border highlights orient the reader without fading the
content. Main-workspace scene effects, the background and NORA greeting settle
within 12 seconds. Desktop hover shadows and keyboard focus outlines provide
local feedback.

Use **화면 움직임 / Interface motion** beside the language control to pause
effects. The browser's `prefers-reduced-motion` setting also disables the owned
animations and transitions. A missing artwork file uses the navy/teal fallback.
PNG captures are static; GIF/MP4 captures demonstrate actual interface motion.

NORA uses the existing blue-glass shield artwork, with its own reserved space
beside the header on desktop and mobile. The transparent PNG character, slow
decorative orbit, gentle greeting and navigation/card border highlights share the
same motion setting. NORA's greeting is decoration; it does not signal model
activity, expert review or an analysis in progress. The guide has a bilingual
caption and an embedded local vector alternative when the PNG is unavailable.

### SAR result graphics

The four existing SAR result tabs use matching local PNG icons and section
headings. Responsive styles target four tab cards on desktop and two columns
on narrow screens, retaining the native tab controls and selection state.

| Result tab | Graphic organization |
| --- | --- |
| 근거의 구성 / Evidence composition | Actual package-record counts, a static composition bar and three category cards; a known empty list remains distinct from an unavailable inventory. |
| 구조·물성 / Structure and properties | Three groups: molecular composition, partition and polarity, and bonds and structural size. Values remain the original descriptors calculated from the assessed graph. |
| 분해·불순물 / Degradation and impurities | Reference structures, individual study records and reaction-hypothesis details retain their sources, conditions and interpretation limits. |
| 검토·내보내기 / Review and export | Separate cards for the evidence-package JSON, narrative TXT and structure-audit JSON; the download payloads are unchanged. |

The composition bar's segment widths use each actual bucket count divided by
the current package's total record count. They do not express risk,
probability, scientific quality or independent-study counts. Original record
wording, source/mechanism details, assay conditions, calculation structure and
review limitations remain available in their supporting tables and expanders.

Four transparent 1254 × 1254 RGBA PNG originals in `assets/result-*-v1.png`
are preserved byte for byte. [The result artwork manifest](assets/result-prompts.json)
records exact generation prompts, source basenames, dimensions and SHA-256
hashes. The local icons are decoration, distinct from bound molecular drawings,
measured data and scientific results.

The selected tab's PNG greets once for 2.6 seconds, the active section's PNG for
2.8 seconds, and empty card-border decoration for three seconds. Scientific
text, values, reported-status colors and the composition bar's widths stay
stationary. **화면 움직임 / Interface motion** and `prefers-reduced-motion` stop
these effects while retaining the PNGs and readable content. This presentation
update does not change scientific calculations, states or JSON/TXT payloads.

## NORA evidence digest

After a current structure assessment, open **NORA 압축 요약 / NORA evidence
digest**. Select a substance to read a narrative beginning **이 성분은… / This
ingredient…**, followed by reported uses, adverse effects/warnings, manufacturing
information and qualified genotoxicity findings. Technical counts, graph-derived
descriptors, linked impurity/reference records and individual studies remain
available in supporting details. Study endpoints, activation conditions, qualifications and
missing information remain separate. Different reported assay results are not
automatically a contradiction or an overall positive/negative verdict. Individual
reported-study badges use red for positive, green for negative, amber for
equivocal and neutral for unknown. They use only the structured reported assay
result, without inferring outcomes from provider prose or SMARTS matches. Reference
graphs and reaction hypotheses do not establish formation or customer-sample
presence. The parent dose is not assigned as impurity exposure.

Two small, graph-bound bilingual reference profiles summarize selected public
US DailyMed labels for oral caffeine and acetaminophen products. They retain the
specific product, route, strength, population, label version/date and checked
sections. These are authored reference-label summaries, not live label queries,
customer-product verification or a comprehensive list of indications. An oral
reference label does not establish applicability to an injectable project. The
caffeine reference concerns an OTC alertness-aid tablet, not neonatal caffeine
citrate. Conditional warnings are not reported as common-event rates.

Other retrieved medical text remains labeled as original source wording. A
PubChem indication/therapeutic-use section can include off-label, combination,
population or dosage-form-specific claims; the story does not turn it into a
product approval or treatment recommendation. Mechanism of action alone is not
an indication. GHS, occupational hazards, animal toxicity and overdose passages
are not automatically a list of ordinary clinical adverse effects. Manufacturing
descriptions do not establish novelty or a customer's actual synthesis route.
Missing evidence stays explicitly unavailable rather than becoming an ordinary
synthesis claim, a negative assay or a low/high genotoxicity-risk estimate.

This is a deterministic structured/extractive digest of available records. It
does not call a generative language model or execute a trained toxicology model.
Displayed summaries are capped; the source ledger, original records, explicit
omission counts and a separate **NORA digest and sources JSON** preserve the
scope needed for expert review. This export does not change the original SAR,
BE or NTR outputs. The dialog belongs to the assessed raw structure, graph,
project, name, dose and dosage form. Changing these inputs hides stale summaries
and clears their active export and consent until the current assessment is
restored or rerun.

Opening the dialog makes no external request. In its optional source section,
select up to three related structures in addition to the parent, review the
displayed SMILES, grant query-specific permission and press **Fetch**. Only those
SMILES are sent to PubChem; project labels, compound display names, doses and
uploaded customer documents are not transmitted. Changing the selected graphs
requires consent again. Lookup results remain in the current session; reopening
the window does not refresh them automatically. A failed refresh replaces the
previous facts with its explicit failure rather than showing them as current.

The added retrieval uses [PubChem PUG-REST](https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest)
for exact stereo/isotope-preserving identity and provider-reported/computed
descriptors, then [PUG-View](https://pubchem.ncbi.nlm.nih.gov/docs/pug-view) for
drug indication, therapeutic uses, drug warnings, manufacturing methods,
pharmacology/biochemistry, toxicity and safety/hazards annotations. A unique
returned CID and graph must match before facts are retained. Ambiguous or
mismatched records are withheld. PubChem annotations retain underlying reference
numbers, source links, retrieval times and available license information;
retrieval does not independently verify the original studies. Per substance,
the current implementation caps requests at nine, candidate CIDs at three,
retained facts at 40 and response bodies at 2 MB. Each substance has a 75-second
cooperative retrieval budget, checked between requests and streamed chunks,
alongside socket connect/read timeouts; it is not a hard wall-clock deadline.
Properties and annotation topics are balanced within the fact cap. Unsupported
value types, omissions, truncation and provider errors are reported explicitly.
No result establishes completeness, a negative toxicology finding or safety.
Earlier v1 source snapshots retain their original three-heading contract and
continue to validate offline. They do not acquire the newly requested clinical
or manufacturing coverage without an explicit refresh.

Additional FDA UNII, NCATS GSRS, DailyMed, NTP, OECD eChemPortal, ECHA CHEM and EMA
portals are labeled **discovery routes — not fetched**. They are fixed links,
without prefilled customer labels, and do not count as loaded evidence. Existing
public pharmacopoeial and curated study records retain their original source
scope; this feature adds no access to licensed monographs or compliance verdict.

The existing blue-shield NORA has a larger greeting, light trails and orbits
inside the dialog. Decoration settles within 14 seconds; summary text is opaque
and stationary from the first frame. The dialog's motion toggle, global motion
toggle and operating-system reduced-motion preference each stop its animation.
The main evidence workspace keeps its quiet background and reading contrast.

## Graphics and motion refresh

Scene PNGs now have a larger, separate illustration panel and three localized
review-topic labels. NORA and the native navigation PNGs are larger. Connected
three-step reading guides use fixed icons, numbers and text with brief halo and
connector accents. Excipient roles, property icons and environmental status
badges have clearer panel hierarchy; the source values and category meanings
are preserved.

Reading-guide decoration settles within five seconds, scene orbit dots within
eight seconds, and role/card accents play once. The interface motion toggle and
reduced-motion preference stop these effects. Navigation, guides and scene art
also adapt to the available content width with the sidebar open, with a compact
layout for 320px screens. See [graphics refresh validation](docs/validation/graphics-motion-refresh.md).

## Developer information and feedback

The sidebar displays the owner-provided public developer details:
**Young Lee**, **Founder in ToxiGuard-Platform Noea**, and
**lyn0109@gmail.com**, with the development repository linked separately.

The feedback section opens the published [TOxiScope Google Form](https://docs.google.com/forms/d/e/1FAIpQLSfAIztzvKVoiubNSWG3VNV7MFKXWZbzfRjXBQ_txq0bUQjtdw/viewform).
Feedback type and details are required; app area, subject and reply email are
optional. Google sign-in is not required, email addresses are not collected
automatically, and response summaries are not shared with respondents. New
response email notifications are enabled for the owning account. The owner
can review responses from the form editor's **Responses** tab.

An email alternative prepares a draft from the category, optional title and
message entered in the app. The user opens and sends it through their email app;
the app does not send mail, claim receipt, attach analysis/project records, or
store feedback on disk. Editing the fields hides the previous prepared link
until a new draft is prepared. Long messages remain complete in the preview
and TXT download, with an empty-body email link for manual pasting. Drafts
are session-only; download or send them before closing the session.

See [Google Form feedback validation](docs/validation/google-form-feedback.md)
and the earlier [email draft validation](docs/validation/sidebar-support.md).

## Streamlit Cloud Deployment

Use these settings when creating the app on Streamlit Community Cloud:

- Repository: `lyn0109-Toxi/ToxiScope`
- Branch: `main`
- Main file path: `streamlit_app.py`
- Python dependencies: `requirements.txt`

The cloud entry point executes `toxiscope_app.py`, so the local app and deployed
app use the same ToxiScope runtime.

Run the canonical `streamlit_app.py` entry point. Before loading the UI, its
freshly executed `runtime_bootstrap.py` repairs cached callable modules left by
a warm deployment and checks the assessment API. This prevents a new caller
passing `dosage_form` to an older cached builder. Normal reruns retain unchanged
modules; source-byte hashes refresh changed workflow modules and their loaded
importers. Refreshed modules compile from the captured source bytes rather than
timestamp-based bytecode. Assessment exceptions are not retried and context
arguments are not silently omitted.

BE and NTR session-model modules retain their class identities and existing
session data. Changes to those model modules require an application-server
restart; the guard does not silently mix model versions or migrate user evidence.
The guard serializes entry execution with a process-local lock so refresh cannot
race another entry.

## Visual evidence workbench

The interface follows problem definition → data quality → comparison → scenario
→ review. **구조 신호** shows the assessed molecule and actual SMARTS match counts;
**불순물 검색** discovers loaded parent/impurity references without a prior SAR run;
**부형제 검토** browses source-linked excipient summaries and project review notes;
**용출 비교** separates entered mean/SD curves and percentage-point differences
from computed normal-model simulation percentiles. **프로젝트 요약** combines
only results linked to the active project and compound. In **근거 검토**, NTR
charts count recorded coverage states, review items, assertion kinds, and source
classifications. Counts are not risk, severity, scientific validity, or source
independence scores. Long source records, methods, limitations, and exports
remain available in expandable details. The five-step strip describes the
analysis flow, not completed or validated stages.
Molecular views use RDKit's standard SVG depiction with the canonical atom order
used by screening highlights. Rendering failures are reported explicitly.

The result view places the molecular diagram first, with native enlargement,
optional canonical atom indices (starting at zero), and an SVG download. The
assessment name, project and dose remain visible in a compact snapshot bar;
editing controls are available in **구조 입력·다시 분석**. Structure processing
details and original records remain available below the diagram.

### Molecular processing checks

`core/structure.py` applies `strict-smiles.v1` to standard SMILES. It rejects
trailing names, internal whitespace, CX metadata, undefined/query atoms and
unsupported bond extensions rather than silently discarding them. Outer
whitespace is permitted. All fragments, charges, explicit hydrogen atoms,
isotope and atom-map labels are retained. No salt stripping, neutralization or
unspecified stereochemical assignment is performed. Stereo annotations that
cannot be retained are rejected for review. Valence/aromaticity sanitization
and a canonical isomeric-SMILES roundtrip check the supported graph. These are
technical processing checks, not confirmation of substance identity, name-to-
structure agreement, chemical stability, toxicity or regulatory suitability.

Each assessment records the exact input's SHA-256, parser policy, RDKit version,
canonical graph fingerprint, fragments and processing findings. Graph
fingerprints and canonical indices depend on the recorded RDKit processing
environment; a hash is an integrity reference, not proof of authenticity.
Unspecified stereo and disconnected fragments remain explicit review items.

Before showing alert counts or atom overlays, the app freshly executes only the
SMARTS stored with that assessment and checks the canonical graph, rule
fingerprints and both recorded atom maps. This is a same-method consistency
check, not an independent QSAR or performance validation. Missing, partial or
inconsistent snapshots withhold overlays and require reassessment. Each
degradation product uses its own assessment context; technical processing does
not confirm that the product forms. Prior SAR packages without this parser-policy
record are removed from the active view for reassessment while NTR sources and
independent dissolution work are retained.

The structure-review JSON includes fresh processing and atom-consistency
reports alongside the assessed project/name/dose context. Evidence JSON retains
the source assessment and adds this review; TXT and JSON narratives report a
fresh consistency status. When a regenerated narrative differs, JSON also
retains `stored_narrative` for traceability. These exports do not turn local
historical records into independently verified experimental evidence.

### Structure search and descriptive annotations

The input area separates **구조 검색** and **SMILES 직접 입력** into native tabs.
The structure search accepts names/aliases (including CAS-like name queries),
PubChem CIDs, and SMILES. A local catalogue contains 36 illustrative structure
leads, alongside existing unverified local library entries. Names and aliases
are search aids, not verified reference-standard identities. Search results are
candidates: the user must explicitly select a structure before analysis. No
candidate is automatically applied based on name similarity. Direct SMILES
processing and local search make no external request. Query-specific permission
is required before sending that query to PubChem; changing its text or type
requires a new permission selection. The app does not silently use another
provider on a PubChem failure.

The public `core.identity.search_compounds` API retains actual lookup attempts,
candidate IDs, provider CIDs/URLs, timestamps, raw provider SMILES, strict
processing records and ambiguity. Results are bounded and truncation is
explicit. Modern PubChem `SMILES` is preferred; a connectivity-only response is
labelled as lacking supplied stereo/isotope layers. Failed or rejected records
remain visible in the lookup report. The legacy `get_smiles_from_name` wrapper
refuses ambiguous, truncated or incomplete provider resolution. See the
[PubChem PUG REST documentation](https://pubchem.ncbi.nlm.nih.gov/pcfe/docs/markdown/pug-rest.md)
for the external service's fields; this does not validate the app or confirm a
customer material's identity.

An assessed structure retains its selected candidate or manual-input origin,
bound to the exact assessment input hash, canonical graph, project and display
name. Changing those inputs detaches active lookup attribution; the labelled
assessment snapshot retains its original source record. Source records and
raw-provider/canonical graph consistency accompany the review JSON. These are
selection/processing provenance, not proof of purity, substance identity,
authenticity or toxicology. Name-based pharmacopeia/impurity reference leads
remain separate from the structural input's origin.

**작용기** switches the diagram to a separate teal descriptive layer. The
23 implemented SMARTS definitions (`functional-groups.smarts.v2`) describe
limited motifs such as phenol, amide, ester, carboxylate and nitrile. Their exact
queries, exclusions, version, definition fingerprint and canonical atom indices
are inspectable. Counts enumerate unique returned atom sets per definition;
different definitions can overlap, so counts must not be added as a number of
independent groups or risks. Some queries deliberately highlight a carbonyl or
sulfonyl centre, as explained in their definitions. Aromatic-N-adjacent carbonyl
is a narrowly defined motif, not a universal amide nomenclature classifier.

Functional-group records are freshly calculated on the displayed graph. No
tautomer conversion, salt stripping or stereochemical inference is performed.
Missing/failed definitions remain unknown. A completed zero means only that no
implemented pattern matched, not that the molecule lacks functional groups.
Descriptive selection changes the diagram and its SVG metadata without changing
SAR alerts, toxicology conclusions, NTR observations or dissolution results.
Review JSON records both the descriptive report and selected display layer;
SVG downloads identify descriptive annotations explicitly. The SMARTS
definitions are an internal descriptive inventory, not an externally validated
chemical nomenclature or toxicology model.

The SAR view records the rules actually executed with that result, including
their SMARTS, fingerprint, status, matches and canonical atom mapping. Missing
or failed execution remains unknown. Descriptive aromatic-ring, amide and OH
counts are separate from alerts. Record cards distinguish generated screen logs
from unverified local records; neither becomes independent experimental evidence.
Project, compound, structure and dose edits retain a labelled snapshot and exclude
stale structural context from NTR and project summaries until reassessment.

Generic concentration references use `ttc-mass-fraction.v2`:
`ppm = intake_ug_per_day * 1000 / drug_dose_mg_per_day`. For example, an assumed
10 µg/day reference and entered 500 mg/day correspond to 20 µg/g (20 ppm), not
0.02 ppm. The existing intake table and approximate day cutoffs remain unchanged;
its [ICH M7(R2) section 7.3, Table 2](https://www.fda.gov/media/170461/download)
context does not establish substance-specific applicability. Dose, duration,
units, formula and version accompany the output. A reference is not a measured
impurity level, product specification, dosing recommendation or established
acceptable intake for the submitted compound. Old unversioned ppm outputs must
be recalculated; the UI removes stale SAR packages while retaining NTR evidence
and independent dissolution work. Text exports also suppress legacy or
inconsistent concentration values. Nonpositive, nonfinite or malformed doses
yield no ppm value; a duration must be a positive integer number of dosing days.

## Local Run

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Software regression checks

```bash
pip install -r requirements-dev.txt
bash scripts/validate.sh
```

Set `PYTHON` to a virtual environment's Python executable when needed. The suite
includes headless Streamlit interaction tests for SAR, BE, and NTR. These are
software regression checks, not scientific validation or regulatory acceptance.

## Core Modules

- `core/regulatory.py`: compatibility API for app and tests
- `core/qsar.py`: expanded SMARTS alert/context screening and input-bound optional-model attachment; final ICH M7 class remains unassigned
- `core/qsar_vega.py`: SHA/version-pinned local VEGA Ames statistical read-across kNN adapter with explicit execution state and applicability
- `core/structural_alerts.py`: versioned hand-authored alert/precursor catalogue and source-scoped limitations
- `core/nitrosamine.py`: graph-bound N-nitroso/precursor context and high-potency generic-TTC guard; no automated CPCA or acceptable intake
- `core/evidence.py`: evidence objects and source traceability
- `core/compendial.py`: unverified legacy impurity-reference leads with exact name and technical graph binding
- `core/pharmacopoeia.py`: scoped USP/Ph. Eur./BP/KP public-source review, with unknown coverage and no compliance determination
- `core/impurities.py`: source-scoped impurity/reference list with separate candidate structures, assay summaries and SMARTS results
- `core/genotoxicity.py`: exact-graph lookup of curated public assay summaries, without an overall safety or ICH M7 verdict
- `core/degradation.py`: predicted degradation product assessment
- `core/harness.py`: software workflow checks and worker-report style manifest
- `core/reporting.py`: draft narrative generation with screening limitations
- `core/bioequivalence.py`: descriptive dissolution f2 comparison and parametric simulation; clinical BE and regulatory acceptance are not established

## Excipient reference review

Open **분석 보기 → 부형제 검토 / Excipient review** without first running a
structure assessment. Search Korean/English names and aliases, filter by
function, inspect source pages and compare up to four materials. The initial
catalogue contains 15 selected oral-tablet excipients summarized from Mark
Gibson's *Pharmaceutical Preformulation and Formulation*, second edition (2009).
Each entry retains its chapter/table, printed page and PDF page. It is a limited
historical reference set, not a current monograph or safety database. Numerical
use-level limits and automatic compatibility/safety decisions are not provided.

The catalogue now contains **100 materials**: 15 historical book entries and
85 additional externally sourced entries. The expansion covers fillers,
sugars, buffers, solvents, preservatives, antioxidants, coating polymers,
surfactants, stabilizers and lipid vehicles. New entries cite their actual
manufacturer, official-monograph or database documents; they do not inherit
Gibson book-page references. The uploaded-book match applies only to the
historical subset, and this scope is retained in review exports.

Every entry has a separate, source-linked material profile covering
physicochemical properties, molecular formulas and form/grade-specific molecular
weights, 2D chemical representations, environmental effects, incompatibilities
and storage. Each value retains its measurement conditions and manufacturer or
reference scope. Environmental review distinguishes reported sensitivity,
conditional effects and missing evidence for moisture, heat, light, oxidation,
pH and processing. Comparisons preserve these qualifiers and primary links.

The review opens with a structure/identity panel, six icon-based environmental
tiles and property cards. Comparison uses a categorical matrix and cards for
the selected factor or molecular-weight forms. Complete conditions, handling
notes and primary links remain available in expandable details and full tables.
Interface labels and material names follow the selected language; source titles,
chemical notation and user-entered notes retain their original content. See the
[visual and language validation](docs/validation/excipient-visual-review.md).

Hydrates, anhydrous reference species, commercial mixtures and polymer grades
remain distinct. Whole-polymer mass is not inferred from a repeat-unit or
backbone-fragment mass. Polymer diagrams are explicitly labelled parent-backbone
fragments or repeat-unit schematics, with omitted substitutions, branches and
crosslinks disclosed. Selecting a reference form does not verify the identity
of the actual material. The JSON export includes profile fingerprints, sources
and the selected reference view. See
[material-profile validation](docs/validation/excipient-material-profiles.md).
The subsequent [catalogue expansion](docs/validation/excipient-catalogue-expansion.md)
has its own data audit and regression record.

The original book is not distributed with the app. An authorized user may
connect a PDF up to 10 MB for server-side text extraction and page search. An
exact SHA-256 and page-count match is required to attach catalogue citations to
the uploaded file. Other PDFs remain independently searchable with their own
PDF page numbers; their contents do not become verified catalogue facts. OCR is
not implemented, and table extraction does not preserve the original layout.

API, route, dosage form, grade/supplier, review actions and notes are scoped to
the active project and selected excipient. They survive view, language and
record changes within the session. Download the selected review and source
metadata as JSON before ending the session. Exported checks are user-authored
review records, not validation or approval; comparison candidates do not inherit
the selected material's review. Full uploaded PDF text is excluded from exports.
If a material profile changes, earlier checklist marks are cleared while notes
and source-version change history are retained. Existing marks with an unknown
reference version also require renewed review.

FDA IID and its FAQ are available as explicit external links. Current IID data
are not automatically loaded. Review route and dosage form together, and keep
maximum potency separate from maximum daily exposure; neither is presented as
an allowable dose. No source file or search query is sent to an external service
by this feature.

## Standalone impurity and genotoxicity search

Choose **불순물 검색 / Impurity search** in the analysis-view selector. Enter a
parent compound, impurity name, CAS identifier or original source designation
and press **불순물 자료 검색 / Search impurity evidence**. Examples include
`카페인`, `acetaminophen`, `4-aminophenol` and `123-30-8`. Switch to SMILES mode
for exact supported reference-graph matching, such as `Nc1ccc(O)cc1`.
No prior structural screening or automatic change to a selected molecule is
required. Search does not replace SAR, dissolution or NTR inputs/results.

The local catalogue covers the four public-source parents
acetaminophen/paracetamol, aspirin, telmisartan and caffeine, plus the existing
unverified atorvastatin, rosuvastatin and brivaracetam library profiles. Names,
aliases, CAS text, source designations and loaded study metadata are discovery
aids. The original reference/candidate/unknown distinctions and assay
conditions remain intact. Exact SMILES matching preserves salts, isotopes and
specified stereochemistry; it does not perform substructure or similarity
search or infer a structure from an unresolved impurity letter.

The selected parent inventory displays impurity names, available 2D reference
structures, source links and individually qualified genotoxicity study
summaries. Missing structures/studies remain unknown or not loaded. Existing
SMARTS records stay separate from reported experimental results. No search
result establishes customer-sample occurrence, formation, exposure, a negative
overall genotoxicity result, safety, an ICH M7 class or an acceptable intake.

`core.impurity_search.search_impurity_evidence` returns
`impurity-evidence-search.v1`: complete source inventories plus explicit
matched-row identifiers. `matched_inventory` makes a detached filtered view
and retains the source inventory fingerprint. Local search is offline and has
no automatic external lookup. Search state, selected parent and result filters
are isolated from SAR and by project. Editing the query/type or changing the
project removes previous results, downloads and prior external consent.

For optional online discovery, explicitly allow the current text query to be
sent to PubMed, then press the same search button. The bounded public
[NCBI ESearch/ESummary API](https://www.ncbi.nlm.nih.gov/books/NBK25499/)
returns at most five unreviewed bibliographic candidates (title, journal,
publication date, PMID and source link). Only this explicitly consented call
transmits the query. Queries in SMILES mode are not sent to PubMed. No paid API, AI extraction,
abstract or full study retrieval is used. Network/HTTP errors, incomplete
metadata and true zero hits are distinguished while local results remain
available. PubMed network access must be allowed in the runtime; live service
availability is not established by the mocked regression checks.

The client returns `impurity-literature-search.v1`; its candidates and lookup
status have a separate JSON download and are never merged into verified
customer observations or the local experimental-study inventory. Opening the
additional external search links sends the query to that site; the links are
not automatically retrieved findings. Empty local/PubMed results are not proof
of impurity absence, missing research or negative genotoxicity.

## Pharmacopoeial impurity references

The **분해·불순물** tab starts with a searchable list of names, structure
drawings, source designations, identity scope and genotoxicity evidence. Source
details retain separate USP–NF, Ph. Eur. (EP), BP and KP cards, book filters and
JSON exports. A small offline inventory currently contains **18 checked public
records** for acetaminophen/paracetamol, aspirin, telmisartan and caffeine:
eight USP previews, six EDQM CRS records and four BP
analytical-example/reference-standard records. These are source records, not
counts of independent impurities, detected compounds or mandatory tests. Other
compounds retain official discovery links and an explicit not-loaded state.
Customer names/structures are not automatically sent to external services.

The comparison view uses responsive structure cards with consistent image
sizes and visible candidate/unknown labels. Qualified assay summaries appear
beside their reported outcomes, with the full source tables and metadata in
expandable details. Rose, teal and amber distinguish reported positive,
negative and equivocal assay outcomes, alongside symbols, text and a legend.
These are individual study outcomes, not overall safety or toxicity ranks.
Selecting a card's numbered detail does not change the
parent assessment or assign an impurity exposure.

The inventory is versioned `public-compendial-sources.v2`. The initial 16
records were checked on 2026-12-03 UTC; the two caffeine records were added
on 2026-12-04 UTC. Each record retains its own check date. It is not a live,
complete or licensed pharmacopoeia database.
Full monographs, current effective editions, appendices, numerical acceptance
limits and product-specific applicability have not been verified. Citation
years, BP example versions and standard-leaflet versions remain distinct from
effective monograph editions. API, tablet and other dosage-form contexts stay
separate. Standard availability, example peaks and impurity letters do not
establish customer-sample detection, actual degradation or cross-pharmacopoeia
equivalence.

For example, the public [USP chapter 227 preview](https://doi.usp.org/USPNF/USPNF_M8006_02_01.html)
supports a hydrolysis-related 4-aminophenol context for acetaminophen-containing
products. Other USP preview purchase lists establish only their displayed
standard associations. The telmisartan API preview lists Related Compound B;
the tablet preview lists A. BP's lettered example peaks and EDQM's J/K records
are not automatically mapped to chemical identities or to USP letters. Optional
4-aminophenol/salicylic-acid reference drawings are separate name-linked PubChem
graphs, not verification of a pharmacopoeial standard or customer material.

The caffeine USP preview lists Related Compounds C, D and F and Theophylline
RS; the EDQM suitability material has no individual component structures in
the loaded public record. Seven USP lettered entries across acetaminophen and
caffeine have separately labelled name/CAS candidates from official search-index
metadata and PubChem reference graphs. Full standard pages and certificates of
analysis were not reviewed. Those candidates do not resolve the original
letter-only source records or establish standard/sample identity. Unresolved
letters, peak mixtures and suitability materials retain an unknown structure.

The source-linked genotoxicity snapshot contains **16 assay summaries for three
named reference chemicals**: 4-aminophenol, salicylic acid and theophylline. The
sources are NIHS/MHLW, European Commission SCCS opinions and NTP TR473. Each
summary retains the test article, assay, activation, reported conditions,
qualified result, source locator and study grouping. Missing conditions stay
unknown. These authority summaries were reviewed; the underlying original
study reports were not independently reviewed. A positive or negative assay
does not assign an overall genotoxicity conclusion, safety, ICH M7 class or
acceptable intake. Differing endpoints and shared source groups are not votes
or independent replications. Data not loaded is not a negative result.

Literature attaches only to an exact supported reference graph, with chemical
ID and CAS checks in the view. Salts, isotopes, stereochemistry and positional
isomers are not normalized away to borrow evidence. Each row's limited SMARTS
screen remains separate from reported assays; the parent drug dose and TTC
calculation are not copied into an impurity exposure. A specifically identified
legacy brominated-name/non-brominated-graph conflict is quarantined while its
raw record remains available for audit. JSON and draft TXT exports preserve
source scope, candidate status and study qualifications. The inventory is not
a complete impurity identification or experimental formation assessment.

For KP, the [official MFDS notice](https://mfds.go.kr/brd/m_211/view.do?seq=14975)
and annex distribution route were checked. The compound-specific annex text
could not be read, so monograph presence, impurity names and limits remain
unknown. The notice is authority metadata and never counts as compound-specific
coverage. Missing loaded records do not mean a compound is absent from a
pharmacopoeia or that an impurity is absent.

Source discovery requires a supported exact parent graph/name binding. A
conflicting name and structure withholds compound-bound records; name-only
leads remain separately labelled. Exact graph recognition supports source
discovery only, not material identity or regulatory applicability. The original
source package remains unchanged when users filter books or descriptive layers;
fresh review metadata is added to JSON/TXT exports with scope and URLs.

Legacy local/vendor reference claims and reaction-rule hypotheses remain
separate from official public records. Legacy source/class assertions are
preserved as unverified data; reaction priorities are retained as uncalibrated
historical labels, not toxicity determinations. Reaction formation/chemical
validity is not externally validated. Impurity/degradation harness gates require
review, and their counts are software outputs rather than confirmed coverage.
Old source packages without the current schema are archived within the session
and excluded from active SAR views pending reassessment; NTR documents and
independent dissolution work are retained. Session archives are not persistent
storage.

## Dissolution profile comparison

The BE workspace provides a descriptive f2 calculation and an assumption-based
parametric simulation from supplied dissolution summary statistics. A high f2,
low variation, or simulation percentile does not establish clinical
bioequivalence, biowaiver eligibility, or regulatory acceptance. FDA/ICH links
are background references; they do not validate this implementation or any
product-specific use. The strategy dashboard keeps the result under review.

Inputs must include the required time, reference/test mean percentage, SD, and
sample-size columns with finite numeric values. Times must be unique and
strictly positive; their ordering is normalized without removing points. Mean
percentages must lie between 0 and 100, SDs must be nonnegative, and sample sizes
must be integers of at least two, constant within each arm. Reference and test
arms may have different sample sizes. Missing or invalid values are rejected
rather than imputed or silently removed. Values above 100, including analytical
recoveries, are outside this model's supported input range and are not clamped.
The calculation requires at least three time points. Sample sizes below 12
produce an applicability warning. These software checks do not establish that
a study design meets product-specific regulatory requirements.

The simulation draws each sample mean from a normal distribution with the
entered mean and standard error SD/sqrt(n). It does not resample observed units
and is not an empirical bootstrap. Reference/test arms and sampling times are
assumed independent. Longitudinal within-unit correlations cannot be recovered
from summary data, and simulated values are not clipped to 0–100. Percentiles
describe this assumed simulation distribution; they are not calibrated
confidence intervals, BE probabilities, or probabilities of regulatory success.

Results use schema `dissolution-f2-simulation.v2` and retain assumptions,
limitations, the fixed seed, backend, and software versions for review. A
repeated calculation with the same inputs and backend is reproducible within
the recorded software environment. Python and R use different random streams,
so the same seed does not make their draws identical. Selecting R requires a
successful R execution; an R failure is reported without silently switching to
Python. Use the result's `to_dict()` method for export; it excludes legacy
CI/bootstrap/probability/FDA attribute aliases. Clinical BE remains unestablished
in exported results.

The CV display uses a labeled legacy heuristic of 20% at the first retained
point and 10% at later points. It is a variability flag, not a universal
FDA/EMA acceptance policy. Review the applicable guidance and product-specific
requirements separately. Background sources include the
[FDA dissolution guidance](https://www.fda.gov/regulatory-information/search-fda-guidance-documents/dissolution-testing-immediate-release-solid-oral-dosage-forms)
and the [EMA investigation of bioequivalence guideline, revision 1](https://www.ema.europa.eu/en/documents/scientific-guideline/guideline-investigation-bioequivalence-rev1_en.pdf).

SD inputs are sample standard deviations in percentage points; they are not
standard errors or CV values. The summary-normal simulation does not implement
the individual-observation/Expected-f2 bootstrap discussed in the
[EMA comparative-dissolution Q&A](https://www.ema.europa.eu/en/scientific-guidelines/clinical-pharmacology-pharmacokinetics-questions-answers)
(sections 3.11 and 3.13 on the reviewed page). No EMA compliance claim is made.

## Excipient formulation roles

Excipient detail starts with an illustrated role panel, the original purpose
summary and separate dosage-form context cards, before molecular properties.
Binder, disintegrant, filler, lubricant and other labels come from each material's
record. Candidate wording, composite functions and grade restrictions remain
visible. The drawings are conceptual role illustrations, not molecular
structures or measured process results.

Selecting two to five excipients adds a role matrix above the property charts.
Each exact English source function retains its own row, even when Korean labels
coincide. Recorded, not-recorded and unavailable entries have different symbols.
Dosage forms remain independent material-level context; a role-to-form
relationship is not inferred. Role-item references are presented as linked
reference metadata, without upgrading the linked documents into verified
functional evidence. See [role graphic validation](docs/validation/excipient-role-graphics.md).

## Property and impurity comparison charts

The **Structure and properties** result tab compares the assessed parent graph
with selected impurity reference or candidate graphs. Select one property to
compare original values on a shared unit axis. Molecular weight, cLogP and TPSA
have separate views; no normalized composite or toxicity score is calculated.
The chart uses the last assessment snapshot, including when a pending input edit
requires reassessment. Missing or technically misbound graphs have no calculated
zero and remain outside the numeric comparison.

The **Degradation and impurities** tab adds a matrix of the currently filtered
records and a chart of individual source-linked assay reports. Each assay keeps
its endpoint, conditions, reporter qualification and source; results are not
pooled into an overall toxicity result. The original inventory and assay tables
remain available for checking the displayed data.

The **Excipient review** comparison includes an environmental-factor matrix and
condition-specific numeric views. Environmental statuses are nominal categories.
Molecular-weight definitions, measured-property units and stated conditions
control which numeric values can share a view. Missing, qualitative or
incomparable claims retain their explanation and sources rather than acquiring
an estimated number. Comparison controls are separate from the selected
excipient's project checklist, notes and review export.

Native chart controls provide PNG download and source-data inspection. On narrow
screens, long source-detail tooltips stay inside the viewport and can scroll.
See [comparison validation](docs/validation/comparison-charts.md) for scope and
recorded checks.

## NTR evidence workspace

Select **근거 검토** (Toxicity Evidence Review) in the sidebar. Upload permitted documents,
classify their source, and review the proposed assertions. The project review
report lists possible disagreements, differences in study scope, source issues,
and gaps in source-linked intake coverage for expert review. It does not decide
which result is correct, establish toxicity, or validate a method.

Assertions retain their original extracted value, proposed or revised value,
review status and note, document ID and hash, location, and source excerpt.
Evidence kind separates observations, predictions, and context. Comparison
scope records the subject, endpoint, system, exposure, timepoint, and study ID;
missing scope remains uncertain, and differences in explicit scope are not
confirmed contradictions. Proposed and rejected assertions remain visible in
the review record. Only reviewed assertions linked to classified customer
evidence count as reviewed source coverage. External references and unclassified
documents do not become reviewed customer evidence through approval alone.

Predictions and structural screens remain separate from observed NAM results.
Manual and default assessment inputs are unverified and do not establish
source-linked coverage. Missing evidence means unknown or unreviewed evidence;
it does not mean a negative result or absence of toxicity. No endpoint-specific
scientific adjudication has been validated.

Processing occurs on the app server, with no external AI calls; this is not
browser-local processing. Exports include source text and review metadata, so
treat them as confidential. Session state is not a persistent project store.

Downloads include the review report even when optional legacy evaluation is
blocked. Different project/compound workspaces remain separate within the session;
unmatched legacy-session evidence is preserved separately until its project
binding can be reviewed. Pairwise comparison is bounded and explicitly reports
when further claims require manual inspection. Enabled-stream intake prompts are
internal review aids, not a validated or mandatory regulatory checklist.

This is a fixed-rule research prototype focused on early hepatotoxicity. Other
endpoints are unevaluable (R0). R0–R5 are uncalibrated evidence-role labels, not
safety predictions or regulatory acceptance. Name lookup is local by default;
PubChem requests require query-specific opt-in.
