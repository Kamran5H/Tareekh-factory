"""Builds the beginner Colab notebook for Explanation Videos.

    python colab/make_notebook.py
writes BOTH copies (they must stay identical):
    _factory/colab/Explanation_Videos_Colab.ipynb
    <top>/2 and 3 - COLAB transcribe and render.ipynb      (the one Kamran opens)
"""
import json
import sys
from pathlib import Path

md = lambda s: {"cell_type": "markdown", "metadata": {}, "source": s}
code = lambda s, i: {"cell_type": "code", "metadata": {"cellView": "form", "id": i}, "execution_count": None, "outputs": [], "source": s}

INTRO = """# 🎬 Explanation Videos — Colab
**First time only:** menu **Runtime → Change runtime type → T4 GPU → Save**.

**To make your video press only ▶ of box 3.** It starts box 1 by itself and finds the right video. Nothing to type.

| Box | What it does | When |
|---|---|---|
| **1. START** | connects your Google Drive and gets the tools ready (2–3 min) | every time you open this page |
| 2. TRANSCRIBE (not needed) | writes down every word you said, to compare it with the script | only if you did not read the script exactly |
| **3. RENDER** | makes the finished video, Shorts, thumbnail and subtitles | after recording and saving the Flow pictures |

Everything is saved in **My Drive › Explanation Videos**. When a box says **DONE**, wait one minute (Google Drive saves the files), then you can close the page.
"""

# Box 1. Kept as plain statements so boxes 2 and 3 can run the very same code when box 1 was skipped.
START = r'''import os, glob, subprocess, sys, time
from google.colab import drive
_t0 = time.time()
if not os.path.isdir("/content/drive/MyDrive"):
    drive.mount("/content/drive")

# 1) find the "Explanation Videos" folder (My Drive, a shortcut to a shared folder, or a shared drive)
TOP = None
for _c in (["/content/drive/MyDrive/Explanation Videos"] + sorted(glob.glob("/content/drive/MyDrive/*/Explanation Videos"))
           + sorted(glob.glob("/content/drive/Shareddrives/*/Explanation Videos"))
           + sorted(glob.glob("/content/drive/.shortcut-targets-by-id/*/Explanation Videos"))):
    if os.path.isdir(_c + "/_factory/factory"):
        TOP = _c; break
if not TOP:
    raise SystemExit("❌ The folder 'Explanation Videos' was not found in your Google Drive.\n"
                     "   Sign in with the Google account that has it. If somebody shared it with you:\n"
                     "   drive.google.com > Shared with me > right-click 'Explanation Videos' > Organise > Add shortcut > My Drive.\n"
                     "   Then: Runtime > Disconnect and delete runtime, and press ▶ again.")
FACTORY = TOP + "/_factory"
print("Drive folder:", TOP)

# 2) GPU
def _run(cmd):
    try: return subprocess.run(cmd, capture_output=True, text=True)
    except Exception: return None          # program not there (e.g. no GPU runtime)
_g = _run(["nvidia-smi", "-L"]); _gpu = (_g.stdout.strip() if _g and _g.returncode == 0 else "")
print("GPU:", _gpu or "NONE ⚠️  (works, but slow. Better: Runtime → Change runtime type → T4 GPU → Save, then ▶ again)")

# 3) tools (never re-install torch: Colab's own torch already fits its GPU)
print("Getting the tools ready (about 1-2 minutes) ...")
_r = subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper", "uharfbuzz", "fonttools", "brotli",
                     "arabic-reshaper", "python-bidi", "edge-tts", "imageio-ffmpeg", "soundfile",
                     "opencv-contrib-python-headless<5", "timm"], capture_output=True, text=True)
if _r.returncode != 0:
    print(_r.stdout[-1500:], _r.stderr[-1500:])
    raise SystemExit("❌ Installing the tools failed (internet problem?). Press ▶ again.")

# 4) the speech model needs the GPU's cuDNN / cuBLAS files: show it where they are
_libs = []
for _m in ("nvidia.cublas.lib", "nvidia.cudnn.lib"):
    try:
        _mod = __import__(_m, fromlist=["x"])
        _libs += [p for p in getattr(_mod, "__path__", [])]
    except Exception:
        pass
_n = _run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=256x256:duration=1",
           "-c:v", "h264_nvenc", "-f", "null", "-"])
_nvenc = bool(_gpu) and bool(_n) and _n.returncode == 0
os.environ.update({"TK_WORK": "/content/work", "TK_NVENC": "1" if _nvenc else "0",
                   "TK_PARALLAX": "1" if _gpu else "0",
                   "LD_LIBRARY_PATH": ":".join(_libs + [os.environ.get("LD_LIBRARY_PATH", "")]).strip(":"),
                   "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"})
# Hugging Face token (optional, only from Colab's 🔑 Secrets - never written in this notebook): faster speech-model download, no warning
try:
    from google.colab import userdata
    _hf = userdata.get("HF_TOKEN")
    if _hf: os.environ["HF_TOKEN"] = _hf; print("Hugging Face token: found in Colab Secrets ✅")
except Exception:
    print("Hugging Face token: not set (fine - only a warning). To add it: 🔑 Secrets on the left > HF_TOKEN.")
os.makedirs("/content/work", exist_ok=True)
if FACTORY + "/factory" not in sys.path: sys.path.insert(0, FACTORY + "/factory")
import channel   # video number -> ev001 (prefix in CHANNEL.txt)

def tk(script, number, extra_env=None):
    """Runs a factory program and shows its messages live."""
    env = dict(os.environ, **(extra_env or {}))
    p = subprocess.Popen([sys.executable, "-u", f"factory/{script}", str(number)], cwd=FACTORY, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in p.stdout: print(line, end="")
    return p.wait()

print(f"\n✅ READY in {time.time() - _t0:.0f} s  |  video encoding: {'GPU (fast)' if _nvenc else 'processor'}"
      f"  |  2.5D motion: {'ON' if _gpu else 'OFF (no GPU)'}")
'''

