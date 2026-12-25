"""Pacing: no still picture, map or card stays on the screen longer than 8 seconds (rule of 25 Dec 2026).

RENDER calls split_holds() after it knows how long every shot is. A longer hold is cut into equal parts:
  map   -> the map, then an animation step (the map moves in on one place), then a picture of the story
  still -> the picture, then a second picture, then the first one again ...
  card  -> the card, then pictures
  video -> a Flow clip plays (slowed 1.6x at most); if its last frame would stay frozen for more than 2 s, a picture follows
The second pictures come from the same scene first, then the Flow shots of the scenes next to it. Nothing is downloaded here.
long_holds() finds what is still too long, for CHECK - report.txt.
"""
import math

HOLD_MAX_S = 8.0           # on the screen, cross-fade included
VIDEO_SLOW = 1.6           # v2.video_clip slows a clip at most this much, then holds the last frame
FREEZE_OK_S = 2.0
OPENING_S = 60.0           # a hold over 8 s that starts in the first minute is an ERROR


def _key(s):
    return s.get("_hold") or s["stem"]


def split_holds(shots, vis, spare=(), fps=30, xf=15, video_s=lambda stem: None, map_step=lambda spec, n: None,
                ready=lambda stem: True):
    """shots + vis (frames of each) -> (new shots, new vis) with the same total.
    spare    = pictures of other scenes, best first (shot dicts)
    video_s  = stem -> length of its video in seconds, None when the shot is a picture
    map_step = (map spec, 1, 2 ...) -> the spec of that animation step, or None
    ready    = stem -> True when the picture file is really there"""
    limit = int(HOLD_MAX_S * fps) - xf
    src, frames = [], []
    for s, v in zip(shots, (int(x) for x in vis)):               # the same picture several times in a row is ONE hold
        if src and _key(src[-1]) == _key(s) and video_s(s["stem"]) is None and not s.get("map") and frames[-1] + v > limit:
            frames[-1] += v
        else: src.append(s); frames.append(v)
    used, out, dur = {}, [], []

    def picture(k, last):
        """The best other picture for a hold in shot k: least used, then stills before videos, then nearest (earlier first).
        A real photo of another scene ("_proof") only when everything else was already shown three times."""
        around = [src[j] for j in range(k - 1, -1, -1)] + list(spare) + [src[j] for j in range(k + 1, len(src))]
        avoid = {last, src[k + 1]["stem"] if k + 1 < len(src) else None}
        ok = [(used.get(p["stem"], 0) + (3 if p.get("_proof") else 0), video_s(p["stem"]) is not None, n, p) for n, p in enumerate(around)
              if not p.get("map") and not p.get("card") and p["stem"] not in avoid and ready(p["stem"])]
        if not ok: return None
        p = min(ok, key=lambda x: x[:3])[3]; used[p["stem"]] = used.get(p["stem"], 0) + 1
        return dict(p, _again=True, _filler=True, sketch=False)

    for k, (s, v) in enumerate(zip(src, frames)):
        have = video_s(s["stem"]) if not s.get("map") else None
        if have is not None:
            moving = int(have * VIDEO_SLOW * fps)
            if have <= 0 or v <= moving + FREEZE_OK_S * fps: out.append(s); dur.append(v); continue
            parts, sizes, rest = [s], [moving], v - moving
            n = math.ceil(rest / limit); sizes += [rest // n] * n; sizes[-1] += rest - rest // n * n
        elif v <= limit: out.append(s); dur.append(v); continue
        else:
            n = math.ceil(v / limit); parts = [s]; sizes = [v // n] * n; sizes[-1] += v - v // n * n
        step = 0
        for q in range(1, len(sizes)):
            last, new = _key(parts[-1]), None
            if s.get("map") and q % 2 == 1:
                step += 1; spec = map_step(s["map"], step)
                if spec: new = dict(s, map=spec, _again=True, _hold=f"{s['stem']}#{step}")
            if new is None and not s.get("map") and not s.get("card") and have is None and q % 2 == 0 and last != _key(s):
                new = dict(s, _again=True)                       # A, B, A, B ...
            new = new or picture(k, last)
            if new is None and s.get("map"):
                step += 1; spec = map_step(s["map"], step)
                if spec: new = dict(s, map=spec, _again=True, _hold=f"{s['stem']}#{step}")
            if new is None:                                      # nothing else to show: the hold stays (the report says so)
                sizes[len(parts) - 1] += sum(sizes[q:]); break
            parts.append(new)
        out += parts; dur += sizes[:len(parts)]
    return out, dur


def frozen_s(dur_s, have_s):
    """How long the last frame of a video stays still."""
    return max(0.0, dur_s - (have_s or 0) * VIDEO_SLOW)


def long_holds(shot_log):
    """[{scene, stem, start_s, dur_s, motion, level}] for everything that stands longer than 8 s. level: ERROR / WARNING."""
    runs = []
    for s in shot_log:
        video = s.get("motion") in ("flow_video", "video")
        d = s.get("still_s", 0.0) if video else s["dur_s"]
        start = s["start_s"] + (s["dur_s"] - d if video else 0)
        key = (s["scene"], s.get("hold") or s["stem"], video)
        if runs and not video and runs[-1]["key"] == key: runs[-1]["dur_s"] += d
        else: runs.append(dict(key=key, scene=s["scene"], stem=s["stem"], start_s=start, dur_s=d, motion="frozen video" if video else s["motion"]))
    return [dict(r, level="ERROR" if r["start_s"] < OPENING_S else "WARNING") for r in runs if r["dur_s"] > HOLD_MAX_S + 0.05]
