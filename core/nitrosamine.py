"""Graph-bound N-nitroso context; not CPCA, formation or acceptable intakes."""
from __future__ import annotations

from copy import deepcopy
from .structure import canonical_molecule_from_smiles
from .structural_alerts import PRECURSOR_CONTEXT_RULES

NITROSAMINE_REVIEW_VERSION = "n-nitroso-context.v1"
NITROSAMINE_SOURCES = [
    "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/control-nitrosamine-impurities-human-drugs",
    "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits",
    "https://www.fda.gov/media/170461/download",
]
_LIMITATIONS = [
    "Selected graph cues only; unrecognized structures do not establish absence of nitrosation routes or all high-potency cohorts.",
    "Amine/nitrite precursor sites are process-review context, not mutagenicity alerts or evidence that a nitrosamine forms.",
    "Alpha-carbon hydrogen counts describe the preserved input graph, including attached isotope-labelled hydrogen; they do not establish metabolic activation or potency.",
    "No automated CPCA potency category, acceptable intake, formation rate, exposure or final ICH M7 class is assigned.",
    "A general bacterial-mutagenicity model is not an enhanced Ames assay or a validated nitrosamine-potency model.",
]
_PRECURSOR_KINDS = {"Secondary Amine Precursor": "secondary_amine", "Tertiary Amine Precursor": "tertiary_amine", "Nitrite / Nitrous Acid Context": "nitrite"}


def review_nitrosamine_context(smiles):
    mol, audit = canonical_molecule_from_smiles(smiles)
    result = {
        "schema": "nitrosamine-graph-review.v1", "version": NITROSAMINE_REVIEW_VERSION,
        "input_binding": {"canonical_smiles": audit.get("canonical_smiles"), "graph_fingerprint": audit.get("graph_fingerprint")},
        "status": "not_performed", "n_nitroso_sites": [], "precursor_sites": [],
        "alkyl_azoxy_sites": [], "cohort_contexts": [], "generic_ttc_withheld": False,
        "generic_ttc_applicability": "Not established", "automated_cpca_performed": False,
        "acceptable_intake": None, "formation_established": False,
        "source_urls": list(NITROSAMINE_SOURCES), "limitations": list(_LIMITATIONS),
    }
    if mol is None:
        result["structure_errors"] = list(audit.get("errors", []))
        return result
    from rdkit import Chem
    queries = ["[#7]-[N;D2;+0]=[#8]", "[N+]=[N;D2;+0]-[O-]", "[C;X4]-N=[N+]([O-])", "[C;X4]-[N+]([O-])=N"]
    queries.extend(rule["smarts"] for rule in PRECURSOR_CONTEXT_RULES.values())
    try:
        compiled = {smarts: Chem.MolFromSmarts(smarts) for smarts in queries}
        if any(query is None for query in compiled.values()):
            raise ValueError("Context query unavailable")
    except Exception:
        result.update(generic_ttc_withheld=True,
                      generic_ttc_applicability="Withheld: high-potency context review unavailable; applicability not established",
                      execution_errors=["Context SMARTS compilation was unavailable; no complete no-site finding is established."])
        return result
    seen = set()
    for representation, smarts in (("N-N=O", "[#7]-[N;D2;+0]=[#8]"), ("charge-separated", "[N+]=[N;D2;+0]-[O-]")):
        for match in mol.GetSubstructMatches(compiled[smarts]):
            amine_index, nitroso_index, oxygen_index = match
            if match in seen:
                continue
            seen.add(match)
            carbons = [a for a in mol.GetAtomWithIdx(amine_index).GetNeighbors() if a.GetAtomicNum() == 6]
            alpha, amide = [], False
            for atom in sorted(carbons, key=lambda a: a.GetIdx()):
                carbonyl = any(b.GetBondType() == Chem.BondType.DOUBLE and b.GetOtherAtom(atom).GetAtomicNum() == 8 for b in atom.GetBonds())
                amide = amide or carbonyl
                alpha.append({"atom_index": atom.GetIdx(), "hydrogen_count": atom.GetTotalNumHs(includeNeighbors=True),
                              "is_aromatic": atom.GetIsAromatic(), "is_sp3": atom.GetHybridization() == Chem.HybridizationType.SP3,
                              "carbonyl_carbon": carbonyl,
                              "isotopic_hydrogen_present": any(n.GetAtomicNum() == 1 and n.GetIsotope() for n in atom.GetNeighbors())})
            context = "nitrosamide_like" if amide else "nitrosamine_like" if len(carbons) == 2 else "other_n_nitroso"
            result["n_nitroso_sites"].append({
                "amine_n_index": amine_index, "nitroso_n_index": nitroso_index, "oxygen_index": oxygen_index,
                "matched_atoms": list(match), "representation": representation, "context": context,
                "alpha_carbons": alpha, "alpha_hydrogen_counts": sorted(r["hydrogen_count"] for r in alpha),
                "isotope_labelled_graph": any(a.GetIsotope() for a in mol.GetAtoms()), "cpca_assignment": None,
            })
    precursor_seen = set()
    for name, rule in PRECURSOR_CONTEXT_RULES.items():
        context_kind = _PRECURSOR_KINDS[name]
        for match in mol.GetSubstructMatches(compiled[rule["smarts"]]):
            key = (context_kind, tuple(sorted(match)))
            if key not in precursor_seen:
                precursor_seen.add(key)
                result["precursor_sites"].append({"context_kind": context_kind, "matched_atoms": list(match),
                                                   "is_mutagenicity_finding": False, "formation_established": False})
    azoxy_seen = set()
    for smarts in ("[C;X4]-N=[N+]([O-])", "[C;X4]-[N+]([O-])=N"):
        for match in mol.GetSubstructMatches(compiled[smarts]):
            centre = tuple(sorted(i for i in match if mol.GetAtomWithIdx(i).GetAtomicNum() in (7, 8)))
            if centre not in azoxy_seen:
                azoxy_seen.add(centre)
                result["alkyl_azoxy_sites"].append({"matched_atoms": list(match), "centre_atoms": list(centre)})
    if result["n_nitroso_sites"]:
        result["cohort_contexts"].append("n_nitroso")
    if result["alkyl_azoxy_sites"]:
        result["cohort_contexts"].append("alkyl_azoxy")
    result["generic_ttc_withheld"] = bool(result["cohort_contexts"])
    result["generic_ttc_applicability"] = "Withheld: high-potency cohort context requires substance-specific review" if result["generic_ttc_withheld"] else "Not established"
    result["status"] = ("n_nitroso_identified" if result["n_nitroso_sites"] else
                        "other_cohort_context_identified" if result["alkyl_azoxy_sites"] else
                        "precursor_context_only" if result["precursor_sites"] else "no_implemented_site")
    return result


