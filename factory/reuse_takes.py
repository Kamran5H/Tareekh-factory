"""Re-use recordings of an OLDER (longer) version of the same script, so a shortened script needs no new recording.

TRANSCRIBE (listen.py) and RENDER call  fill(ep)  first. For every scene of the new script that has no recording yet,
each sentence is found word for word in the old script, cut out of the old take at the quiet moment between two
sentences (short fades, no clicks) and joined into  recordings/evNNN/NN.wav .

Where the old version is kept:
    episodes/_old drafts/evNNN_*recorded*.json        the old script that was recorded
    recordings/_old evNNN*/NN.wav                       the old takes (one per old scene)
The word timings of the old takes are saved in  recordings/_old evNNN*/_heard/NN.json  (listened to only once).
A scene is built only when EVERY one of its sentences is in the old script; otherwise it must be recorded.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent


def _sources(ep):
    js = sorted((ROOT / "episodes" / "_old drafts").glob(f"{ep}_*recorded*.json"))
    dirs = sorted(d for d in (ROOT / "recordings").glob(f"_old {ep}*") if d.is_dir())
    if not js or not dirs: return None, None
    return json.loads(js[-1].read_text(encoding="utf-8")), dirs[-1]


def _load(f):
    import numpy as np, soundfile as sf
    a, sr = sf.read(str(f), dtype="float32", always_2d=True)
    return a, sr


def _heard(old_sc, i, f, a, sr, cache):
    """word timings of one old take (cached next to it)"""
    import numpy as np
    import transcribe as T
    cache.mkdir(exist_ok=True)
    cf = cache / f"{i:02d}.json"; size = f.stat().st_size
    if cf.exists():
        try:
            d = json.loads(cf.read_text(encoding="utf-8"))
            if d.get("size") == size: return d
        except Exception: pass
    m = a.mean(1)
    if sr != 48000:
        from scipy.signal import resample_poly
        m = resample_poly(m, 48000, sr).astype(np.float32)
    print(f"    listening to old take {i:02d} ...", flush=True)
    heard = T.hear(m, old_sc["narration_ur"])
    toks, n = T.align(old_sc, heard)
    d = {"size": size, "n": n, "tokens": toks}
    cf.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d


def _quietest(a, sr, t0, t1):
    if t1 - t0 < 0.04: return (t0 + t1) / 2
    m = a.mean(1); hop, win = int(0.01 * sr), int(0.02 * sr)
    best, bt = None, (t0 + t1) / 2
    for s in range(int(t0 * sr), int(t1 * sr) - win, hop):
        e = float((m[s:s + win] ** 2).mean())
        if best is None or e < best: best, bt = e, (s + win / 2) / sr
    return bt


def _cut(a, sr, d, j):
    total = len(a) / sr; span = {}
    for _w, t0, t1, jj, _ in d["tokens"]:
        lo, hi = span.get(jj, (t0, t1)); span[jj] = (min(lo, t0), max(hi, t1))
    if j not in span: return None
    prev = max([span[k][1] for k in span if k < j], default=0.0)
    nxt = min([span[k][0] for k in span if k > j], default=total)
    s0, s1 = span[j]
    start = 0.0 if j == 0 else _quietest(a, sr, max(prev, s0 - 1.2), s0)
    end = total if j == d["n"] - 1 else _quietest(a, sr, s1, min(nxt, s1 + 1.2))
    return a[int(start * sr):int(end * sr)].copy()


def fill(ep, scenes):
    """Build missing scene recordings of ep from the old takes. Returns the scene numbers that were built."""
    old, odir = _sources(ep)
    rec = ROOT / "recordings" / ep
    missing = [k for k in range(1, len(scenes) + 1) if not (rec / f"{k:02d}.wav").exists()]
    if not old or not missing: return []
    import numpy as np, soundfile as sf
    import transcribe as T
    where = {}
    for i, s in enumerate(old["scenes"], 1):
        if (odir / f"{i:02d}.wav").exists():
            for j, x in enumerate(T.split_sentences(s["narration_ur"])): where.setdefault(x.strip(), (i, j))
    plan = {}
    for k in missing:
        sents = [x.strip() for x in T.split_sentences(scenes[k - 1].get("narration_ur", ""))]
        if sents and all(x in where for x in sents): plan[k] = [where[x] for x in sents]
    if not plan: return []
    print(f"  Re-using your earlier recordings for scene(s) {', '.join(map(str, plan))} (no need to record them again) ...", flush=True)
    rec.mkdir(parents=True, exist_ok=True)
    takes, built = {}, []
    for k, pieces in plan.items():
        parts, sr0, ok = [], None, True
        for i, j in pieces:
            if i not in takes:
                a, sr = _load(odir / f"{i:02d}.wav")
                takes[i] = (a, sr, _heard(old["scenes"][i - 1], i, odir / f"{i:02d}.wav", a, sr, odir / "_heard"))
            a, sr, d = takes[i]; sr0 = sr0 or sr
            seg = _cut(a, sr, d, j)
            if seg is None or sr != sr0: ok = False; break
            f = min(int(0.012 * sr), len(seg) // 2)
            if f:
                ramp = np.linspace(0, 1, f, dtype=np.float32)[:, None]
                seg[:f] *= ramp; seg[-f:] *= ramp[::-1]
            parts.append(seg)
        if not ok:
            print(f"    scene {k}: one sentence was not heard clearly in the old take - please record scene {k}", flush=True)
            continue
        out = np.concatenate(parts)
        tmp = rec / f"{k:02d}.tmp.wav"
        sf.write(str(tmp), out, sr0, subtype="PCM_16"); tmp.replace(rec / f"{k:02d}.wav")
        print(f"    scene {k}: built from your old takes ({len(out) / sr0:.0f} s)", flush=True)
        built.append(k)
    return built
