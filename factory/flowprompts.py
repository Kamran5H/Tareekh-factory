"""Reads FLOW FOLDER/tkNNN/PROMPTS.txt and puts the Flow shots into episodes/tkNNN.json.

Each prompt header must name the scene and the sentence:
    === 07 | IMAGE | scene 5 | sentence 4 | when you say: ...
Used by AI HELP (answers from any AI) and by RENDER (if the episode has no Flow shots yet).
"""
import json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import paths

HEAD = re.compile(r"^===\s*(\d+)\s*\|\s*(IMAGE|VIDEO)\s*\|\s*scene\s*(\d+)\s*\|\s*(?:sentence|at)\s*(\d+)", re.I | re.M)


def read_prompts(ep):
    f = paths.FLOW / ep / "PROMPTS.txt"
    if not f.exists(): return []
    return [(int(n), k.upper(), int(s), int(j)) for n, k, s, j in HEAD.findall(f.read_text(encoding="utf-8"))]


def add_flow_shots(ep, data, force=False):
    """Inserts {"flow": N, "at": sentence} after the shots with at <= sentence. Returns how many were added."""
    items = read_prompts(ep)
    if not items: return 0
    has = any(sh.get("flow") is not None for sc in data["scenes"] for sh in sc.get("shots", []))
    if has and not force: return 0
    for sc in data["scenes"]: sc["shots"] = [x for x in sc.get("shots", []) if x.get("flow") is None]
    n_added = 0
    for n, kind, s, j in sorted(items):
        if not 1 <= s <= len(data["scenes"]): print(f"  prompt {n:02d}: there is no scene {s} - skipped"); continue
        sh = data["scenes"][s - 1].setdefault("shots", [])
        pos = max([i + 1 for i, x in enumerate(sh) if (x.get("at") or 0) <= j] or [0])
        sh.insert(pos, {"flow": n, "at": j}); n_added += 1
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
