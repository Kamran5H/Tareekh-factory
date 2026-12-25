"""RETENTION: which words were spoken when viewers left?

    python factory/retention.py 2 "1:12, 3:40"      (times from YouTube Studio > Analytics > Engagement > retention graph)

Prints the scene, the sentence and the words at each time of the FINISHED video.
RENDER saves the times in  Ready to Upload/evNNN/timeline.json . For ev001 (made before that) they are read from its
Urdu subtitle file. Nothing is changed or uploaded.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel  # noqa: E402
import paths  # noqa: E402

ROOT = HERE.parent


def mmss(t):
    t = max(0, int(t)); return f"{t // 60}:{t % 60:02d}"


# ----------------------------------------------------------------------------- written by RENDER
def scene_rows(i, sc, heard, starts, voice_start, voice_s):
    """The sentences of one scene with their times in the final video.
    heard = result of transcribe.scene_text (None = no transcript: script words); starts = sentence starts inside the scene."""
    from transcribe import split_sentences
    script = split_sentences(sc.get("narration_ur", ""))
    en = [a or b for a, b in zip((sc.get("spoken_en") or []) + [""] * len(script), (sc.get("subtitle_en") or []) + [""] * len(script))] \
        if isinstance(sc.get("subtitle_en"), list) else []
    rows = []
    for j in range(len(starts)):
        words = [[t[0], round(voice_start + t[1], 2), round(voice_start + t[2], 2)] for t in (heard or {}).get("tokens", []) if t[3] == j]
        if heard and not words: continue                              # a sentence he did not say
        end = words[-1][2] if words else voice_start + (starts[j + 1] if j + 1 < len(starts) else voice_s)
        rows.append({"scene": i, "sentence": j + 1, "start": round(voice_start + starts[j], 2), "end": round(end, 2),
                     "text": " ".join(w[0] for w in words) or (script[j] if j < len(script) else ""),
                     "en": en[j] if j < len(en) else "", "words": words})
    return rows


def save(out_dir, ep, seconds, rows, shot_log):
    shots = [{"start": round(s["start_s"], 2), "end": round(s["start_s"] + s["dur_s"], 2), "scene": s["scene"], "picture": s["stem"], "kind": s["motion"]}
             for s in shot_log]
    f = Path(out_dir) / "timeline.json"
    f.write_text(json.dumps({"ep": ep, "seconds": round(seconds, 2), "sentences": rows, "shots": shots}, ensure_ascii=False, indent=1), encoding="utf-8")
    return f


# ----------------------------------------------------------------------------- read again
def _from_subtitles(ep):
    """An older video without timeline.json: the Urdu subtitles are the sentences in order, so they give every time."""
    from transcribe import split_sentences
    srt = paths.READY / ep / f"{ep}_subtitles_Urdu.srt"; jf = ROOT / "episodes" / f"{ep}.json"
    if not srt.exists() or not jf.exists(): return None
    sec = lambda s: sum(float(x) * k for x, k in zip(s.replace(",", ".").split(":"), (3600, 60, 1)))
    cues = [(sec(a), sec(b), t.strip()) for a, b, t in re.findall(r"([\d:,]+) --> ([\d:,]+)\s*\n(.*?)(?:\n\s*\n|\Z)", srt.read_text(encoding="utf-8"), re.S)]
    rows, k = [], 0
    for i, sc in enumerate(json.loads(jf.read_text(encoding="utf-8"))["scenes"], 1):
        script = split_sentences(sc.get("narration_ur", "")); sp = sc.get("spoken_ur") or []; en = sc.get("spoken_en") or sc.get("subtitle_en") or []
        for j, s in enumerate(script):
            text = (sp[j] if j < len(sp) and sp[j] else s); left = len(text.split()); words = []
            while k < len(cues) and left > 0:
                words.append([cues[k][2], cues[k][0], cues[k][1]]); left -= len(cues[k][2].split()); k += 1
            if words: rows.append({"scene": i, "sentence": j + 1, "start": words[0][1], "end": words[-1][2], "text": text,
                                   "en": en[j] if j < len(en) else "", "words": words})
    rep = paths.READY / ep / "CHECK - report.txt"
    m = re.search(r"^Length\s*:.*\(([\d.]+) s\)", rep.read_text(encoding="utf-8"), re.M) if rep.exists() else None
    return {"ep": ep, "seconds": float(m.group(1)) if m else (cues[-1][1] if cues else 0), "sentences": rows, "shots": []}


def load(ep):
    f = paths.READY / ep / "timeline.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else _from_subtitles(ep)


def parse_times(text):
    """'1:12, 3:40' -> [72.0, 220.0]   (also 1:02:03 and plain seconds)"""
    return [float(sum(int(x) * 60 ** k for k, x in enumerate(reversed(t.split(":"))))) for t in re.findall(r"\d+(?::\d{1,2}){0,2}", text or "")]


def at(tl, t):
    """What happens at second t: dict(kind = words / pause / end, row, prev, words, shot)."""
    rows = tl["sentences"]; res = {"t": t, "row": None, "prev": None, "words": "", "shot": None}
    if tl.get("seconds") and t > tl["seconds"] + 0.5: return dict(res, kind="end")
    res["shot"] = next((s for s in tl.get("shots", []) if s["start"] <= t < s["end"]), None)
    now = [n for n, r in enumerate(rows) if r["start"] <= t]
    if now and (t < rows[now[-1]]["end"] or (now[-1] + 1 < len(rows) and rows[now[-1] + 1]["start"] - rows[now[-1]]["end"] < 1.0)):
        n = now[-1]; r = rows[n]
        near = [w[0] for w in r["words"] if w[2] > t - 1.5 and w[1] < t + 1.5]
        return dict(res, kind="words", row=r, prev=rows[n - 1] if n else None, words=" ".join(near))
    n = now[-1] + 1 if now else 0                                        # cold open, chapter card or a pause
    return dict(res, kind="pause", row=rows[n] if n < len(rows) else None, prev=rows[n - 1] if n else None)


def report(ep, times):
    tl = load(ep)
    if not tl: return [f"{ep}: no finished video found (Ready to Upload / {ep}). Run RENDER first."]
    out = [f"{ep}  -  finished video {mmss(round(tl['seconds']))} long",
           "(If YouTube shows another length, you uploaded another cut and these times do not fit.)"]
    for t in times:
        x = at(tl, t); r = x["row"]; out += ["", f"=== {mmss(t)} " + "=" * 40]
        if x["kind"] == "end": out.append("  This is after the end of the video."); continue
        if x["kind"] == "pause":
            out.append("  Nobody speaks here (opening shot, chapter card or pause)" + (f". Next: scene {r['scene']}, sentence {r['sentence']}" if r else ""))
        else:
            out.append(f"  Scene {r['scene']}, sentence {r['sentence']}   ({mmss(r['start'])} - {mmss(r['end'])})")
            if x["words"]: out.append(f"  Words at this moment : {x['words']}")
        if r:
            out.append(f"  Whole sentence       : {r['text']}")
            if r.get("en"): out.append(f"  In English           : {r['en']}")
        if x["prev"]: out.append(f"  Just before it       : {x['prev']['text']}")
        if x["shot"]: out.append(f"  On the screen        : {x['shot']['picture']} ({x['shot']['kind']}, since {mmss(x['shot']['start'])})")
    return out + ["", "Viewers usually leave because of the 5-10 seconds BEFORE the drop: look at 'Just before it' too."]


def main():
    a = sys.argv[1:]; ep = channel.ep(a[0]) if a else ""
    if not ep: print(__doc__); return 1
    times = parse_times(" ".join(a[1:]))
    if not times: print("  Type the times like this:  1:12, 3:40"); return 1
    print("\n" + "\n".join("  " + x for x in report(ep, times))); return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
