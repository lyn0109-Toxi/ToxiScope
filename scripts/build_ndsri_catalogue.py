#!/usr/bin/env python3
"""Reproduce a conservative, source-bound reference subset; no AI prediction."""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
from copy import deepcopy
import hashlib
from html.parser import HTMLParser
import io
import json
import math
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlparse
import xml.etree.ElementTree as ET
import zipfile
from rdkit import Chem, rdBase
from rdkit.Chem import Descriptors, rdMolDescriptors

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from core.structure import canonical_molecule_from_smiles
SNAPSHOT = "2026-12-31"
VERSION = "ndsri-catalogue.2026-12-31.v1"
EMA_URL = "https://www.ema.europa.eu/en/documents/other/appendix-1-acceptable-intakes-established-n-nitrosamines_en.xlsx"
EMA_LANDING = "https://www.ema.europa.eu/en/human-regulatory-overview/post-authorisation/referral-procedures-human-medicines/nitrosamine-impurities/nitrosamine-impurities-guidance-marketing-authorisation-holders"
FDA_URL = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/cder-nitrosamine-impurity-acceptable-intake-limits"
EMA_SHA256 = "f9ce9fdf32e67d34b5805e326aa3d81fe74f315e65a32b746af1280407cf0c5e"
FDA_SHA256 = "1ec04c98f4740d99039c0d28b1353858f115e0846700f0ba3bfb78f88cf780c2"
LEGACY = {"ndma": 96, "ndea": 26.5, "nmba": 1500, "nmpa": 100, "nipea": 400, "ndipa": 1500}
NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
POLICY = "Expanded official-source subset; absent/excluded rows remain unresolved. NDSRI group requires an explicit FDA drug-source relationship and exact source-graph or assigned-CAS/name linkage."
LIMITATIONS = ["Published lifetime reference for the exact source graph; customer-sample identity and product applicability are not established.", "No new CPCA/read-across, duration adjustment, multi-impurity allocation, adopted AI or final ICH M7 class is calculated.", "Source-listed study conclusions and underlying studies are not independently reviewed by this app.", "A negative general QSAR output or absent structural alert does not override the source reference.", "Excluded or absent records do not receive a default zero or generic TTC.", "A listed drug parent or hypothetical formation risk does not establish occurrence in a marketed product."]

def digest(value):
    return hashlib.sha256(value).hexdigest()

def encoded(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()

def parse_ema(payload):
    z = zipfile.ZipFile(io.BytesIO(payload))
    strings = ["".join(c.itertext()) for c in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("s:si", NS)]
    rows = []
    for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).findall(".//s:sheetData/s:row", NS):
        item = {"row": int(row.get("r"))}
        for cell in row.findall("s:c", NS):
            value = cell.find("s:v", NS)
            if value is not None:
                item["".join(filter(str.isalpha, cell.get("r")))] = strings[int(value.text)] if cell.get("t") == "s" else value.text
        rows.append(item)
    header = next(r for r in rows if r.get("A") == "Structure")
    if any(header.get(k) != v for k, v in {"B": "Name", "D": "SMILES", "E": "CAS RN", "H": "CPCA Category", "I": "AI (ng/day)"}.items()):
        raise ValueError("EMA column contract changed")
    return [r for r in rows if r["row"] > header["row"] and r.get("B")]

class TableParser(HTMLParser):
    def __init__(self):
        super().__init__(); self.tables, self.table, self.row, self.cell = [], None, None, None
    def handle_starttag(self, tag, attrs):
        if tag == "table": self.table = []
        elif tag == "tr": self.row = []
        elif tag in ("td", "th"): self.cell = {"text": "", "hrefs": []}
        elif tag == "a" and self.cell is not None: self.cell["hrefs"].append(dict(attrs).get("href", ""))
    def handle_data(self, value):
        if self.cell is not None: self.cell["text"] += value
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.cell["text"] = " ".join(self.cell["text"].split())
            if self.row is not None: self.row.append(self.cell)
            self.cell = None
        elif tag == "tr" and self.row is not None and self.table is not None:
            self.table.append(self.row); self.row = None
        elif tag == "table" and self.table is not None:
            self.tables.append(self.table); self.table = None

