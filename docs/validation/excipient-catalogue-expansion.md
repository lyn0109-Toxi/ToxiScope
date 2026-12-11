# Excipient catalogue expansion

Date: 2026-12-11. This extension adds excipients beyond the original 15-material
set. The accompanying `excipient-expansion-data-audit.json` records the final
inventory, property counts, source counts, structure coverage and profile
fingerprints. `excipient-expansion-validation-summary.json` records the selected
regression run separately from earlier validation reports.

The final inventory contains **100 materials: 15 historical entries and 85
additional external-source entries**, with 480 physicochemical property rows,
600 environmental-factor entries, 127 reference forms/grades and 254 unique
source URLs. Of 127 form/grade views, 117 have available chemical graphs; the
remaining ten retain composition/structure descriptions.

## Data coverage and review

The catalogue covers additional fillers and sugars, buffering salts, solvents,
preservatives, antioxidants, chelators, coating and matrix polymers,
surfactants, hydrocolloids, cyclodextrins, mineral excipients and lipid vehicles.
Each entry retains bilingual names, aliases, functions, formulation context,
molecular identity, at least four physicochemical properties, all six
environmental factors, handling/storage information and supporting sources.
Values and statements retain their material grade, concentration, temperature,
analytical method or other stated scope. Missing evidence remains explicit.

Sources include manufacturer technical information and SDS, WHO monographs and
ICSC, JECFA, PubChem annotations and other identified public references. Archived
or reagent-grade references are labelled accordingly; they are not presented
as current pharmaceutical-grade specifications. Source access dates identify
the curation snapshot. The app does not retrieve current regulatory or supplier
data automatically.

Independent targeted review checks selected claims against original documents.
Chemical-graph checks verify parseability and agreement between stated reference
masses and graph formula-unit masses. These checks are distinct from exhaustive
scientific verification of every supplier grade and condition.

## Source and structure boundaries

New entries have `reference_basis: external_material_sources` and their own
source links. They never acquire invented Gibson book pages. Historical book
records retain their original print/PDF citations. A matching uploaded book
establishes the identity of that book file only; `source_scope` lists which
exported records actually carry book references. The PDF page picker is absent
for an external-only record, while independent PDF search remains available.

Commercial mixtures retain unspecified whole-material molecular weight; pure
reference species and homologues are separate selectable forms. Polymer
average/range values retain their grade and statistical basis. Diagrams are
explicitly scoped as reference species, representative components, repeat
schematics, backbone fragments or composition descriptions. An unmapped polymer
cannot silently receive the legacy PEG diagram. Materials without an adequate
validated 2D graph retain a structure/composition explanation.

Chlorobutanol hemihydrate uses two chemical formula units in its integer graph.
The diagram caption and JSON retain `graph_formula_units: 2`; the displayed
molar mass remains per formula unit. Selecting any reference form is still
exported with `material_identity_verified: false`.

When a material fingerprint changes, prior checklist marks are cleared, notes
are preserved and the previous/current fingerprints and prior marks are saved
in `source_change_history`. Existing marks without a known reference version
are also cleared. A targeted independent AppTest reproduced the stale-check
problem before this fix and confirmed that it no longer carries old marks onto
revised source data.

## Validation scope

The selected regression checks include every material's schema and source
references, available graphs and mass consistency, historical/external source
separation, bilingual search, comparison qualifiers, export provenance and
source-PDF controls. A Streamlit AppTest opens each added record and checks that
its export points to its own material profile. Existing project, language,
runtime-reload and adjacent impurity-search regressions are included in the
final selected run. Counts and results are recorded in the accompanying JSON.

Final results comprise **176 unique passing cases**, using the latest result
per case across the selected regression run and the final data rerun. The
selected run completed with 174 passes and one incorrect test assertion: it
compared the unsubstituted cyclodextrin fragment with a substituted grade's
average mass. The assertion was restricted to exact reference-species graphs,
a dedicated substituted-cyclodextrin scope regression was added, and all 123
data tests passed on rerun. All other selected tests, including the 85-record
UI sweep, passed. The machine summary preserves both raw run results.

Independent source review corrected CA-398-10 NF/EP's Mn measurement solvent
to THF, retaining its separate grade and Mn basis. Direct access to some
manufacturer PDFs was restricted; identified official search-index text or
manufacturer-document mirrors supplied the stated cross-checks. Python
compilation and `git diff --check` also passed.

This is application/data-integrity validation. It does not certify the
identity, purity, compatibility, safety, allowed exposure, shelf life or
regulatory acceptability of an actual excipient lot or formulation. Thermal
phase transitions, intended pH-dependent dissolution and coupled processing
effects are distinguished from chemical degradation or independently measured
mechanical-stress sensitivity. Supplier CoA, actual grade/route and formulation
studies remain outside these software checks.
