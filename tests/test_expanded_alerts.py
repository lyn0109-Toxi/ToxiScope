"""Graph-motif challenge cases, never a labelled mutagenicity benchmark.

Positive/negative here refers to matching the named graph query. A nonmatch,
including a deliberate scope exclusion, is not a negative biological outcome.
"""
from copy import deepcopy
import json

import pytest
from rdkit import Chem

from core.structural_alerts import (
    ADDITIONAL_STRUCTURAL_ALERTS, ALERT_CATALOGUE_VERSION, CATALOGUE_LIMITATIONS,
    CATEGORY_LABELS, LEGACY_RULE_REFINEMENTS, PRECURSOR_CONTEXT_RULES,
    SOURCES, expanded_alert_catalogue,
)
from core.structure import canonical_molecule_from_smiles


# Names identify the query, not an assay label or independently verified material.
MATCH_CASES = {
    "N-Nitroso Compound": (
        "CN(C)N=O", "CCN(CC)N=O", "O=NN1CCCC1", "O=NN1CCCCC1",
        "CN(N=O)CC(=O)O", "CN(N=O)C(N)=O", "CN(N=O)C(=N)N",
        "O=Nn1ccc2ccccc21", "C[N+](C)=N[O-]", "C[NH+](C)N=O",
        "CN(C)N=[OH+]", "CN(C)N=O.[Na+].[Cl-]", "[13CH3][15N](C)[15N]=[18O]",
        "O=NN(c1ccccc1)c1ccccc1",
    ),
    "Hydrazine / Hydrazide N-N": ("NN", "CNN", "CNNC", "NNc1ccccc1", "NNC(=O)c1ccncc1", "CN(C)N", "N[NH3+]", "[NH3+][NH3+]"),
    "Aromatic Azo": ("c1ccccc1N=Nc1ccccc1", "c1ccncc1N=Nc1ccccc1"),
    "Alkyl Azoxy": ("C[N+](=NC)[O-]", "CN=[N+]([O-])C", "C[N+]([O-])=Nc1ccccc1", "CN=[N+]([O-])c1ccccc1", "C[15N+](=N[13CH3])[18O-]"),
    "Diaryl Azoxy": ("c1ccccc1N=[N+]([O-])c1ccccc1", "c1ccncc1N=[N+]([O-])c1ccccc1"),
    "Diazo / Diazonium": ("C=[N+]=[N-]", "CCOC(=O)C=[N+]=[N-]", "CC=[N+]=[N-]", "c1ccccc1[N+]#N.[Cl-]", "CC[N+]#N"),
    "Aromatic Nitroso": ("O=Nc1ccccc1", "O=Nc1ccncc1"),
    "Aromatic N-O Amine": ("ONc1ccccc1", "CONc1ccccc1", "CC(=O)ONc1ccccc1", "ON(C)c1ccccc1"),
    "Beta-Haloethyl Amine": ("NCCCl", "CN(CCCl)CCCl", "[NH3+]CCCl.[Cl-]", "NCCBr", "NCCI"),
    "Alkyl Sulfonate Ester": ("COS(C)(=O)=O", "CCOS(C)(=O)=O", "COS(=O)(=O)c1ccccc1", "CC(C)OS(C)(=O)=O"),
    "Dialkyl Sulfate": ("COS(=O)(=O)OC", "CCOS(=O)(=O)OCC"),
    "Alpha-Beta Unsaturated Carbonyl": ("C=CC=O", "C=CC(C)=O", "C=CC(N)=O", "C=CC(=O)OC", "O=C1C=CC(=O)N1"),
    "Aliphatic Aldehyde": ("C=O", "CC=O", "C=CC=O", "C#CC=O", "[2H]C([2H])=O", "[2H]C(C)=O"),
    "Beta-Lactone": ("O=C1CCO1", "O=C1OC(C)C1"),
    "Nitramine": ("CN(C)[N+](=O)[O-]", "C1N([N+](=O)[O-])CN([N+](=O)[O-])CN1[N+](=O)[O-]"),
}

