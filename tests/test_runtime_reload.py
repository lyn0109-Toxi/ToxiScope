"""Exercise hot-update imports in isolated processes, not fresh-import-only UI."""
from pathlib import Path
import subprocess
import sys
import textwrap


ROOT = Path(__file__).resolve().parents[1]


def _run_isolated(source):
    result = subprocess.run(
        [sys.executable, "-c", textwrap.dedent(source)], cwd=ROOT,
        capture_output=True, text=True, timeout=90,
    )
    assert result.returncode == 0, (result.stdout + "\n" + result.stderr)[-12000:]


def test_latest_entry_replaces_stale_builder_and_source_rows_without_replacing_saved_models():
    _run_isolated('''
        import inspect
        import sys
        from copy import deepcopy
        import core.bioequivalence as be
        import core.pharmacopoeia as review
        import core.pharmacopoeia_sources as sources
        import core.regulatory as regulatory
        import nora.evidence as evidence
        import nora.models as models
        from streamlit.testing.v1 import AppTest

        baseline_records = deepcopy(sources.PUBLIC_RECORDS)
        saved_be_module = be
        saved_evidence_module = evidence
        saved_models_module = models
        saved_be_class = be.BioequivalenceResult
        saved_document_class = evidence.DocumentRecord
        saved_assertion_class = evidence.EvidenceAssertion
        saved_model_class = models.AssessmentInput
        saved_be = be.BioequivalenceResult(80.0, "Synthetic preservation fixture", False)
        saved_doc = evidence.extract_document(b"Synthetic runtime context.", "synthetic-runtime.txt")
        saved_assertion = evidence.EvidenceAssertion(
            assertion_id="SYNTHETIC-RUNTIME", category="Context", field_path="ai_model.model_name",
            label_ko="Synthetic context", proposed_value="Synthetic context", value_type="str",
            source_document_id=saved_doc.document_id, source_document_name=saved_doc.name,
            source_location=saved_doc.segments[0].location, source_excerpt=saved_doc.segments[0].text,
            source_segment_id=saved_doc.segments[0].segment_id, confidence=0.5,
            evidence_kind="context", review_status="승인",
        )
        saved_doc_payload, saved_assertion_payload = saved_doc.to_dict(), saved_assertion.to_dict()

        # A genuine pre-keyword callable cached while the latest entry is on disk.
        def old_builder(compound_name, smiles, daily_dose_mg=10,
                        project_id="OLD", analyst="OLD"):
            raise AssertionError("The cached pre-update builder must never execute")
        regulatory.build_harnessed_evidence_package = old_builder
        assert "dosage_form" not in inspect.signature(old_builder).parameters
        # Poison both the source module and its already imported consumer.
        stale_records = deepcopy(sources.PUBLIC_RECORDS)
        stale_records[0]["title"] = "STALE_CACHED_SOURCE_SENTINEL"
        sources.PUBLIC_RECORDS = stale_records
        review.PUBLIC_RECORDS = stale_records

        app = AppTest.from_file("streamlit_app.py")
        app.session_state["be_result"] = saved_be
        app.session_state["be_request_fingerprint"] = "synthetic-existing-comparison"
        app.session_state["ntr_docs"] = [saved_doc]
        app.session_state["ntr_assertions"] = [saved_assertion]
        app.run(timeout=30)
        assert not app.exception
        app.text_input(key="structure_search_query").set_value("caffeine").run(timeout=30)
        app.button(key="sar_name_lookup").click().run(timeout=30)
        app.button(key="structure_candidate_apply").click().run(timeout=30)
        assert not app.exception, [item.message for item in app.exception]
        assert app.session_state["assessment_compound_name"].casefold() == "caffeine"
        package = app.session_state["evidence_package"]
        assert package["source_review_version"] == "pharmacopoeial-impurity-review.v1"
        assert package["pharmacopoeial_review"]["input"]["dosage_form"] == "Immediate-release tablet/capsule"

        app.text_input(key="structure_search_query").set_value("acetaminophen").run(timeout=30)
        app.button(key="sar_name_lookup").click().run(timeout=30)
        app.button(key="structure_candidate_apply").click().run(timeout=30)
        assert not app.exception, [item.message for item in app.exception]
        records = app.session_state["evidence_package"]["pharmacopoeial_review"]["records"]
        assert len(records) == 6
        assert "STALE_CACHED_SOURCE_SENTINEL" not in str(records)
        assert sys.modules["core.pharmacopoeia_sources"].PUBLIC_RECORDS == baseline_records

        assert sys.modules["core.bioequivalence"] is saved_be_module
        assert sys.modules["nora.evidence"] is saved_evidence_module
        assert sys.modules["nora.models"] is saved_models_module
        assert sys.modules["core.bioequivalence"].BioequivalenceResult is saved_be_class
        assert sys.modules["nora.evidence"].DocumentRecord is saved_document_class
        assert sys.modules["nora.evidence"].EvidenceAssertion is saved_assertion_class
        assert sys.modules["nora.models"].AssessmentInput is saved_model_class
        assert app.session_state["be_result"] is saved_be
        assert app.session_state["ntr_docs"][0] is saved_doc
        assert app.session_state["ntr_assertions"][0] is saved_assertion
        assert saved_doc.to_dict() == saved_doc_payload
        assert saved_assertion.to_dict() == saved_assertion_payload
    ''')


