"""Where the folders are.

Two layouts work:
  * classic  (Sibghat's laptop):   <factory>/Flow, <factory>/Ready to Upload, <factory>/Phone recordings
  * simple   (Google Drive):       <top>/_factory = the code, and the folders you work with sit next to it:
                                   <top>/Flow pictures and videos, <top>/Ready to Upload, <top>/Phone recordings
The simple layout is used when the code folder is called "_factory" and "START HERE.txt" sits next to it.
TK_WORK = a fast scratch folder for temporary files (Colab: /content/work).
"""
import os, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIMPLE = ROOT.name == "_factory" and (ROOT.parent / "START HERE.txt").exists()
TOP = ROOT.parent if SIMPLE else ROOT

FLOW = TOP / "Flow pictures and videos" if SIMPLE else ROOT / "Flow"
READY = TOP / "Ready to Upload"
PHONE = TOP / "Phone recordings"
WORK = Path(os.environ["TK_WORK"]) if os.environ.get("TK_WORK") else (
    Path(tempfile.gettempdir()) / "ev_work" if SIMPLE else ROOT / "factory" / "_work"
)