NONMATCH_CASES = {
    "N-Nitroso Compound": ("O=[N+]([O-])c1ccccc1", "CN(C)[N+](=O)[O-]", "[Na+].[O-]N=O", "ON=O", "O=Nc1ccccc1", "CN=[N+]([O-])C", "C[NH2+]C.[O-]N=O", "CN(C)C.[O-]N=O", "NN", "C[N+](C)(C)[O-]"),
    "Hydrazine / Hydrazide N-N": ("NC(=O)N", "NS(=O)(=O)N", "N.N", "CN(C)N=O", "CN(C)[N+](=O)[O-]", "c1ccccc1N=Nc1ccccc1", "NN=O"),
    "Aromatic Azo": ("CN=NC", "O=Nc1ccccc1", "c1ccccc1N=[N+]([O-])c1ccccc1", "NN"),
    "Alkyl Azoxy": ("c1ccccc1N=[N+]([O-])c1ccccc1", "c1ccccc1N=Nc1ccccc1", "CN(C)N=O", "C[N+](C)(C)[O-]"),
    "Diaryl Azoxy": ("C[N+](=NC)[O-]", "C[N+]([O-])=Nc1ccccc1", "c1ccccc1N=Nc1ccccc1", "O=Nc1ccccc1"),
    "Diazo / Diazonium": ("CC#N", "CN=[N+]=[N-]", "c1ccccc1N=Nc1ccccc1", "CN=[N+]([O-])C", "NN", "CN(C)N=O"),
    "Aromatic Nitroso": ("CN(C)N=O", "O=[N+]([O-])c1ccccc1", "CCN=O", "[O-][n+]1ccccc1"),
    "Aromatic N-O Amine": ("O=Nc1ccccc1", "[O-][n+]1ccccc1", "NO", "CN(C)O", "CN(C)N=O"),
    "Beta-Haloethyl Amine": ("NCCCCl", "NCCF", "NCCl", "CC(=O)NCCCl", "CS(=O)(=O)NCCCl", "NC(=N)NCCCl"),
    "Alkyl Sulfonate Ester": ("CS(=O)(=O)[O-].[Na+]", "CS(O)(=O)=O", "COS(=O)(=O)OC", "CS(=O)(=O)NC", "CS(=O)(=O)Oc1ccccc1"),
    "Dialkyl Sulfate": ("OS(=O)(=O)O", "[O-]S(=O)(=O)[O-].[Na+].[Na+]", "COS(=O)(=O)O", "COS(C)(=O)=O"),
    "Alpha-Beta Unsaturated Carbonyl": ("CCC=O", "CC(=O)C", "c1ccccc1C=C", "C=CCC(=O)O"),
    "Aliphatic Aldehyde": ("O=Cc1ccccc1", "CC(=O)C", "CC(=O)O", "C(=O)OC", "C(=O)N", "C(=O)S", "O=CCl"),
    "Beta-Lactone": ("O=C1OCCC1", "O=C1CCN1", "O=C1OCO1", "CC(=O)OCC"),
    "Nitramine": ("O=[N+]([O-])c1ccccc1", "CN(C)N=O", "[O-]N=O", "c1ccccc1N=Nc1ccccc1"),
}


def molecule(smiles):
    mol, audit = canonical_molecule_from_smiles(smiles)
    assert audit["status"] == "passed", (smiles, audit["errors"])
    assert mol is not None
    return mol, audit


def matching(name, smiles, rules=ADDITIONAL_STRUCTURAL_ALERTS):
    mol, audit = molecule(smiles)
    pattern = Chem.MolFromSmarts(rules[name]["smarts"])
    assert pattern is not None
    matches = mol.GetSubstructMatches(pattern)
    assert all(0 <= index < mol.GetNumAtoms() for match in matches for index in match)
    return matches, audit


