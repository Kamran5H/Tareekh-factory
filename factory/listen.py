"""TRANSCRIBE: listen to your recordings of one episode and write down exactly what you said.

    python factory\\listen.py 16        (or tk016)

For every recorded scene of the long video:
  * the voice is cleaned exactly as RENDER does it (so the times match the finished video)
  * faster-whisper writes down every word (cached in recordings\\tkNNN\\_text, so RENDER does not listen again)
Writes into  Flow\\tkNNN\\ :
  TRANSCRIPT.txt   - for you and Claude: first the RE-RECORD THESE LINES list (rerecord.py), then sentence by sentence
                     what you really said and the words you added
  transcript.json  - the same for Claude (used to write spoken_ur / spoken_en and the Flow prompts)
Nothing is rendered and no script is changed.
"""
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
import channel
import paths

EPIS, RECS, FLOW = ROOT / "episodes", ROOT / "recordings", paths.FLOW


def mmss(t):
    t = int(round(t)); return f"{t // 60}:{t % 60:02d}"


def main():
    arg = next((a for a in sys.argv[1:] if re.search(r"\d", a)), "")
    if not arg:
        arg = input("Which video number? (example 16): ").strip()
    ep = channel.ep(arg)
    jf = EPIS / f"{ep}.json"
    if not jf.exists(): print(f"  {jf.name} not found in episodes\\ - is the script saved?"); return 1
    data = json.loads(jf.read_text(encoding="utf-8"))
    rec = RECS / ep
    scenes = data["scenes"]
    try:                                                    # shortened script: cut the missing scenes out of the old takes
        import reuse_takes
        reuse_takes.fill(ep, scenes)
    except Exception as ex:
        print(f"  (could not re-use the old recordings: {str(ex)[:200]})", flush=True)
    have =[i for i in range(1, len(scenes) + 1) if (rec / f"{i:02d}.wav").exists()]
    gone = [i for i in range(1, len(scenes) + 1) if i not in have]
    if not have:
        print(f"  No recordings found in  recordings / {ep} .")
        print("  Record with  1 RECORD.bat  on the laptop, wait until Google Drive has finished uploading")
        print("  (Drive icon in the taskbar shows no arrows), then run this again."); return 1
    import transcribe
    import v2
    if not transcribe.ON: print("  TK_TRANSCRIBE=0 is set - listening is switched off."); return 1
    work = paths.WORK / f"{ep}_listen"; work.mkdir(parents=True, exist_ok=True)
    out = FLOW / ep; out.mkdir(parents=True, exist_ok=True)
    lines = [f"{ep} - WHAT YOU SAID (exact words, sentence by sentence)",
             "Format:  scene.sentence [time inside the scene]  words.   + = words you added yourself (not in the script)", ""]
    items, stamps, failed = [], {}, []
    for i in have:
        sc = scenes[i - 1]
        print(f"  scene {i}/{len(scenes)}: cleaning ...", flush=True)
        try:
            a, who = v2.scene_voice(ep, i, sc, work, rec)
            d = transcribe.scene_text(ep, i, sc, a, rec / f"{i:02d}.wav", rec / "_text")
        except Exception as ex:                                    # one bad file must not stop the other scenes
            print(f"  scene {i}: PROBLEM - {str(ex)[:300]}", flush=True)
            failed.append(i); lines += [f"===== SCENE {i:02d}", f"  (could not be heard: {str(ex)[:200]})", ""]; continue
        dur = len(a) / v2.SR
        if d: stamps[str(i)] = str(d.get("stamp", "")).split("|")[1]   # wav size: Claude copies it into spoken_for
        lines.append(f"===== SCENE {i:02d}  ({mmss(dur)} long)")
        if not d:
            lines.append("  (nothing heard - is the recording silent?)"); lines.append(""); continue
        starts = transcribe.sentence_starts(d, dur)
        script_s = transcribe.split_sentences(sc.get("narration_ur", ""))
        for j in range(d["n"]):
            said = transcribe.sentence_text(d, j)
            added = [t[0] for t in d["tokens"] if t[3] == j and t[4]]
            skipped = not said
            lines.append(f"{i:02d}.{j + 1} [{mmss(starts[j])}]  {said if said else '(not said)'}")
            if added: lines.append(f"      + added: {' '.join(added)}")
            items.append({"scene": i, "sentence": j + 1, "start": round(starts[j], 2), "said": said,
                          "added": " ".join(added), "script": script_s[j] if j < len(script_s) else "",
                          "skipped": skipped})
        lines.append("")
    import rerecord
    again = rerecord.lines(items)
    lines[1:1] = [""] + again                                       # the lines to read again come first
    if gone: lines.append("NOT RECORDED YET: scene " + ", ".join(f"{i:02d}" for i in gone))
    (out / "TRANSCRIPT.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out / "transcript.json").write_text(json.dumps({"ep": ep, "missing_scenes": gone, "stamps": stamps, "sentences": items},
                                                    ensure_ascii=False, indent=1), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(f"\n  DONE: {FLOW.name} / {ep} / TRANSCRIPT.txt")
    print("\n" + "\n".join("  " + x for x in again))
    if gone: print("  Still not recorded: scene " + ", ".join(f"{i:02d}" for i in gone))
    if failed:
        print("  These scenes had a problem (see above): " + ", ".join(f"{i:02d}" for i in failed))
        print("  Record them again with 1 RECORD.bat, then run TRANSCRIBE again.")
        if len(failed) == len(have): return 1
    print(f"  Now tell Claude:  transcribed {ep}")
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
