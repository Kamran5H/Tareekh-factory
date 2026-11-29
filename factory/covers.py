"""Makes a cover picture (1080x1920) for every Short that is already in "Ready to Upload"."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import render

n = 0
for e in sorted(render.EPIS.glob("tk*.json")):
    data = json.loads(e.read_text(encoding="utf-8")); ep = e.stem
    sh_dir = render.READY / ep / "Shorts"
    if (render.READY / ep).exists():                                   # the long video's thumbnail too (now with Urdu subtitle)
        try: render.thumbnail(ep, data, render.READY / ep / f"{ep}_thumbnail.jpg"); n += 1; print(f"  {ep} long video: thumbnail")
        except Exception as ex: print(f"  {ep} thumbnail FAILED ({ex})")
    if not sh_dir.exists(): continue
    for k, sh in enumerate(data.get("shorts", []), 1):
        cv = sh_dir / f"{ep}_short{k}_cover.jpg"
        try: render.short_cover(ep, data, sh, k, cv); n += 1; print(f"  {ep} Short {k}: {cv.name}")
        except Exception as ex: print(f"  {ep} Short {k}: FAILED ({ex})")
print(f"\nDone: {n} covers made. They are inside each video's Shorts folder in Ready to Upload.")