@pytest.mark.parametrize("name,smiles", [(name, s) for name, cases in MATCH_CASES.items() for s in cases])
def test_in_scope_motif_examples_match_with_canonical_atom_indices(name, smiles):
    matches, audit = matching(name, smiles)
    assert matches, (name, smiles)
    assert all(len(match) == Chem.MolFromSmarts(ADDITIONAL_STRUCTURAL_ALERTS[name]["smarts"]).GetNumAtoms() for match in matches)
    assert audit["identity_verified"] is False and audit["biological_validity_established"] is False


@pytest.mark.parametrize("name,smiles", [(name, s) for name, cases in NONMATCH_CASES.items() for s in cases])
def test_adjacent_but_out_of_scope_motifs_are_not_relabeled_as_the_named_alert(name, smiles):
    assert not matching(name, smiles)[0], (name, smiles)


@pytest.mark.parametrize("smiles", ["Nc1ccccc1", "CNc1ccccc1", "Nc1ccncc1", "Nc1ncccc1", "[NH3+]c1ccccc1.[Cl-]", "C[NH2+]c1ccccc1", "[2H]N([2H])c1ccccc1", "[2H][N+]([2H])([2H])c1ccccc1"])
def test_refined_aromatic_amine_preserves_neutral_and_protonated_primary_secondary_forms(smiles):
    assert matching("Aromatic Amine", smiles, LEGACY_RULE_REFINEMENTS)[0]


@pytest.mark.parametrize("smiles", ["CC(=O)Nc1ccccc1", "CS(=O)(=O)Nc1ccccc1", "CN(C)c1ccccc1", "C[NH+](C)c1ccccc1", "C[N+](C)(C)c1ccccc1", "CCN", "c1ccncc1"])
def test_refined_aromatic_amine_does_not_confuse_protonated_tertiary_with_secondary_amine(smiles):
    assert not matching("Aromatic Amine", smiles, LEGACY_RULE_REFINEMENTS)[0]


PRECURSOR_MATCHES = {
    "Secondary Amine Precursor": ("CNC", "CCNCC", "C[NH2+]C.[Cl-]", "N1CCCCC1", "C[NH2+]C.[O-]N=O"),
    "Tertiary Amine Precursor": ("CN(C)C", "CCN(CC)CC", "C[NH+](C)C", "CN(C)c1ccccc1"),
    "Nitrite / Nitrous Acid Context": ("[O-]N=O", "[Na+].[O-]N=O", "ON=O", "[18O-]N=[18O]"),
}
PRECURSOR_NONMATCHES = {
    "Secondary Amine Precursor": ("CNC(=O)C", "CS(=O)(=O)NC", "CNC(=O)NC", "CNC(=N)N", "CNNC", "CN(C)N=O", "CN", "CN(C)C"),
    "Tertiary Amine Precursor": ("CC(=O)N(C)C", "C[N+](C)(C)[O-]", "C[N+](C)(C)C", "CNC"),
    "Nitrite / Nitrous Acid Context": ("[O-][N+](=O)[O-]", "O=[N+]([O-])c1ccccc1", "CN(C)N=O", "CN(C)[N+](=O)[O-]", "O=Nc1ccccc1"),
}


@pytest.mark.parametrize("name,smiles", [(n, s) for n, cases in PRECURSOR_MATCHES.items() for s in cases])
def test_precursor_motif_is_separate_from_formed_nitroso_and_biological_findings(name, smiles):
    assert matching(name, smiles, PRECURSOR_CONTEXT_RULES)[0]
    assert not matching("N-Nitroso Compound", smiles)[0]
    row = PRECURSOR_CONTEXT_RULES[name]
    assert row["review_type"] == "nitrosation_precursor_context"
    assert row["formation_predicted"] is False
    assert row["requires_compound_specific_intake_review"] is False


@pytest.mark.parametrize("name,smiles", [(n, s) for n, cases in PRECURSOR_NONMATCHES.items() for s in cases])
def test_precursor_query_does_not_invent_the_named_amine_or_nitrite_context(name, smiles):
    assert not matching(name, smiles, PRECURSOR_CONTEXT_RULES)[0]


