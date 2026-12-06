"""Downloads the pictures of every format-2 episode WITHOUT rendering and builds PICTURES_CHECK.jpg."""
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("TK_ALLOW_MISSING_FLOW", "1")
import channel
import qa_report
import v2

u = v2.urdu_setup()
print("URDU FONT USED:", u.get("mode"), u["path"].name if u.get("path") else "NONE")
for f in sorted((HERE.parent / "episodes").glob(channel.GLOB + ".json")):
    if f.name.endswith("_old.json"): continue
    d = json.loads(f.read_text(encoding="utf-8"))
    if d.get("format") != 2: continue
    ep = f.stem
    want = [a for a in sys.argv[1:] if any(c.isdigit() for c in a)]
    if want and ep not in {channel.ep(w) for w in want}: continue
    print(f"=== {ep} ===")
    d2 = dict(d); d2.pop("rerender_v", None)      # pictures only: never touch the render markers
    v2.purge_banned(ep, d2)
    got, miss = v2.fetch_pictures(ep, d["scenes"], data=d)
    chk = qa_report.make_pictures_check(ep, d["scenes"])
    print(f"  new pictures: {got}   without picture: {miss}")
    print(f"  check sheet : {chk}")
print("\nDONE. Check PICTURES_CHECK.jpg (and SHOTLIST) before rendering. Nothing was rendered.")
