"""Refresh changed callable modules before Streamlit runs the application.

The entry point executes this file with runpy, so a deployment cannot leave the
guard itself cached. Session-bearing model modules keep their class identities.
"""
from __future__ import annotations

import ast
from contextlib import contextmanager
import hashlib
import importlib
import importlib.abc
import importlib.util
import inspect
from pathlib import Path
import runpy
import sys
import threading
from types import FunctionType, ModuleType


_INITIAL_REFRESH = {
    "core.compendial", "core.degradation", "core.harness", "core.regulatory",
    "core.pharmacopoeia", "core.pharmacopoeia_sources",
}
_MISSING = object()


def _sources(root):
    result = {}
    for package in ("core", "presentation", "nora"):
        for path in sorted((root / package).rglob("*.py")):
            if path.name == "__init__.py":
                continue
            name = ".".join(path.relative_to(root).with_suffix("").parts)
            payload = path.read_bytes()
            result[name] = (path.resolve(), payload, hashlib.sha256(payload).hexdigest())
    for name in ("ntr_bridge", "ntr_panel"):
        path = root / (name + ".py")
        if path.is_file():
            payload = path.read_bytes()
            result[name] = (path.resolve(), payload, hashlib.sha256(payload).hexdigest())
    return result


def _protected(name):
    return name in {"core.bioequivalence", "core.evidence"} or name.startswith("nora.")


def _owned_module(name, source):
    module = sys.modules.get(name)
    location = getattr(module, "__file__", None)
    return module if location and Path(location).resolve() == source[0] else None


def _dependencies(name, source, known, module=None):
    result = set()
    package = name.rpartition(".")[0]
    for node in ast.walk(ast.parse(source[1], filename=str(source[0]))):
        if isinstance(node, ast.Import):
            result.update(alias.name for alias in node.names if alias.name in known)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = importlib.util.resolve_name("." * node.level + base, package)
            if base in known:
                result.add(base)
            result.update(base + "." + alias.name for alias in node.names if base + "." + alias.name in known)
    # Old from-import aliases can name a dependency removed from the new file.
    for value in vars(module).values() if module is not None else ():
        owner = value.__name__ if isinstance(value, ModuleType) else value.__module__ if isinstance(value, (FunctionType, type)) else None
        if owner in known and owner != name:
            result.add(owner)
    return result


class _SourceLoader(importlib.abc.Loader):
    def __init__(self, path, payload):
        self.path, self.payload = path, payload

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        exec(compile(self.payload, str(self.path), "exec", dont_inherit=True), module.__dict__)


class _SourceFinder(importlib.abc.MetaPathFinder):
    def __init__(self, sources):
        self.sources = sources

    def find_spec(self, fullname, path=None, target=None):
        source = self.sources.get(fullname)
        if source is None or _protected(fullname):
            return None
        return importlib.util.spec_from_file_location(fullname, source[0], loader=_SourceLoader(source[0], source[1]))


@contextmanager
def _fresh_imports(sources):
    finder = _SourceFinder(sources)
    sys.meta_path.insert(0, finder)
    try:
        yield
    finally:
        sys.meta_path.remove(finder)


def _replace_modules(names, loaded, sources):
    previous = {name: loaded[name] for name in names}
    attributes = {}
    before = set(sys.modules)
    for name, module in previous.items():
        parent_name, _, child = name.rpartition(".")
        parent = sys.modules.get(parent_name)
        attributes[name] = (parent, child, getattr(parent, child, _MISSING))
        sys.modules.pop(name, None)
        if parent is not None and getattr(parent, child, None) is module:
            delattr(parent, child)
    try:
        for name in sorted(names):
            importlib.import_module(name)
    except BaseException:
        for name in set(sys.modules) - before:
            if name in sources and not _protected(name):
                module = sys.modules.pop(name)
                parent_name, _, child = name.rpartition(".")
                parent = sys.modules.get(parent_name)
                if parent is not None and getattr(parent, child, None) is module:
                    delattr(parent, child)
        sys.modules.update(previous)
        for parent, child, value in attributes.values():
            if parent is not None:
                if value is _MISSING:
                    if hasattr(parent, child):
                        delattr(parent, child)
                else:
                    setattr(parent, child, value)
        raise


def _check_assessment_api(root):
    regulatory = importlib.import_module("core.regulatory")
    if Path(regulatory.__file__).resolve() != root / "core" / "regulatory.py":
        raise RuntimeError("The assessment module is outside this application checkout; restart the application server.")
    for name in ("build_evidence_package", "build_harnessed_evidence_package"):
        parameters = inspect.signature(getattr(regulatory, name)).parameters
        if "dosage_form" not in parameters and not any(item.kind == inspect.Parameter.VAR_KEYWORD for item in parameters.values()):
            raise RuntimeError("The assessment API is older than the active application; restart the application server.")
    schema = importlib.import_module("core.pharmacopoeia").SCHEMA
    if regulatory.PHARMACOPOEIAL_REVIEW_SCHEMA != schema:
        raise RuntimeError("The assessment and source-review schemas do not match; restart the application server.")


def run_app(app_path):
    """Run one coherent source generation; do not retry assessment exceptions."""
    app_path = Path(app_path).resolve()
    root = app_path.parent
    state_key = "_toxiguard_runtime_" + hashlib.sha256(str(root).encode()).hexdigest()[:20]
    state = sys.modules.get(state_key)
    if state is None:
        candidate = ModuleType(state_key)
        candidate.lock = threading.RLock()
        candidate.fingerprints = None
        state = sys.modules.setdefault(state_key, candidate)
    with state.lock:
        sources = _sources(root)
        fingerprints = {name: source[2] for name, source in sources.items()}
        loaded = {name: module for name, source in sources.items() if (module := _owned_module(name, source)) is not None}
        if state.fingerprints is None:
            changed = _INITIAL_REFRESH & loaded.keys()
        else:
            changed = {name for name in loaded if state.fingerprints.get(name) != fingerprints[name]}
            if any(_protected(name) for name in changed):
                raise RuntimeError("A session-model module changed. Restart the application server before loading the new model code.")
        dependencies = {name: _dependencies(name, sources[name], sources, module) for name, module in loaded.items()}
        affected = set(changed)
        while True:
            importers = {name for name, names in dependencies.items() if names & affected}
            additions = importers - affected
            if not additions:
                break
            if any(_protected(name) for name in additions):
                raise RuntimeError("A session-model dependency changed. Restart the application server before loading the new model code.")
            affected.update(additions)
        with _fresh_imports(sources):
            _replace_modules(affected, loaded, sources)
            _check_assessment_api(root)
            state.fingerprints = fingerprints
            runpy.run_path(str(app_path), run_name="__main__")