def test_internal_type_error_from_current_builder_is_not_retried_or_stripped_of_context():
    _run_isolated('''
        import core.regulatory as regulatory
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file("streamlit_app.py").run(timeout=30)
        assert not app.exception
        # Import after the first bootstrap, so this instruments the current API.
        import core.regulatory as regulatory
        calls = []
        def current_builder(compound_name, smiles, daily_dose_mg=10,
                            project_id="TXS-2026-001", analyst="Lee Young-nam", *, dosage_form=None):
            calls.append({"compound_name": compound_name, "dosage_form": dosage_form})
            raise TypeError("SYNTHETIC_INTERNAL_TYPEERROR_DO_NOT_RETRY")
        current_builder.__module__ = regulatory.__name__
        regulatory.build_harnessed_evidence_package = current_builder
        app.text_input(key="structure_search_query").set_value("caffeine").run(timeout=30)
        app.button(key="sar_name_lookup").click().run(timeout=30)
        app.button(key="structure_candidate_apply").click().run(timeout=30)
        assert len(calls) == 1, calls
        assert calls[0]["dosage_form"] == "Immediate-release tablet/capsule"
        assert len(app.exception) == 1
        assert "SYNTHETIC_INTERNAL_TYPEERROR_DO_NOT_RETRY" in app.exception[0].message
    ''')


_TEMP_APP_SETUP = textwrap.dedent('''
    import builtins
    import importlib.util
    import os
    from pathlib import Path
    import py_compile
    import runpy
    import sys
    import tempfile

    bootstrap = Path.cwd() / "runtime_bootstrap.py"
    scratch = tempfile.TemporaryDirectory()
    root = Path(scratch.name)
    (root / "core").mkdir()
    (root / "core" / "__init__.py").write_text("")
    leaf = root / "core" / "leaf.py"
    leaf.write_text("VALUE = 'old-v'\\n")
    (root / "core" / "consumer.py").write_text(
        "from .leaf import VALUE\\ndef read_value():\\n    return VALUE\\n")
    (root / "core" / "pharmacopoeia.py").write_text("SCHEMA = 'runtime-fixture.v1'\\n")
    (root / "core" / "regulatory.py").write_text(
        "from .consumer import read_value\\n"
        "PHARMACOPOEIAL_REVIEW_SCHEMA = 'runtime-fixture.v1'\\n"
        "def build_evidence_package(name, smiles, *, dosage_form=None):\\n    return read_value()\\n"
        "def build_harnessed_evidence_package(name, smiles, *, dosage_form=None):\\n    return read_value()\\n")
    app_path = root / "fixture_app.py"
    app_path.write_text(
        "import builtins\\n"
        "from core.regulatory import build_evidence_package\\n"
        "builtins.runtime_value = build_evidence_package('synthetic', 'CCO', dosage_form='Tablet')\\n"
        "builtins.runtime_app_calls = getattr(builtins, 'runtime_app_calls', 0) + 1\\n")
    sys.path.insert(0, str(root))
    def run():
        # The production entry also executes a fresh bootstrap namespace.
        runpy.run_path(str(bootstrap))["run_app"](app_path)
''')


