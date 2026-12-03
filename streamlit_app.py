"""Canonical entry point with source-aware deployment refresh."""
from pathlib import Path
import runpy
import sys

_root = Path(__file__).resolve().parent
if str(_root) in sys.path:
    sys.path.remove(str(_root))
sys.path.insert(0, str(_root))
_bootstrap = runpy.run_path(str(_root / "runtime_bootstrap.py"))
_bootstrap["run_app"](_root / "toxiscope_app.py")