def withhold_high_potency_ttc(calculation, context):
    """Withhold generic limits for recognised CoC; never manufacture an AI."""
    result = deepcopy(calculation)
    if not context.get("generic_ttc_withheld"):
        return result
    unavailable = context.get("status") == "not_performed"
    reason = ("High-potency context review was unavailable; generic TTC intake/concentration is withheld because applicability could not be checked." if unavailable else
              "Recognised N-nitroso or alkyl-azoxy cohort context: a generic TTC intake/concentration is withheld; substance-specific evidence and the applicable authority's nitrosamine framework require expert review.")
    result.update(limit_ug_day=None, limit_ppm="N/A", limit_ppm_unrounded=None,
                  calculation_status="withheld_cohort_of_concern", input_error=None,
                  applicability_status=context["generic_ttc_applicability"], cohort_exclusion_applied=True,
                  withholding_reason=reason, withholding_review_version=NITROSAMINE_REVIEW_VERSION,
                  cohort_review_unavailable=unavailable,
                  cohort_contexts=list(context["cohort_contexts"]), cohort_source_urls=list(context["source_urls"]),
                  substance_specific_ai_established=False)
    previous = [s for s in result.get("limitations", []) if not (isinstance(s, str) and s.startswith(("Recognised N-nitroso or alkyl-azoxy cohort context:", "High-potency context review was unavailable;")))]
    result["limitations"] = [reason, *previous]
    return result
