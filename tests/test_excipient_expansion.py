"""External material sources cannot inherit historical-book page provenance."""
from copy import deepcopy

from core.excipient_materials import load_material_profiles, structure_view
from core.excipients import build_review_export, load_catalogue, search_excipients


def test_external_catalogue_metadata_and_sources_are_complete_and_separate():
    catalogue = load_catalogue()
    records = {record["id"]: record for record in catalogue["records"]}
    profiles = load_material_profiles()
    external = {key: record for key, record in records.items()
                if record["reference_basis"] == "external_material_sources"}
    assert external
    assert len(records) == len(profiles)
    assert sum(record["reference_basis"] == "historical_book" for record in records.values()) == 15
    for identifier, record in external.items():
        source_ids = {source["id"] for source in profiles[identifier]["sources"]}
        for field in ("summary", "grade_note"):
            assert all(record[field][locale] for locale in ("ko", "en"))
        assert record["functions"] and record["dosage_forms"] and record["review_points"]
        for ref in record["references"]:
            assert ref["kind"] == "external"
            assert ref["source_id"] in source_ids
            assert "pdf_page" not in ref and "printed_page" not in ref
        assert identifier in {hit["id"] for hit in search_excipients(record["name_ko"])}


def test_matching_book_pdf_is_not_a_source_binding_for_external_material_records():
    source = load_catalogue()["source"]
    uploaded = {"sha256": source["sha256"], "page_count": source["pages"],
                "pages": ["PRIVATE PDF TEXT"], "matches_reference": True}
    export = build_review_export("MIXED-SOURCE", ["lactose", "polyethylene-glycol-400"], {}, "", {}, uploaded)
    assert export["uploaded_source"]["matches_reference"] is True
    assert export["source_scope"]["book_reference_record_ids"] == ["lactose"]
    assert "PRIVATE PDF TEXT" not in str(export)
    external = export["reference_records"][1]
    assert external["reference_basis"] == "external_material_sources"
    assert all(ref["kind"] == "external" for ref in external["references"])


def test_new_polymers_and_mixtures_do_not_receive_the_legacy_peg_fallback_graph():
    profiles = load_material_profiles()
    for identifier, profile in profiles.items():
        if "catalogue" not in profile or profile["structure"]["kind"] == "discrete":
            continue
        for index, variant in enumerate(profile["identity_variants"]):
            view = structure_view(profile, index)
            if variant.get("smiles"):
                assert view["smiles"] == variant["smiles"]
            elif profile["structure"].get("illustration"):
                assert view == profile["structure"]["illustration"]
            else:
                assert view["smiles"] is None
                assert view["scope"] == "composition_description"
    # A future unmapped polymer must not silently become a PEG or PVP diagram.
    material = deepcopy(profiles["polyethylene-glycol-400"])
    material["structure"].pop("illustration")
    assert structure_view(material)["smiles"] is None


def test_fractional_hydrate_graph_discloses_formula_units_without_doubling_mass():
    profile = load_material_profiles()["chlorobutanol"]
    index = next(i for i, variant in enumerate(profile["identity_variants"])
                 if variant.get("graph_formula_units") == 2)
    variant = profile["identity_variants"][index]
    view = structure_view(profile, index)
    assert variant["molecular_weight"]["value"] == 186.46
    assert "2 formula units" in view["caption"]["en"]
    assert "per formula unit" in view["caption"]["en"]
