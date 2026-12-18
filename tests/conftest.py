"""The plugin is a package of ePiframe's plugins folder: here it is
``calendar_ePiframe`` whatever the name of the checkout folder. The tests run in
the time zone of a frame (it changes at the end of March and October)."""

import importlib.machinery
import importlib.util
import os
import sys
import time
from pathlib import Path

import pytest

from epiframe.config import paths

PACKAGE = "calendar_ePiframe"
ROOT = Path(__file__).resolve().parent.parent

if PACKAGE not in sys.modules:
    spec = importlib.machinery.ModuleSpec(PACKAGE, None, is_package=True)
    spec.submodule_search_locations = [str(ROOT)]
    sys.modules[PACKAGE] = importlib.util.module_from_spec(spec)

os.environ["TZ"] = "Europe/Warsaw"
time.tzset()


@pytest.fixture(autouse=True)
def problems_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """``report_problem()`` writes to ePiframe's data folder: a file of the test."""
    problems = str(tmp_path / "plugin_problems.json")
    monkeypatch.setattr(paths, "PLUGIN_PROBLEMS_FILE", problems)