def test_nitrosamine_nitrosamide_nitramine_and_unreacted_mixture_stay_distinct():
    for smiles in ("CN(C)N=O", "CN(N=O)C(N)=O"):
        assert matching("N-Nitroso Compound", smiles)[0]
        assert not matching("Nitramine", smiles)[0]
    assert matching("Nitramine", "CN(C)[N+](=O)[O-]")[0]
    assert not matching("N-Nitroso Compound", "CN(C)[N+](=O)[O-]")[0]
    # Co-presence is not a reaction. The nitrite and amine remain distinct input fragments.
    mixture = "C[NH2+]C.[O-]N=O"
    assert not matching("N-Nitroso Compound", mixture)[0]
    _, audit = molecule(mixture)
    assert audit["summary"]["fragment_count"] == 2


def test_intake_exception_review_flag_is_specific_and_never_an_acceptable_intake():
    flagged = {name for name, row in ADDITIONAL_STRUCTURAL_ALERTS.items() if row["requires_compound_specific_intake_review"]}
    assert flagged == {"N-Nitroso Compound", "Alkyl Azoxy"}
    assert not ADDITIONAL_STRUCTURAL_ALERTS["Diaryl Azoxy"]["requires_compound_specific_intake_review"]
    assert not ADDITIONAL_STRUCTURAL_ALERTS["Nitramine"]["requires_compound_specific_intake_review"]
    assert all("acceptable_intake" not in row and "potency_category" not in row for row in ADDITIONAL_STRUCTURAL_ALERTS.values())


def test_every_rule_has_bilingual_scoped_metadata_and_linked_primary_context():
    assert len(ADDITIONAL_STRUCTURAL_ALERTS) == 15
    assert set(MATCH_CASES) == set(NONMATCH_CASES) == set(ADDITIONAL_STRUCTURAL_ALERTS)
    for name, row in {**LEGACY_RULE_REFINEMENTS, **ADDITIONAL_STRUCTURAL_ALERTS, **PRECURSOR_CONTEXT_RULES}.items():
        for field in ("label", "category_label", "scope", "exclusions", "limitations"):
            assert set(row[field]) == {"ko", "en"} and all(row[field].values()), (name, field)
        assert row["category_label"] == CATEGORY_LABELS[row["category_id"]]
        assert row["catalogue_version"] == ALERT_CATALOGUE_VERSION
        assert row["pattern_validation_status"] == "technical_motif_fixtures_only"
        assert row["published_model_performance_inherited"] is False and row["formation_predicted"] is False
        assert row["source_urls"] and all(url.startswith("https://") for url in row["source_urls"])
        assert all(key in SOURCES for key in row["source_ids"])
        if "smarts" in row:
            assert Chem.MolFromSmarts(row["smarts"]) is not None
    assert all("source" in record or "url" in record for record in SOURCES.values())
    assert any("Aflatoxin" in note for note in CATALOGUE_LIMITATIONS)


def test_expansion_is_detached_and_does_not_merge_precursors_or_rewrite_legacy_input():
    legacy = {name: {"smarts": "C", "priority": "Historical label", "extra_original": [1]} for name in LEGACY_RULE_REFINEMENTS}
    before = deepcopy(legacy)
    first, second = expanded_alert_catalogue(legacy), expanded_alert_catalogue(legacy)
    assert len(first) == 20 and set(legacy).issubset(first)
    assert not set(PRECURSOR_CONTEXT_RULES).intersection(first)
    assert legacy == before
    first["N-Nitroso Compound"]["source_urls"].clear()
    first["Aromatic Amine"]["label"]["ko"] = "Changed"
    first["Aromatic Amine"]["extra_original"].append(2)
    assert second["N-Nitroso Compound"]["source_urls"]
    assert second["Aromatic Amine"]["label"]["ko"] != "Changed"
    assert second["Aromatic Amine"]["extra_original"] == [1]
    assert legacy == before
    assert json.loads(json.dumps(second, ensure_ascii=False, allow_nan=False)) == second

