"""Extra picture helpers for the documentary look (used by v2.render_episode):
  * lower-third   : name + title/role of a person, the first time his picture appears
  * locator inset : small map in the corner that points at the place being spoken about
  * pencil sketch : the main person of a video is drawn in pencil (draw-in animation)
Registries: factory/people.json and factory/places.json  (add new people / places there - key = the search title of the shot, lower case).
"""
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps

_HERE = Path(__file__).resolve().parent
_R = {}


def _reg(name):
    if name not in _R:
        p = _HERE / f"{name}.json"
        _R[name] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return _R[name]


def _key(s): return " ".join(str(s or "").lower().split())


def display_name(t):
    t = str(t).split("(")[0].split(" portrait")[0].strip()
    for tail in (" coronation Kandahar", " mausoleum"):
        t = t.replace(tail, "")
    return t.strip(" ,")


def person_for(search):
    r = _reg("people").get(_key(search))
    if r is None: return None
    r = dict(r); r.setdefault("en", display_name(search)); return r


def place_for(search):
    return _reg("places").get(_key(search))


# ----------------------------------------------------------------------------- lower third
def lowerthird_png(name_en, name_ur, role_en, role_ur, years, dst):
    import v2
    W, H = v2.W, v2.H
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    f1, f2, f3 = v2.latin(54), v2.latin(32, False), v2.urdu(44)
    f4 = v2.urdu(34, False)
    sub = role_en + (f"  ·  {years}" if years else "")
    lines_w = [v2.tlen(d, name_en, f1), v2.tlen(d, sub, f2)]
    if name_ur: lines_w.append(v2.tlen(d, name_ur, f3, True))
    if role_ur: lines_w.append(v2.tlen(d, role_ur, f4, True))
    w = int(min(max(lines_w) + 90, W * 0.6)); x0, y0 = 60, 540
    h = 78 + 50 + (74 if name_ur else 0) + (64 if role_ur else 0) + 30
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(10, 8, 6, 205))
    d.rectangle([x0, y0, x0 + 10, y0 + h], fill=(225, 170, 60, 255))
    y = y0 + 16
    d.text((x0 + 36, y), name_en, font=f1, fill=(255, 255, 255, 255)); y += 74
    d.text((x0 + 36, y), sub, font=f2, fill=(255, 214, 120, 255)); y += 52
    if name_ur:
        v2.draw_at(d, name_ur, f3, x0 + w - 30 - v2.tlen(d, name_ur, f3, True), y, (255, 255, 255, 255), True); y += 74
    if role_ur:
        v2.draw_at(d, role_ur, f4, x0 + w - 30 - v2.tlen(d, role_ur, f4, True), y, (255, 214, 120, 255), True)
    img.save(dst)


# ----------------------------------------------------------------------------- locator inset
def locator_png(name_en, name_ur, lat, lon, half, dst, pw=560, ph=350):
    import mapanim
    import v2
    W, H = v2.W, v2.H
    hh = half * 0.6
    pts = [[name_en, lat, lon], ["", lat + hh, lon + half], ["", lat - hh, lon - half]]
    base, xy = mapanim._base(pts, pw, ph)
    x, y = xy(lat, lon)
    ov = Image.new("RGBA", (pw, ph), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    R = 34
    d.ellipse([x - R, y - R, x + R, y + R], fill=(245, 196, 86, 70), outline=(245, 196, 86, 255), width=4)
    d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(245, 196, 86, 255), outline=(0, 0, 0, 255), width=3)
    m = Image.alpha_composite(base.convert("RGBA"), ov)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); x0, y0 = W - 60 - pw, 130
    bar = 70 + (54 if name_ur else 0)
    pd = ImageDraw.Draw(img)
    pd.rectangle([x0 - 8, y0 - 8, x0 + pw + 8, y0 + ph + bar + 8], fill=(10, 8, 6, 220))
    img.paste(m, (x0, y0))
    pd.rectangle([x0, y0, x0 + pw, y0 + ph], outline=(225, 170, 60, 255), width=3)
    pd.text((x0 + 14, y0 + ph + 8), name_en, font=v2.latin(40), fill=(255, 255, 255, 255))
    if name_ur:
        f = v2.urdu(38)
        v2.draw_at(pd, name_ur, f, x0 + pw - 14 - v2.tlen(pd, name_ur, f, True), y0 + ph + 56, (255, 214, 120, 255), True)
    img.save(dst)


# ----------------------------------------------------------------------------- pencil sketch
def sketch_still(path, W, H):
    im = Image.open(path).convert("RGB")
    im = ImageOps.fit(im, (W, H), Image.LANCZOS, centering=(0.5, 0.28))
    g = np.asarray(ImageOps.autocontrast(im.convert("L"), cutoff=1), np.float32)
    inv = 255 - g
    blur = np.asarray(Image.fromarray(inv.astype("uint8")).filter(ImageFilter.GaussianBlur(11)), np.float32)
    out = np.minimum(255, g * 255 / np.maximum(255 - blur, 1))
    out = np.clip((out - 120) * 1.35 + 120, 0, 255) / 255
    rng = np.random.default_rng(5)
    paper = np.array([238, 228, 205], np.float32)
    tex = rng.normal(0, 3.5, (H, W, 1)).astype(np.float32)
    rgb = paper[None, None, :] * (0.2 + 0.8 * out[:, :, None]) + tex
    yy, xx = np.mgrid[0:H, 0:W]; v = ((xx - W / 2) / (W * 0.75)) ** 2 + ((yy - H / 2) / (H * 0.8)) ** 2
    rgb = rgb * (1 - 0.28 * np.clip(v, 0, 1))[:, :, None]
    return np.clip(rgb, 0, 255), paper


def sketch_clip(path, frames, out, folder, fps=30, draw_s=3.2):
    import v2
    W, H = v2.W, v2.H
    sk, paper = sketch_still(path, W, H)
    rng = np.random.default_rng(11)
    lo = rng.random((H // 60 + 2, W // 60 + 2)).astype(np.float32)
    field = np.asarray(Image.fromarray((lo * 255).astype("uint8")).resize((W, H), Image.BICUBIC), np.float32) / 255
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H * 0.45) / (H / 2)) ** 2) / 1.5
    field = np.clip(0.55 * dist + 0.45 * field, 0, 1)
    folder.mkdir(parents=True, exist_ok=True)
    T = frames / fps; draw_s = min(draw_s, T * 0.7)
    blank = np.ones_like(sk) * paper[None, None, :] * 0.93
    for f in range(frames):
        t = f / fps; p = min(1.0, t / draw_s); p = p * p * (3 - 2 * p)
        m = np.clip((p * 1.35 - field) * 7, 0, 1)[:, :, None]
        fr = Image.fromarray((blank * (1 - m) + sk * m).astype("uint8"))
        z = 1 + 0.07 * (f / max(frames - 1, 1))
        if z > 1.001:
            cw, ch = W / z, H / z; l, tp = (W - cw) / 2, (H - ch) / 2
            fr = fr.resize((W, H), Image.BILINEAR, box=(l, tp, l + cw, tp + ch))
        fr.save(folder / f"f{f:05d}.jpg", quality=90)
    v2.run(["-framerate", fps, "-i", folder / "f%05d.jpg", "-vf", "format=yuv420p", "-frames:v", frames,
            "-c:v", "libx264", "-preset", v2.PRESET, "-crf", v2.CRF, "-pix_fmt", "yuv420p", "-r", fps, out])
    shutil.rmtree(folder, ignore_errors=True)