def parse_fda(payload):
    parser = TableParser(); parser.feed(payload.decode("utf-8")); tables = parser.tables
    if len(tables) < 3 or [c["text"] for c in tables[0][0]][:2] != ["Nitrosamine Name", "Source*"] or "Surrogate" not in [c["text"] for c in tables[1][0]]:
        raise ValueError("FDA table contract changed")
    return tables

def positive_ai(value):
    text = str(value or "").strip()
    if not re.fullmatch(r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s*ng/day)?(?:\s*\*+)?", text): return None
    number = float(re.match(r"[\d,.]+", text).group().replace(",", ""))
    return number if math.isfinite(number) and number > 0 else None

def cas_status(value):
    if value == "NA": return "not_listed"
    if not re.fullmatch(r"\d{2,7}-\d{2}-\d", value or ""): return "invalid_or_ambiguous_cas"
    digits = value.replace("-", "")
    return "assigned" if sum(int(n) * i for i, n in enumerate(reversed(digits[:-1]), 1)) % 10 == int(digits[-1]) else "cas_checksum_invalid"

def graph(smiles, clear_maps=False):
    if not isinstance(smiles, str) or not smiles.strip() or any(c.isspace() for c in smiles.strip()): return None, "invalid_or_spaced_smiles"
    params = Chem.SmilesParserParams(); params.parseName = False; params.allowCXSMILES = False; params.removeHs = False
    with rdBase.BlockLogs():
        mol = Chem.MolFromSmiles(smiles.strip(), params)
    if mol is None or any(a.GetAtomicNum() == 0 for a in mol.GetAtoms()): return None, "unparseable_or_query_graph"
    with rdBase.BlockLogs():
        _, strict = canonical_molecule_from_smiles(smiles.strip())
    if strict.get("status") != "passed":
        failed = [c.get("check_id", "unknown") for c in strict.get("checks", []) if c.get("status") == "failed"]
        return None, "app_strict_graph_audit_failed:" + ",".join(failed)
    if len(Chem.GetMolFrags(mol)) != 1: return None, "multiple_graph_fragments"
    if any(str(i.specified) == "Unspecified" for i in Chem.FindPotentialStereo(mol)): return None, "unspecified_potential_stereochemistry"
    if not mol.HasSubstructMatch(Chem.MolFromSmarts("N-N=O")): return None, "no_represented_n_nitroso_site"
    mapped = any(a.GetAtomMapNum() for a in mol.GetAtoms())
    if clear_maps:
        for atom in mol.GetAtoms(): atom.SetAtomMapNum(0)
    return {"mol": mol, "canonical": Chem.MolToSmiles(mol, isomericSmiles=True), "maps_cleared": bool(mapped and clear_maps)}, None

def source_basis(row):
    category = int(row["H"]) if str(row.get("H", "")) in {"1", "2", "3", "4", "5"} else None
    note = row.get("J", "").lower()
    if category is not None: return "cpca", category
    if any(t in note for t in ("read-across", "read across", "sar)")): return "published_read_across", None
    if "negative bacterial" in note: return "compound_specific_bacterial_mutation", None
    if "td50" in note or "bmdl10" in note: return "compound_specific_carcinogenicity", None
    return "published_basis_unspecified", None

