"""Where does a video stand, and what is the ONE next step?  Used by the Studio window, AI HELP and the Colab RENDER box.

The four steps:  record -> flow -> video -> publish.  No TRANSCRIBE step: RENDER listens to the voice by itself, and the
Flow prompts are written together with the script (he reads the script exactly).
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
import channel
import flowprompts
import paths

MEDIA = (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".webm", ".m4v")


def episodes():
    return sorted(f.stem for f in (ROOT / "episodes").glob(channel.GLOB + ".json") if channel.is_ep(f.stem))


def number(ep):
    return int(re.sub(r"[^0-9]", "", ep[len(channel.PREFIX):]))


def _flow_there(folder, n):
    return any((folder / f"{s}{x}").exists() for s in (f"{n:02d}", str(n)) for x in MEDIA)


def status(ep):
    data = json.loads((ROOT / "episodes" / f"{ep}.json").read_text(encoding="utf-8"))
    rec, flow, ready = ROOT / "recordings" / ep, paths.FLOW / ep, paths.READY / ep
    total = len(data.get("scenes", []))
    to_record = [i for i in range(1, total + 1) if not (rec / f"{i:02d}.wav").exists()]
    shorts = data.get("shorts", [])
    shorts_done = sum(all((rec / f"short{k}" / f"{i:02d}.wav").exists() for i in range(1, len(s.get("scenes", [])) + 1))
                      for k, s in enumerate(shorts, 1))
    cold = flowprompts.read_cold_open(ep)
    want = sorted({p[0] for p in flowprompts.read_prompts(ep)} | ({cold["flow"]} if cold else set()))
    s = {"ep": ep, "num": number(ep), "title": data.get("title", ""), "scenes": total, "to_record": to_record,
         "shorts": len(shorts), "shorts_done": shorts_done, "prompts": len(want),
         "flow_missing": [n for n in want if not _flow_there(flow, n)],
         "video": ready.exists() and any(ready.glob("*.mp4")), "published": (ready / "published.json").exists()}
    s["step"] = ("done" if s["published"] else "publish" if s["video"] else "record" if to_record
                 else "prompts" if not want else "flow" if s["flow_missing"] else "video")
    return s


def pick_render():
    """(video for Colab's RENDER box when no number was typed, message). The oldest recorded video that is not made yet."""
    al = [status(e) for e in episodes()]; todo = [s for s in al if not s["published"]]
    ready = [s for s in todo if not s["to_record"]]
    new = [s for s in ready if not s["video"]]
    if new: return new[0]["ep"], f"Video {new[0]['num']}: {new[0]['title']}"
    if ready: return ready[-1]["ep"], f"Video {ready[-1]['num']} is already made (tick MAKE_AGAIN to make it new)."
    part = [s for s in todo if len(s["to_record"]) < s["scenes"]]
    if part: return None, (f"Video {part[0]['num']}: these scenes are not in Google Drive yet: {', '.join(map(str, part[0]['to_record']))}. "
                           "Record them, or wait until Google Drive on the laptop has finished uploading.")
    return None, "No recorded video found in Google Drive yet. Record first, then wait until Google Drive has finished uploading."
