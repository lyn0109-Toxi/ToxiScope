"""Deterministic graph checks; not nitrosamine predictive validation."""
from copy import deepcopy
from unittest.mock import patch
import pytest
from core.nitrosamine import review_nitrosamine_context, withhold_high_potency_ttc
from core.qsar import calculate_ttc_limit


@pytest.mark.parametrize("smiles,hydrogens,context", [
    ("CN(C)N=O", [3, 3], "nitrosamine_like"),
    ("CCN(CC)N=O", [2, 2], "nitrosamine_like"),
    ("O=NN1CCOCC1", [2, 2], "nitrosamine_like"),
    ("CC(C)N(N=O)C(C)C", [1, 1], "nitrosamine_like"),
    ("CN(N=O)C(=O)N", [0, 3], "nitrosamide_like"),
    ("C[N+](C)=N[O-]", [3, 3], "nitrosamine_like"),
])
def test_n_nitroso_counts_do_not_assign_cpca_or_ai(smiles, hydrogens, context):
    review = review_nitrosamine_context(smiles)
    assert review["status"] == "n_nitroso_identified"
    assert len(review["n_nitroso_sites"]) == 1
    site = review["n_nitroso_sites"][0]
    assert site["alpha_hydrogen_counts"] == hydrogens and site["context"] == context
    assert site["cpca_assignment"] is None and review["acceptable_intake"] is None
    assert review["automated_cpca_performed"] is review["formation_established"] is False
    assert review["generic_ttc_withheld"] is True


@pytest.mark.parametrize("smiles", ["O=[N+]([O-])c1ccccc1", "O=Nc1ccccc1", "CC(=O)N(C)C", "C[N+](C)(C)C", "O=[N+]([O-])[O-]", "CN(C)[N+](=O)[O-]"])
def test_other_n_o_groups_are_not_n_nitroso_or_direct_precursors(smiles):
    review = review_nitrosamine_context(smiles)
    assert review["n_nitroso_sites"] == [] and review["precursor_sites"] == []
    assert review["generic_ttc_withheld"] is False
    assert review["generic_ttc_applicability"] == "Not established"


@pytest.mark.parametrize("smiles,kind", [("CCNCC", "secondary_amine"), ("CC[NH2+]CC.[Cl-]", "secondary_amine"),
                                        ("CN(C)C", "tertiary_amine"), ("O=N[O-].[Na+]", "nitrite")])
def test_precursors_are_not_mutagenicity_or_formation_findings(smiles, kind):
    review = review_nitrosamine_context(smiles)
    assert review["status"] == "precursor_context_only" and review["generic_ttc_withheld"] is False
    assert {r["context_kind"] for r in review["precursor_sites"]} == {kind}
    assert all(r["is_mutagenicity_finding"] is r["formation_established"] is False for r in review["precursor_sites"])


def test_cohort_guard_withholds_normal_limit_fields_and_preserves_original_arithmetic():
    generic = calculate_ttc_limit(10)
    before = deepcopy(generic)
    withheld = withhold_high_potency_ttc(generic, review_nitrosamine_context("CN(C)N=O"))
    assert generic == before and generic["limit_ug_day"] == 10
    assert withheld["limit_ug_day"] is None and withheld["limit_ppm_unrounded"] is None
    assert withheld["limit_ppm"] == "N/A" and withheld["input_error"] is None
    assert withheld["calculation_status"] == "withheld_cohort_of_concern"


def test_alkyl_azoxy_is_separate_and_invalid_graph_is_not_a_zero_finding():
    review = review_nitrosamine_context("CN=[N+]([O-])C")
    assert review["status"] == "other_cohort_context_identified"
    assert review["n_nitroso_sites"] == [] and review["generic_ttc_withheld"] is True
    assert review_nitrosamine_context("not-a-smiles")["status"] == "not_performed"


def test_deuterated_graph_keeps_isotopes_and_graph_bound_counts():
    review = review_nitrosamine_context("[2H]C([2H])([2H])N(C)N=O")
    site = review["n_nitroso_sites"][0]
    assert site["alpha_hydrogen_counts"] == [3, 3]
    assert site["isotope_labelled_graph"] and any(r["isotopic_hydrogen_present"] for r in site["alpha_carbons"])
    assert "[2H]" in review["input_binding"]["canonical_smiles"]


def test_missing_context_queries_do_not_become_zero_sites_or_a_usable_generic_ttc():
    with patch("rdkit.Chem.MolFromSmarts", return_value=None):
        review = review_nitrosamine_context("CN(C)N=O")
    assert review["status"] == "not_performed" and review["execution_errors"]
    withheld = withhold_high_potency_ttc(calculate_ttc_limit(10), review)
    assert withheld["cohort_review_unavailable"] and withheld["limit_ug_day"] is None