def make_ema(row, info):
    key = digest(info["canonical"].encode())[:20]; kind, category = source_basis(row); number = row["row"]
    return {"id": f"ema-ndsri-{key}-lifetime-{SNAPSHOT}", "compound_id": "ndsri-" + key, "group": "source_not_classified",
            "name": row["B"], "synonyms": [row["F"]] if row.get("F") else [], "cas": row["E"] if cas_status(row["E"]) == "assigned" else "Not assigned in source",
            "source_cas_literal": row["E"], "cas_status": cas_status(row["E"]), "smiles": row["D"], "api_parent": row["G"], "source_kind": "ema_reported_source_relationship_unclassified",
            "jurisdiction": "EMA", "ai_ng_day": positive_ai(row["I"]), "basis": kind, "potency_category": category,
            "basis_note": "Basis transcribed from source category or note; no category, study or read-across independently derived.",
            "source_url": EMA_URL, "source_landing_page_url": EMA_LANDING, "source_section": f"N-nitrosamines worksheet, row {number}; B name, D SMILES, E CAS, G source, H CPCA, I AI, J note",
            "source_rows": [number], "source_date": "2026-10-13", "source_date_precision": "landing_page_last_updated_day", "retrieved_on": SNAPSHOT, "source_document_date": "2026-10-01", "source_document_reference": "EMA/CHMP/219920/2026/Rev. 14",
            "source_workbook_sha256": EMA_SHA256, "source_note_sha256": digest(row.get("J", "").encode()), "source_entry_publication_literal": row.get("K", ""),
            "source_specific_ltl_restriction": "ltl" in row.get("J", "").lower(), "identity_source_urls": [EMA_URL, EMA_LANDING],
            "identity_verification": "Official EMA name/CAS/SMILES row; unlisted CAS is explicit missingness and no third-party graph is substituted.",
            "molecular_formula": rdMolDescriptors.CalcMolFormula(info["mol"]), "molecular_weight_g_mol": round(Descriptors.MolWt(info["mol"]), 6),
            "molecular_weight_provenance": f"RDKit {rdBase.rdkitVersion} calculation from official graph; not measured sample data",
            "intake_context": "lifetime_reference", "limit_is_published_not_app_derived": True, "cpca_performed_by_app": False,
            "original_toxicology_studies_independently_reviewed": False, "automatic_product_applicability_established": False, "limitations": list(LIMITATIONS)}

def select_ema(rows):
    audit, groups = [], defaultdict(list)
    for row in rows:
        reasons = []; ai = positive_ai(row.get("I")); state = cas_status(row.get("E", "")); info, error = graph(row.get("D"))
        if ai is None: reasons.append("non_numeric_or_non_positive_ai")
        if not row.get("G", "").strip(): reasons.append("no_reported_drug_parent")
        if row.get("G", "").casefold() in {"brilliant blue fcf", "piperidine"} or row.get("E") == "10595-95-6": reasons.append("generic_or_excipient_source_not_ndsri")
        if state not in {"assigned", "not_listed"}: reasons.append(state)
        if re.search(r"/|mixture|stereoisomer|racem", row["B"], flags=re.I): reasons.append("combined_or_ambiguous_identity_label")
        if re.search(r"B\d+:B\d+", row["B"]): reasons.append("source_name_spreadsheet_range_artifact")
        if error: reasons.append(error)
        entry = {"source_row": row["row"], "name": row["B"], "cas_literal": row.get("E"), "source_smiles_literal": row.get("D"), "source_parent": row.get("G"), "ai_literal": row.get("I"), "decision": "excluded" if reasons else "candidate", "reasons": reasons}
        audit.append(entry)
        if not reasons: groups[info["canonical"]].append((row, info, entry))
    cas_graphs = defaultdict(set)
    for key, group in groups.items():
        for row, _, _ in group:
            if cas_status(row["E"]) == "assigned": cas_graphs[row["E"]].add(key)
    records = []
    for group in groups.values():
        signatures = {(positive_ai(r["I"]), source_basis(r), "ltl" in r.get("J", "").lower()) for r, _, _ in group}
        known = {r["E"] for r, _, _ in group if cas_status(r["E"]) == "assigned"}; conflicts = []
        if len(signatures) > 1: conflicts.append("same_authority_graph_conflicting_ai_basis_category_or_context")
        if len(known) > 1: conflicts.append("same_graph_multiple_assigned_cas")
        if any(len(cas_graphs[cas]) > 1 for cas in known): conflicts.append("same_assigned_cas_conflicting_graphs")
        if conflicts:
            for _, _, entry in group: entry.update(decision="excluded", reasons=conflicts)
            continue
        group.sort(key=lambda x: (cas_status(x[0]["E"]) != "assigned", x[0]["row"]))
        record = make_ema(group[0][0], group[0][1]); record["source_rows"] = sorted(r["row"] for r, _, _ in group)
        record["source_alias_names"] = [r["B"] for r, _, _ in group]; records.append(record)
        for _, _, entry in group: entry.update(decision="included" if entry is group[0][2] else "merged_same_graph_equal_context", record_id=record["id"])
    return records, audit

