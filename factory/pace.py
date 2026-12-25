"""The length and story numbers every checker uses (one place), and the tool that measures Kamran's real speaking speed.

    python factory/pace.py 1        measure video 1 (TRANSCRIPT.txt + transcript.json + CHECK - report.txt)

Measured on ev001 (25 Dec 2026): 1,797 words spoken in 12:31 of voice = 144 words per minute while speaking,
and 1,758 script words in a 12:55 video = 136 script words per finished minute (chapter cards, pauses, cold open included).
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel  # noqa: E402

ROOT = HERE.parent
SPOKEN_WPM = 144                 # while he is speaking: used for the length of one scene
VIDEO_WPM = 136                  # script words per minute of FINISHED video: used for the length of the whole video

MIN_MINUTES, MAX_MINUTES = 6.5, 8.5                          # outside = ERROR
MIN_WORDS, MAX_WORDS = round(MIN_MINUTES * VIDEO_WPM), round(MAX_MINUTES * VIDEO_WPM)     # 884 / 1156
AIM_WORDS = "950-1,090"                                      # 7-8 minutes
MIN_SCENES, MAX_SCENES = 7, 9
MIN_SENTENCES, MAX_SENTENCES = 5, 8
HOOK_SECONDS, SCENE_SECONDS = 45, 75                         # scene 1 / any scene longer than this = warning
MAX_CHAPTERS = 5
TITLE_CHARS, THUMB_WORDS = 60, 3
FLOW_TOTAL, FLOW_IMAGES, FLOW_VIDEOS = (10, 14), (6, 9), (4, 5)

RULES_DATE = "2026-12-25"        # the 7-8 minute / one-story rules started on this day


def is_finished(ep):
    """True for an episode that was already in TOPICS_DONE.txt before the new rules (ev001): the new length and story
    checks skip it. The DATE decides, not just the line: a new script gets its line on the day it is written
    (AI HELP > SAVE does it before the check), so 'is listed' alone would switch the checks off for every new video."""
    f = ROOT / "TOPICS_DONE.txt"
    if not f.exists(): return False
    for ln in f.read_text(encoding="utf-8").splitlines():
        if re.match(re.escape(str(ep)) + r"\s*\|", ln.strip()):
            d = re.search(r"\d{4}-\d{2}-\d{2}", ln.rsplit("|", 1)[-1])
            return bool(d and d.group(0) < RULES_DATE)
    return False


def n_words(text):
    return len((text or "").split())


def spoken_seconds(text):
    return n_words(text) / SPOKEN_WPM * 60


def mmss(sec):
    s = int(round(sec)); return f"{s // 60}:{s % 60:02d}"


def measure(ep):
    """Reads the transcript and the render report of one episode. Returns a dict, or raises FileNotFoundError."""
    import paths
    folder = paths.FLOW / ep
    said = json.loads((folder / "transcript.json").read_text(encoding="utf-8"))["sentences"]
    lengths = re.findall(r"^===== SCENE \d+\s+\((\d+):(\d+) long\)", (folder / "TRANSCRIPT.txt").read_text(encoding="utf-8"), re.M)
    voice = sum(int(m) * 60 + int(s) for m, s in lengths)
    spoken = sum(n_words(x["said"]) for x in said); script = sum(n_words(x["script"]) for x in said)
    out = dict(ep=ep, spoken=spoken, script=script, voice=voice, spoken_wpm=spoken / voice * 60 if voice else 0, video=0, video_wpm=0)
    rep = paths.READY / ep / "CHECK - report.txt"
    m = re.search(r"^Length\s*:.*\(([\d.]+) s\)", rep.read_text(encoding="utf-8"), re.M) if rep.exists() else None
    if m: out["video"] = float(m.group(1)); out["video_wpm"] = script / out["video"] * 60
    return out


def main():
    ep = channel.ep(next((a for a in sys.argv[1:] if re.search(r"\d", a)), "1"))
    try: r = measure(ep)
    except FileNotFoundError as e: print(f"  {ep}: run TRANSCRIBE first ({Path(e.filename).name} not found)"); return 1
    print(f"  {ep}: you spoke {r['spoken']} words in {mmss(r['voice'])} of voice  =  {r['spoken_wpm']:.0f} words per minute")
    if r["video"]:
        print(f"  {ep}: {r['script']} script words became a {mmss(r['video'])} video  =  {r['video_wpm']:.0f} script words per finished minute")
    print(f"  Limits now: {MIN_WORDS:,} to {MAX_WORDS:,} words ({mmss(MIN_MINUTES * 60)} to {mmss(MAX_MINUTES * 60)}), aim {AIM_WORDS} (7-8 minutes)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
