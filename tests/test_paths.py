"""paths.py must pick the right folders in both layouts (Drive "_factory" and a plain git checkout / GitHub CI)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "factory"))

from paths import FLOW, PHONE, READY, ROOT, SIMPLE, TOP, WORK


def test_layout_matches_folder():
    drive = ROOT.name == "_factory" and (ROOT.parent / "START HERE.txt").exists()
    assert SIMPLE is drive
    assert TOP == (ROOT.parent if drive else ROOT)


def test_folders():
    assert FLOW == (TOP / "Flow pictures and videos" if SIMPLE else ROOT / "Flow")
    assert READY == TOP / "Ready to Upload"
    assert PHONE == TOP / "Phone recordings"


def test_work_dir_is_a_path():
    assert isinstance(WORK, Path)