def link_fda(tables, ema_records):
    by_graph = {graph(r["smiles"])[0]["canonical"]: r for r in ema_records}; by_name = defaultdict(list)
    for r in ema_records: by_name[re.sub(r"[^a-z0-9]", "", r["name"].lower())].append(r)
    audit, groups = [], defaultdict(list)
    for tn, table in enumerate(tables[:2], 1):
        for rn, cells in enumerate(table[1:], 2):
            name, parent, value = cells[0]["text"], cells[1]["text"], cells[3 if tn == 1 else 2]["text"]
            entry = {"table": tn, "table_row": rn, "name": name, "source_parent": parent, "ai_literal": value, "decision": "excluded", "reasons": []}; audit.append(entry)
            match, image, raw, maps = None, None, None, False
            parent_verified = bool(parent and parent.lower() != "multiple" and "#" not in name)
            if not parent_verified: entry["reasons"].append("not_a_single_reported_drug_parent")
            if positive_ai(value) is None: entry["reasons"].append("non_numeric_or_non_positive_ai")
            if tn == 1:
                for href in cells[0]["hrefs"]:
                    query = parse_qs(urlparse(href).query)
                    if query.get("structure"):
                        image, raw = href, query["structure"][0]; info, error = graph(raw, True)
                        entry.update(source_image_url=image, source_smiles_literal=raw)
                        if not error: match, maps = by_graph.get(info["canonical"]), info["maps_cleared"]
                        else: entry["reasons"].append("fda_image_" + error)
                        break
                if match is None: entry["reasons"].append("no_exact_eligible_ema_image_graph_link")
            else:
                linked = by_name.get(re.sub(r"[^a-z0-9]", "", name.lower()), [])
                match = linked[0] if len(linked) == 1 and linked[0]["cas_status"] == "assigned" else None
                if match is None: entry["reasons"].append("no_unique_exact_ema_name_assigned_cas_link")
            if match and parent_verified:
                match["group"] = "ndsri"; match["source_kind"] = "fda_api_relationship_verified_against_ema_source_identity"
                relationship = {"source_url": FDA_URL, "source_section": f"FDA Table {tn}, row {rn}, Source column", "api_parent": parent, "identity_method": "exact_source_image_graph" if image else "exact_name_assigned_cas"}
                if image:
                    relationship.update(identity_source_image_url=image, exact_source_graph_match=True)
                match.setdefault("ndsri_classification_evidence", []).append(relationship)
            if match and match["cas_status"] != "assigned": entry["reasons"].append("fda_ai_crosscheck_requires_assigned_ema_cas")
            if entry["reasons"]: continue
            r = deepcopy(match); r.update(id=match["id"].replace("ema-", "fda-", 1), name=name, jurisdiction="FDA", api_parent=parent, ai_ng_day=positive_ai(value), source_url=FDA_URL, source_date="2026-09-24", source_date_precision="table_last_updated_day", source_section=f"FDA Table {tn}, row {rn}, {name}", source_rows=[rn], source_html_sha256=FDA_SHA256, identity_ema_source_rows=match["source_rows"])
            for key in ("source_landing_page_url", "source_document_date", "source_document_reference", "source_workbook_sha256", "source_note_sha256", "source_entry_publication_literal", "source_alias_names"): r.pop(key, None)
            r["identity_source_urls"] = [EMA_URL, FDA_URL] + ([image] if image else [])
            r["identity_verification"] = "Assigned EMA CAS and official graph crosschecked with exact FDA source-image graph or unique exact Table 2 name; FDA value read from FDA, not EMA."
            if image: r.update(fda_source_image_url=image, fda_source_smiles=raw, fda_atom_map_annotations_removed_for_crosscheck=maps)
            if tn == 1: r.update(basis="cpca", potency_category=int(cells[2]["text"]), basis_note="FDA Table 1 category and AI transcribed directly.")
            else: r.update(basis="compound_specific" if cells[3]["text"].lower() == "compound specific" else "published_read_across", potency_category=None, source_surrogate_literal=cells[3]["text"], source_entry_published_on=cells[4]["text"])
            groups[graph(r["smiles"])[0]["canonical"]].append((r, entry)); entry.update(decision="candidate", record_id=r["id"], ema_source_rows=match["source_rows"], identity_method="exact_image_graph" if image else "exact_name_assigned_cas")
    records = []
    for group in groups.values():
        if len({(r["ai_ng_day"], r["basis"], r["potency_category"], r["source_specific_ltl_restriction"]) for r, _ in group}) > 1:
            for _, e in group: e.update(decision="excluded", reasons=["same_authority_graph_conflicting_ai_basis_category_or_context"])
        else:
            r = group[0][0]; r["source_rows"] = sorted(e["table_row"] for _, e in group); records.append(r)
            for _, e in group: e["decision"] = "included" if e is group[0][1] else "merged_same_graph_equal_context"
    return records, audit

