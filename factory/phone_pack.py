"""Phone recording helpers.
  python phone_pack.py script tk011   -> Phone\\tk011_script.html  (open on the phone, read from it)
  python phone_pack.py import tk011   -> converts Phone recordings\\tk011\\... into recordings\\tk011\\NN.wav
Phone folder layout (copy the phone's voice files into these):
  Phone recordings\\tk011\\long    (16 files, in the order you recorded)
  Phone recordings\\tk011\\short1  (6 files)   short2   short3
Files are matched by NAME order (01, 02 ... or Recording (1), Recording (2) ...); if names are not numbered, by date."""
import html, json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
EPIS, RECS, PH = ROOT / "episodes", ROOT / "recordings", ROOT / "Phone recordings"
AUDIO = {".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".amr", ".3gp", ".mp4", ".wma", ".flac", ".webm"}


def load(ep):
    return json.loads((EPIS / f"{ep}.json").read_text(encoding="utf-8"))


def parts(d):
    out = [("long", "Long video", d["scenes"])]
    for k, s in enumerate(d.get("shorts", []), 1):
        out.append((f"short{k}", f"Short {k}: {s.get('title', '')}", s["scenes"]))
    return out


def script(ep):
    d = load(ep)
    h = ['<!DOCTYPE html><html lang="ur"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
         f"<title>{ep} phone script</title><style>body{{background:#14110d;color:#f3e6c8;font-family:'Noto Nastaliq Urdu','Jameel Noori Nastaleeq',serif;margin:0;padding:14px}}",
         "h1{color:#e8c15a;font-size:20px;font-family:sans-serif}h2{color:#e8c15a;font-family:sans-serif;font-size:18px;border-top:2px solid #e8c15a;padding-top:14px;margin-top:34px}",
         ".sc{background:#211b14;border:1px solid #3b3124;border-radius:10px;padding:12px 14px;margin:14px 0}.n{font:bold 15px sans-serif;color:#6fbf73}",
         ".feel{font:14px sans-serif;color:#a8997a;margin:4px 0 8px;direction:rtl}.ur{direction:rtl;text-align:right;font-size:26px;line-height:2.3}",
         ".tip{font:15px/1.5 sans-serif;color:#f3e6c8;background:#2c241a;padding:10px;border-radius:8px}</style></head><body>",
         f"<h1>{html.escape(d.get('title', ep))}</h1>",
         '<div class="tip">Record each box below as its OWN voice memo, in order (Box 1, Box 2 ...). Quiet room, phone 15 cm from mouth, short pause before and after. '
         "If you make a mistake, just record that box again and delete the bad one.</div>"]
    for pid, name, scenes in parts(d):
        h.append(f"<h2>{html.escape(name)} - {len(scenes)} voice memos</h2>")
        for i, s in enumerate(scenes, 1):
            h.append(f'<div class="sc"><div class="n">{pid.upper()} - Box {i:02d} of {len(scenes)}</div>')
            if s.get("feel"): h.append(f'<div class="feel">{html.escape(s["feel"])}</div>')
            h.append(f'<div class="ur">{html.escape(s.get("narration_ur", ""))}</div></div>')
    h.append("</body></html>")
    PH.mkdir(exist_ok=True)
    out = PH / f"{ep}_script.html"
    out.write_text("\n".join(h), encoding="utf-8")
    print("Script page:", out)


def natural(p):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", p.stem)]


def import_ep(ep):
    import v2
    d = load(ep); n_done = 0; problems = []
    for pid, name, scenes in parts(d):
        folder = PH / ep / pid
        files = [f for f in folder.glob("*") if f.suffix.lower() in AUDIO] if folder.exists() else []
        if not files:
            continue
        digits = all(re.search(r"\d", f.stem) for f in files)
        files.sort(key=natural if digits else (lambda f: f.stat().st_mtime))
        if len(files) != len(scenes):
            problems.append(f"{name}: found {len(files)} files, need {len(scenes)} - skipped")
            continue
        outd = RECS / ep if pid == "long" else RECS / ep / pid
        outd.mkdir(parents=True, exist_ok=True)
        for i, f in enumerate(files, 1):
            tmp = outd / f"{i:02d}.part.wav"
            r = subprocess.run([v2.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-i", str(f), "-vn", "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", "-f", "wav", str(tmp)],
                               capture_output=True)
            if r.returncode != 0 or not tmp.exists():
                problems.append(f"{name} file {i} ({f.name}) could not be converted"); continue
            tmp.replace(outd / f"{i:02d}.wav"); n_done += 1
        print(f"  {name}: {len(files)} files imported")
    print(f"Imported {n_done} recordings into recordings\\{ep}")
    for p in problems: print("  PROBLEM:", p)
    if not n_done: print("Nothing imported. Put the phone files in: Phone recordings\\%s\\long (and short1, short2, short3)" % ep)


if __name__ == "__main__":
    if len(sys.argv) < 3 or sys.argv[1] not in ("script", "import") or not re.fullmatch(r"tk\d{3}", sys.argv[2]):
        sys.exit(__doc__)
    (script if sys.argv[1] == "script" else import_ep)(sys.argv[2])
