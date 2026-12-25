"""Reads FLOW FOLDER/evNNN/PROMPTS.txt and puts the Flow shots into episodes/evNNN.json.

Accepts any count of prompts (the plan is 10-14 outputs: 6-9 IMAGE + 4-5 VIDEO; older videos have 20).
Each prompt header must name the scene and the sentence:
    === 07 | IMAGE | scene 5 | sentence 4 | when you say: ...
Optional cold-open header is also supported:
    === 01 | VIDEO | cold_open | secs 4 | ...
Used by AI HELP (answers from any AI) and by RENDER (if the episode has no Flow shots yet).
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paths

HEAD = re.compile(r"^===\s*(\d+)\s*\|\s*(IMAGE|VIDEO)\s*\|\s*scene\s*(\d+)\s*\|\s*(?:sentence|at)\s*(\d+)", re.I | re.M)
COLD_HEAD = re.compile(r"^===\s*(\d+)\s*\|\s*(IMAGE|VIDEO)\s*\|\s*cold[_\s-]*open(?:\s*\|\s*secs?\s*(\d+(?:\.\d+)?))?", re.I | re.M)


def read_prompts(ep):
    f = paths.FLOW / ep / "PROMPTS.txt"
    if not f.exists(): return []
    return [(int(n), k.upper(), int(s), int(j)) for n, k, s, j in HEAD.findall(f.read_text(encoding="utf-8"))]


def read_cold_open(ep):
    f = paths.FLOW / ep / "PROMPTS.txt"
    if not f.exists(): return None
    m = COLD_HEAD.search(f.read_text(encoding="utf-8"))
    if not m: return None
    return {"flow": int(m.group(1)), "secs": float(m.group(3)) if m.group(3) else 4.0}


def add_flow_shots(ep, data, force=False):
    """Inserts {"flow": N, "at": sentence} for any number of prompts in PROMPTS.txt.
    For Scene 1 sentence 1, places the Flow shot at the front so opening timing is protected.
    Returns how many were added."""
    items = read_prompts(ep)
    co = read_cold_open(ep)
    if not items and not co: return 0
    has = any(sh.get("flow") is not None for sc in data["scenes"] for sh in sc.get("shots", []))
    if has and not force: return 0
    # Freeze the picture names (01a, 01b ...) BEFORE inserting: otherwise every later shot of the scene gets a new
    # letter, the Shorts' "image": "05b" points at another picture, and an old downloaded 05c.jpg is reused wrongly.
    for si, sc in enumerate(data["scenes"], 1):
        for k, x in enumerate(sc.get("shots", [])):
            if isinstance(x, dict) and x.get("flow") is None:
                x.setdefault("img", f"{si:02d}{chr(97 + k)}")
    for sc in data["scenes"]: sc["shots"] = [x for x in sc.get("shots", []) if x.get("flow") is None]
    if co and (force or not data.get("cold_open")):
        data["cold_open"] = co
    n_added = 0
    for n, kind, s, j in sorted(items):
        if not 1 <= s <= len(data["scenes"]): print(f"  prompt {n:02d}: there is no scene {s} - skipped"); continue
        sh = data["scenes"][s - 1].setdefault("shots", [])
        if s == 1 and j <= 1:
            sh.insert(0, {"flow": n, "at": 1, "img": f"{s:02d}f{n:02d}"})
        else:
            pos = max([i + 1 for i, x in enumerate(sh) if (x.get("at") or 0) <= j] or [0])
            sh.insert(pos, {"flow": n, "at": j, "img": f"{s:02d}f{n:02d}"})
        n_added += 1
    return n_added


def ensure(ep_file):
    """RENDER calls this: an episode without Flow shots gets them from PROMPTS.txt."""
    ep_file = Path(ep_file); ep = ep_file.stem
    data = json.loads(ep_file.read_text(encoding="utf-8"))
    if data.get("format") != 2: return 0
    k = add_flow_shots(ep, data)
    if k:
        ep_file.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"  {ep}: {k} Google Flow shots placed from PROMPTS.txt")
    return k