def build_catalogue(base, ema_payload, fda_payload):
    if digest(ema_payload) != EMA_SHA256 or digest(fda_payload) != FDA_SHA256:
        raise ValueError("Official source hash changed; review source version/date before rebuilding")
    ids = {f"{a}-{c}-lifetime-{SNAPSHOT}" for c in LEGACY for a in ("fda", "ema")}
    legacy = [deepcopy(r) for r in base["records"] if r["id"] in ids]
    if len(legacy) != 12 or any(r["ai_ng_day"] != LEGACY[r["compound_id"]] for r in legacy):
        raise ValueError("Twelve unchanged legacy records required")
    rows, tables = parse_ema(ema_payload), parse_fda(fda_payload)
    ema_records, ea = select_ema(rows); fda_records, fa = link_fda(tables, ema_records)
    added = sorted(ema_records, key=lambda r: min(r["source_rows"])) + fda_records; records = legacy + added
    canonical = lambda r: graph(r["smiles"])[0]["canonical"]
    all_graphs = {canonical(r) for r in records}; ndsri = [r for r in added if r["group"] == "ndsri"]
    nd_graphs = {canonical(r) for r in ndsri}
    provenance = {"script": "scripts/build_ndsri_catalogue.py", "builder_sha256": digest(Path(__file__).read_bytes()), "app_strict_parser_source_sha256": digest((ROOT / "core/structure.py").read_bytes()), "ema_source_url": EMA_URL, "ema_sha256": EMA_SHA256, "fda_source_url": FDA_URL, "fda_sha256": FDA_SHA256, "legacy_records_sha256": digest(encoded(legacy)), "rdkit_version": rdBase.rdkitVersion}
    result = {"schema": "nitrosamine-intake-sources.v1", "version": VERSION, "snapshot_date": SNAPSHOT, "scope": POLICY, "record_count": len(records), "unique_compound_count": len(all_graphs), "ndsri_record_count": len(ndsri), "ndsri_unique_compound_count": len(nd_graphs), "sources": deepcopy(base["sources"]), "policy_notes": [n for n in base["policy_notes"] if n != POLICY] + [POLICY], "build_provenance": provenance, "records": records}
    counts = {"legacy_records_preserved": 12, "ema_source_rows": len(ea), "ema_added_records": len(ema_records), "fda_table_1_and_2_source_rows": len(fa), "fda_added_records": len(fda_records), "new_records": len(added), "ndsri_records": len(ndsri), "ndsri_unique_compounds": len(nd_graphs), "source_not_classified_records": sum(r["group"] == "source_not_classified" for r in added), "total_records": len(records), "total_unique_compounds": len(all_graphs), "new_records_assigned_cas": sum(r["cas_status"] == "assigned" for r in added), "new_records_cas_not_listed": sum(r["cas_status"] == "not_listed" for r in added)}
    audit = {"schema": "ndsri-catalogue-source-audit.v1", "version": VERSION, "snapshot_date": SNAPSHOT, "scope": "Source transcription and conservative identity selection; not biological or regulatory validation.", "sources": provenance, "output_catalogue_sha256": digest(encoded(result)), "counts": counts, "ema_exclusion_reason_counts": dict(Counter(x for e in ea for x in e["reasons"])), "fda_exclusion_reason_counts": dict(Counter(x for e in fa for x in e["reasons"])), "ema_rows": ea, "fda_rows": fa, "excluded_whole_sources": [{"source": "EMA Other N-nitroso-structures worksheet", "reason": "outside_selected_nitrosamine_scope"}, {"source": "FDA Table 3", "reason": "interim_not_lifetime", "data_rows": len(tables[2]) - 1}], "limitations": ["CAS syntax/checksum and official linkage do not independently authenticate a registry record.", "Unlisted EMA CAS is explicit missingness; the official structured graph anchors identity.", "Unspecified stereochemistry is excluded even if a regulator may intend a racemate.", "FDA SVG-only links without a source SMILES parameter are not OCR-transcribed.", "Underlying studies, predictive validity and product applicability are not independently established."]}
    return result, audit

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ema-xlsx", type=Path); parser.add_argument("--fda-html", type=Path)
    parser.add_argument("--download-dir", type=Path, help="Explicitly fetch the two fixed public sources")
    parser.add_argument("--base-catalogue", type=Path, default=ROOT / "core/data/nitrosamine_intake_sources.json")
    parser.add_argument("--output", type=Path, default=ROOT / "core/data/nitrosamine_intake_sources.json")
    parser.add_argument("--audit", type=Path, default=ROOT / "outputs/validation/ndsri-review/catalogue-source-audit.json")
    args = parser.parse_args()
    if args.download_dir:
        args.download_dir.mkdir(parents=True, exist_ok=True)
        args.ema_xlsx, args.fda_html = args.download_dir / "ema.xlsx", args.download_dir / "fda.html"
        for url, path in ((EMA_URL, args.ema_xlsx), (FDA_URL, args.fda_html)):
            subprocess.run(["curl", "--fail", "--location", "--silent", "--show-error", "--max-time", "60", "--max-filesize", "10000000", url, "--output", str(path)], check=True)
            if path.stat().st_size > 10_000_000: raise ValueError("Source exceeds fixed download bound")
    if not args.ema_xlsx or not args.fda_html: parser.error("Supply both local source paths or --download-dir")
    result, audit = build_catalogue(json.loads(args.base_catalogue.read_text()), args.ema_xlsx.read_bytes(), args.fda_html.read_bytes())
    args.output.parent.mkdir(parents=True, exist_ok=True); args.audit.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_bytes(encoded(result)); args.audit.write_bytes(encoded(audit))
    print(json.dumps(audit["counts"], ensure_ascii=False))

if __name__ == "__main__":
    main()