def test_changed_leaf_refreshes_from_import_consumers_despite_stale_bytecode_and_keeps_stable_reruns():
    _run_isolated(_TEMP_APP_SETUP + textwrap.dedent('''
        py_compile.compile(str(leaf), doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.TIMESTAMP)
        original_stat = leaf.stat()
        run()
        assert builtins.runtime_value == "old-v"
        original = {name: sys.modules[name] for name in
                    ("core.leaf", "core.consumer", "core.regulatory", "core.pharmacopoeia")}
        run()
        assert all(sys.modules[name] is module for name, module in original.items())

        old_bytes = leaf.read_bytes()
        new_bytes = old_bytes.replace(b"old-v", b"new-v")
        assert len(old_bytes) == len(new_bytes)
        leaf.write_bytes(new_bytes)
        os.utime(leaf, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))
        assert leaf.stat().st_mtime_ns == original_stat.st_mtime_ns
        # Demonstrate that a normal loader really would accept the stale .pyc.
        spec = importlib.util.spec_from_file_location("synthetic_bytecode_probe", leaf)
        probe = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(probe)
        assert probe.VALUE == "old-v"

        run()
        assert builtins.runtime_value == "new-v"
        for name in ("core.leaf", "core.consumer", "core.regulatory"):
            assert sys.modules[name] is not original[name]
        assert sys.modules["core.pharmacopoeia"] is original["core.pharmacopoeia"]
        refreshed = {name: sys.modules[name] for name in original}
        run()
        assert builtins.runtime_value == "new-v"
        assert all(sys.modules[name] is module for name, module in refreshed.items())
    '''))


def test_failed_dependency_import_rolls_back_module_and_package_bindings_before_app_execution():
    _run_isolated(_TEMP_APP_SETUP + textwrap.dedent('''
        run()
        import core
        names = ("core.leaf", "core.consumer", "core.regulatory")
        original = {name: sys.modules[name] for name in names}
        assert builtins.runtime_app_calls == 1
        (root / "core" / "new_helper.py").write_text("VALUE = 'partial-import'\\n")
        leaf.write_text("from . import new_helper\\nraise RuntimeError('SYNTHETIC_IMPORT_FAILURE')\\n")
        try:
            run()
        except RuntimeError as error:
            assert "SYNTHETIC_IMPORT_FAILURE" in str(error)
        else:
            raise AssertionError("A failed import must not execute the application")
        assert builtins.runtime_app_calls == 1
        assert "core.new_helper" not in sys.modules and not hasattr(core, "new_helper")
        for name, module in original.items():
            assert sys.modules[name] is module
            assert getattr(core, name.split(".")[-1]) is module
        assert core.regulatory.build_evidence_package("synthetic", "CCO", dosage_form="Tablet") == "old-v"

        leaf.write_text("VALUE = 'new-v'\\n")
        run()
        assert builtins.runtime_app_calls == 2 and builtins.runtime_value == "new-v"
        assert all(sys.modules[name] is not original[name] for name in names)
    '''))


def test_changed_session_model_sources_require_restart_without_replacing_persisted_classes():
    _run_isolated(_TEMP_APP_SETUP + textwrap.dedent('''
        (root / "nora").mkdir()
        (root / "nora" / "__init__.py").write_text("")
        be_path, ntr_path = root / "core" / "bioequivalence.py", root / "nora" / "models.py"
        model_source = "class PersistedModel:\\n    schema = 'v1'\\n"
        be_path.write_text(model_source)
        ntr_path.write_text(model_source)
        with app_path.open("a") as handle:
            handle.write("import core.bioequivalence\\nimport nora.models\\n")
        run()
        original = {name: sys.modules[name] for name in ("core.bioequivalence", "nora.models")}
        classes = {name: module.PersistedModel for name, module in original.items()}
        persisted = {name: model() for name, model in classes.items()}
        for changed_path in (be_path, ntr_path):
            original_bytes = changed_path.read_bytes()
            changed_path.write_bytes(original_bytes.replace(b"v1", b"v2"))
            try:
                run()
            except RuntimeError as error:
                assert "session-model module changed" in str(error)
            else:
                raise AssertionError("Changed session models require an explicit server restart")
            assert builtins.runtime_app_calls == 1
            for name, module in original.items():
                assert sys.modules[name] is module and module.PersistedModel is classes[name]
                assert isinstance(persisted[name], classes[name]) and persisted[name].schema == "v1"
            changed_path.write_bytes(original_bytes)
    '''))
