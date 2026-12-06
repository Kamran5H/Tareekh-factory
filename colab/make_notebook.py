"""Builds the beginner Colab notebook for Explanation Videos."""
import json, sys

md = lambda s: {"cell_type": "markdown", "metadata": {}, "source": s}
code = lambda s: {"cell_type": "code", "metadata": {"cellView": "form"}, "execution_count": None, "outputs": [], "source": s}

INTRO = """# 🎬 Explanation Videos — Colab
**Do this once at the top:** menu **Runtime → Change runtime type → T4 GPU → Save**.

Then press ▶ on the boxes, one after the other:

| Box | What it does | When |
|---|---|---|
| **1. START** | connects your Google Drive and gets the tools ready (2–3 min) | every time you open this page |
| **2. TRANSCRIBE** | listens to your recordings and writes every word | after you record |
| **3. RENDER** | makes the finished video, Shorts, thumbnail and subtitles | after the Flow pictures/videos are saved |

Everything is saved in **My Drive › Explanation Videos**. You can close this page when a box says **DONE**.
"""

START = r'''# @title ▶ 1. START — connect Google Drive and get ready
import os, subprocess, sys, time
from google.colab import drive
t0 = time.time()
drive.mount("/content/drive")
TOP = "/content/drive/MyDrive/Explanation Videos"
FACTORY = TOP + "/_factory"
if not os.path.isdir(FACTORY):
    raise SystemExit("❌ The folder 'My Drive/Explanation Videos/_factory' was not found. Sign in with the Google account that has it.")
gpu = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.strip()
print("GPU:", gpu or "NONE  ⚠️  (Runtime → Change runtime type → T4 GPU, then run this box again)")
print("Installing tools (about 1-2 minutes) ...")
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "faster-whisper", "uharfbuzz", "fonttools", "brotli",
                "arabic-reshaper", "python-bidi", "edge-tts", "imageio-ffmpeg", "soundfile",
                "opencv-contrib-python-headless<5", "timm"], check=True)
nvenc = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=size=256x256:duration=1",
                        "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True).returncode == 0
has_gpu = bool(gpu)
os.environ.update({"TK_WORK": "/content/work", "TK_NVENC": "1" if nvenc else "0",
                   "TK_PARALLAX": "1" if has_gpu else "0",
                   "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1"})
os.makedirs("/content/work", exist_ok=True)
sys.path.insert(0, FACTORY + "/factory"); import channel   # video number -> ev001 (prefix in CHANNEL.txt)

def tk(script, number, extra_env=None):
    """Runs a factory program and shows its messages live."""
    env = dict(os.environ, **(extra_env or {}))
    p = subprocess.Popen([sys.executable, "-u", f"factory/{script}", str(number)], cwd=FACTORY, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in p.stdout: print(line, end="")
    return p.wait()

print(f"\n✅ READY in {time.time() - t0:.0f} s  |  video encoding on the {'GPU (h264_nvenc, fast)' if nvenc else 'processor (CPU)'}  |  2.5D parallax: {'ON (GPU)' if has_gpu else 'OFF'}")
print("Next: box 2 (TRANSCRIBE) or box 3 (RENDER).")
'''

TRANSCRIBE = r'''# @title ▶ 2. TRANSCRIBE — write down every word you said
VIDEO_NUMBER = "1"  # @param {type:"string"}
LISTEN_AGAIN = False  # @param {type:"boolean"}
# @markdown Tick **LISTEN_AGAIN** only if you recorded a scene again and the old text is still shown.
import os, glob, time
t0 = time.time()
ep = channel.ep(VIDEO_NUMBER)
if LISTEN_AGAIN:
    for f in glob.glob(f"{FACTORY}/recordings/{ep}/_text/*.json"): os.remove(f)
code = tk("listen.py", ep)
print(f"\n{'✅ DONE' if code == 0 else '❌ STOPPED'} in {(time.time() - t0) / 60:.1f} min")
if code == 0:
    print(f"Open  My Drive › Explanation Videos › Flow pictures and videos › {ep} › TRANSCRIPT.txt")
    print(f"Then tell Claude:  transcribed {ep}")
'''

RENDER = r'''# @title ▶ 3. RENDER — make the finished video
VIDEO_NUMBER = "1"  # @param {type:"string"}
MAKE_AGAIN = False  # @param {type:"boolean"}
# @markdown Tick **MAKE_AGAIN** to throw away an old finished video of this number and make it new.
import os, glob, shutil, time
t0 = time.time()
ep = channel.ep(VIDEO_NUMBER)
out = f"{TOP}/Ready to Upload/{ep}"
if MAKE_AGAIN and os.path.isdir(out):
    for f in glob.glob(out + "/*.mp4"): os.remove(f)
    shutil.rmtree(out + "/Shorts", ignore_errors=True)
code = tk("render.py", ep)
print(f"\n{'✅ DONE' if code == 0 else '❌ STOPPED'} in {(time.time() - t0) / 60:.1f} min")
rpt = f"{out}/CHECK - report.txt"
if os.path.isfile(rpt):
    print("\n--- SHORT CHECK REPORT ---")
    print(open(rpt, encoding="utf-8").read())
print(f"Your files:  My Drive › Explanation Videos › Ready to Upload › {ep}")
print(f"Quick visual check: open  CHECK - preview.jpg  in that folder.")
'''

nb = {"nbformat": 4, "nbformat_minor": 0,
      "metadata": {"colab": {"provenance": [], "gpuType": "T4", "name": "Explanation Videos - Colab"},
                   "accelerator": "GPU", "kernelspec": {"name": "python3", "display_name": "Python 3"},
                   "language_info": {"name": "python"}},
      "cells": [md(INTRO), code(START), code(TRANSCRIBE), code(RENDER)]}
open(sys.argv[1], "w", encoding="utf-8").write(json.dumps(nb, ensure_ascii=False, indent=1))
print("written", sys.argv[1])