AUTO = "if 'tk' not in globals():\n    print('Box 1 was not run yet - running it now ...')\n    exec(" + repr(START) + ")\n"

BOX1 = "# @title ▶ 1. START — connect Google Drive and get ready\n" + START + 'print("Next: box 2 (TRANSCRIBE) or box 3 (RENDER).")\n'

TRANSCRIBE = r'''# @title ▶ 2. TRANSCRIBE (not needed) — write down every word you said
VIDEO_NUMBER = "1"  # @param {type:"string"}
LISTEN_AGAIN = False  # @param {type:"boolean"}
# @markdown Tick **LISTEN_AGAIN** only if you recorded a scene again and the old text is still shown.
''' + AUTO + r'''import os, glob, time
_t0 = time.time()
ep = channel.ep(VIDEO_NUMBER)
_wavs = sorted(glob.glob(f"{FACTORY}/recordings/{ep}/[0-9][0-9].wav"))
print(f"{ep}: {len(_wavs)} recordings found in Google Drive")
if LISTEN_AGAIN:
    for f in glob.glob(f"{FACTORY}/recordings/{ep}/_text/*.json"): os.remove(f)
code = tk("listen.py", ep)
print("\nNow getting the real proof pictures and making the picture check sheet ...")
_pc = tk("pics_only.py", ep)
print(f"\n{'✅ DONE' if code == 0 else '❌ STOPPED'} in {(time.time() - _t0) / 60:.1f} min")
if _pc != 0: print("⚠️  The proof pictures had a problem (RENDER will try again) - the transcript is fine.")
if code == 0:
    print(f"Written:  Flow pictures and videos › {ep} › TRANSCRIPT.txt   and   _factory › images › {ep} › PICTURES_CHECK.jpg")
    print(f"Then tell Claude:  transcribed {ep}")
'''

RENDER = r'''# @title ▶ 3. RENDER — make the finished video
VIDEO_NUMBER = ""  # @param {type:"string"}
MAKE_AGAIN = False  # @param {type:"boolean"}
# @markdown Leave VIDEO_NUMBER empty: it takes the video you recorded. Tick **MAKE_AGAIN** to throw away an old finished video of this number and make it new.
''' + AUTO + r'''import os, glob, shutil, time
_t0 = time.time()
if VIDEO_NUMBER.strip(): ep = channel.ep(VIDEO_NUMBER)
else:
    import importlib, steps
    importlib.reload(steps)
    ep, _msg = steps.pick_render()
    if not ep: raise SystemExit("❌ " + _msg)
    print(_msg)
out = f"{TOP}/Ready to Upload/{ep}"
if MAKE_AGAIN and os.path.isdir(out):
    for f in glob.glob(out + "/*.mp4"): os.remove(f)
    shutil.rmtree(out + "/Shorts", ignore_errors=True)
code = tk("render.py", ep)
print(f"\n{'✅ DONE' if code == 0 else '❌ STOPPED'} in {(time.time() - _t0) / 60:.1f} min")
rpt = f"{out}/CHECK - report.txt"
if os.path.isfile(rpt):
    print("\n--- SHORT CHECK REPORT ---")
    print(open(rpt, encoding="utf-8").read())
print(f"Your files:  My Drive › Explanation Videos › Ready to Upload › {ep}")
print("Quick visual check: open  CHECK - preview.jpg  in that folder.")
'''

nb = {"nbformat": 4, "nbformat_minor": 0,
      "metadata": {"colab": {"provenance": [], "gpuType": "T4", "name": "Explanation Videos - Colab"},
                   "accelerator": "GPU", "kernelspec": {"name": "python3", "display_name": "Python 3"},
                   "language_info": {"name": "python"}},
      "cells": [md(INTRO), code(BOX1, "start"), code(TRANSCRIBE, "transcribe"), code(RENDER, "render")]}

if __name__ == "__main__":
    here = Path(__file__).resolve().parent
    targets = [Path(a) for a in sys.argv[1:]] or [here / "Explanation_Videos_Colab.ipynb"]
    top = here.parent.parent / "2 and 3 - COLAB transcribe and render.ipynb"
    if not sys.argv[1:] and (here.parent.parent / "START HERE.txt").exists(): targets.append(top)
    text = json.dumps(nb, ensure_ascii=False, indent=1)
    for t in targets:
        t.write_text(text, encoding="utf-8"); print("written", t)
