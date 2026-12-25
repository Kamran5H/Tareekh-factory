"""Thumbnail of the long video (1280x720) and covers of the Shorts (1080x1920).

    python factory/covers.py 2      make them again for ev002 (for example after changing thumb_text)
    python factory/covers.py        the same for every video in "Ready to Upload" that is not on YouTube yet

Rules (25 Dec 2026): ONE subject, max 3 big words ("thumb_text"), optional max 3 Urdu words ("thumb_ur"), high contrast,
warm colours (a blue picture is warmed up). "thumb_sub" is never drawn any more.
The subject: "thumb_image": "01f02" (a picture name) in the episode, else the clearest picture of the opening scenes.
A Short can have its own "thumb_text" / "thumb_ur"; otherwise it uses the words of the long video.
RENDER calls thumbnail() and short_cover(); a published video is never touched.
"""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

sys.path.insert(0, str(Path(__file__).resolve().parent))
import channel  # noqa: E402
import pace  # noqa: E402

YELLOW, WHITE, BLACK = (255, 221, 0, 255), (255, 255, 255, 255), (0, 0, 0, 255)
PICS = (".jpg", ".jpeg", ".png", ".webp")


def big_words(text, field="thumb_text"):
    """At most 3 words go on the picture."""
    w = (text or "").split()
    if len(w) > pace.THUMB_WORDS: print(f"  (cover: {field} has {len(w)} words - only the first {pace.THUMB_WORDS} are used, make it shorter)")
    return w[:pace.THUMB_WORDS]


def blue_share(im):
    """How much of the colour is blue: above 0 = more blue than red."""
    a = np.asarray(im.convert("RGB").resize((64, 36)), np.float32)
    return float((a[..., 2].mean() - a[..., 0].mean()) / (a.mean() + 1))


def grade(im):
    """Punchy and warm: a blue-heavy picture loses blue and gains red until red leads."""
    a = np.asarray(im.convert("RGB"), np.float32)
    r, b = a[..., 0].mean() + 1, a[..., 2].mean() + 1
    if b > r * 0.92:
        k = (b / (r * 0.85)) ** 0.5
        a[..., 0] *= min(k, 1.7); a[..., 2] /= min(k, 1.7)
        a[..., 2] *= min(1.0, 0.85 * (a[..., 0].clip(0, 255).mean() + 1) / (a[..., 2].mean() + 1))
    lo, hi = np.percentile(a, 2), np.percentile(a, 98)                  # use the full range from black to white
    if hi - lo > 20: a = (a - lo * 0.8) * (245 / (hi - lo * 0.8))
    out = Image.fromarray(a.clip(0, 255).astype("uint8"))
    return ImageEnhance.Contrast(ImageEnhance.Color(out).enhance(1.15)).enhance(1.12)


def subject(ep, data, stems=None):
    """The one picture for the cover: "thumb_image", the given picture names, else the best of scenes 1-4."""
    import v2
    names = [str(data["thumb_image"])] if data.get("thumb_image") and stems is None else []
    for st in names + list(stems or []):
        p = v2.find_pic(ep, st)
        if p:
            try: return Image.open(p).convert("RGB")
            except Exception: pass
    best = None
    for si, sc in enumerate((data.get("scenes") or [])[:4], 1):
        for sh in v2.norm_shots(si, sc):
            if sh.get("map") or sh.get("card"): continue
            p = v2.find_pic(ep, sh["stem"])
            if not p or p.suffix.lower() not in PICS: continue
            try: im = Image.open(p).convert("RGB")
            except Exception: continue
            score = (2 if sh.get("flow") is not None else 0) + (1 if im.width >= 1200 and 1.3 <= im.width / im.height <= 2.1 else -2)
            score -= max(0, blue_share(im)) * 2 + si * 0.2
            if best is None or score > best[0]: best = (score, im)
    return best[1] if best else None


def _fill(im, w, h):
    r = max(w / im.width, h / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def _background(ep, seed, w, h):
    import v2
    tmp = v2.IMGS / ep / "_cover_bg.jpg"; tmp.parent.mkdir(parents=True, exist_ok=True)
    v2.card_bg(tmp, seed=seed); im = Image.open(tmp).convert("RGB"); tmp.unlink(missing_ok=True)
    return _fill(im, w, h)


def _busy(im, box):
    a = np.asarray(im.convert("L").crop(box).resize((160, 180)), np.float32)
    return float(np.abs(np.diff(a, axis=0)).mean() + np.abs(np.diff(a, axis=1)).mean())


def _fit(d, words, w, h, biggest):
    """The biggest size at which every word (one per line) fits into w x h."""
    import v2
    for size in range(biggest, 60, -6):
        f = v2.latin(size)
        if max(v2.tlen(d, x, f) for x in words) <= w and size * 1.08 * len(words) <= h: return size
    return 60


def _shade(w, h, side):
    """Black that fades out towards the subject. side: left / right / bottom."""
    if side == "bottom": m = np.linspace(-0.35, 1.0, h)[:, None] * np.ones((1, w))
    else:
        m = np.linspace(1.0, -0.55, w)[None, :] * np.ones((h, 1))
        if side == "right": m = m[:, ::-1]
    sh = np.zeros((h, w, 4), np.uint8); sh[..., 3] = (m.clip(0, 1) ** 0.8 * 225).astype(np.uint8)
    return Image.fromarray(sh, "RGBA")


def _urdu_box(im, text, cx, y, maxw, size):
    """Urdu words in black on a yellow box (reads well even on a phone). Returns the height used."""
    import v2
    d = ImageDraw.Draw(im)
    while size > 50 and v2.tlen(d, text, v2.urdu(size), True) > maxw - 50: size -= 6
    tw = v2.tlen(d, text, v2.urdu(size), True); h = int(size * 1.75)
    d.rounded_rectangle([cx - tw / 2 - 28, y, cx + tw / 2 + 28, y + h], radius=16, fill=YELLOW)
    layer = Image.new("RGBA", im.size, (0, 0, 0, 0))                   # drawn apart, then centred by its real ink
    v2.draw_c(ImageDraw.Draw(layer), text, v2.urdu(size), cx, y, BLACK, True)
    ink = layer.getbbox()
    if ink:
        glyphs = layer.crop(ink)
        im.alpha_composite(glyphs, (int(cx - glyphs.width / 2), int(max(0, y + (h - glyphs.height) / 2))))
    return h


def thumbnail(data, ep, out):
    """1280x720: the subject on one side, the big words on the quieter side."""
    import v2
    W, H = 1280, 720
    im = subject(ep, data)
    im = grade(_fill(im, W, H)) if im else _background(ep, 11, W, H)
    side = "left" if _busy(im, (0, 0, W // 2, H)) <= _busy(im, (W // 2, 0, W, H)) else "right"
    im = im.convert("RGBA"); im.alpha_composite(_shade(W, H, side)); d = ImageDraw.Draw(im)
    words = [w.upper() for w in big_words(data.get("thumb_text"))]; ur = " ".join(big_words(data.get("thumb_ur"), "thumb_ur"))
    col = 700; cx = 40 + col / 2 if side == "left" else W - 40 - col / 2
    ur_h = 200 if ur else 0
    size = _fit(d, words, col, H - 70 - ur_h, 230) if words else 0
    y = (H - size * 1.08 * len(words) - ur_h) / 2
    for k, w in enumerate(words):                                       # the last word is the punch: yellow
        v2.draw_c(d, w, v2.latin(size), cx, y - size * 0.16, YELLOW if k == len(words) - 1 else WHITE, False, stroke=max(6, size // 16), stroke_fill=BLACK)
        y += size * 1.08
    if ur: _urdu_box(im, ur, cx, int(y + 22), col, 96)
    im.convert("RGB").save(out, quality=94)


def short_cover(ep, data, sh, k, out):
    """1080x1920 cover for a Short: its first picture, the big words at the bottom, the channel name small."""
    import v2
    W, H = 1080, 1920
    stems = [str(x["image"]) for x in sh.get("scenes") or [] if x.get("image")]
    im = subject(ep, data, stems)
    im = grade(_fill(im, W, H)) if im else _background(ep, 7 + k, W, H)
    im = im.convert("RGBA"); im.alpha_composite(_shade(W, H, "bottom")); d = ImageDraw.Draw(im)
    words = [w.upper() for w in big_words(sh.get("thumb_text") or data.get("thumb_text"))]
    ur = " ".join(big_words(sh.get("thumb_ur") or data.get("thumb_ur"), "thumb_ur"))
    size = _fit(d, words, W - 120, 640, 250) if words else 0
    y = 1560 - size * 1.08 * len(words) - (210 if ur else 0)
    for n, w in enumerate(words):
        v2.draw_c(d, w, v2.latin(size), W / 2, y - size * 0.16, YELLOW if n == len(words) - 1 else WHITE, False, stroke=max(6, size // 16), stroke_fill=BLACK)
        y += size * 1.08
    if ur: _urdu_box(im, ur, W / 2, int(y + 26), W - 120, 104)
    v2.draw_c(d, channel.NAME.upper(), v2.latin(40), W / 2, H - 150, (255, 255, 255, 235), False, stroke=3)
    im.convert("RGB").save(out, quality=94)


def main():
    import render
    want = {channel.ep(a) for a in sys.argv[1:] if re.search(r"\d", a)}
    n = 0
    for e in sorted(render.EPIS.glob(channel.GLOB + ".json")):
        ep, folder = e.stem, render.READY / e.stem
        if (want and ep not in want) or not folder.exists(): continue
        if (folder / "published.json").exists() or pace.is_finished(ep):
            print(f"  {ep}: finished / already on YouTube - not touched"); continue
        data = json.loads(e.read_text(encoding="utf-8"))
        jobs = [(folder / f"{ep}_thumbnail.jpg", lambda p, d=data, ep=ep: thumbnail(d, ep, p))]
        if (folder / "Shorts").exists():
            jobs += [(folder / "Shorts" / f"{ep}_short{k}_cover.jpg", lambda p, d=data, ep=ep, s=s, k=k: short_cover(ep, d, s, k, p))
                     for k, s in enumerate(data.get("shorts", []), 1)]
        for path, job in jobs:
            try: job(path); n += 1; print(f"  {ep}: {path.name}")
            except Exception as ex: print(f"  {ep}: {path.name} FAILED ({ex})")
    print(f"\nDone: {n} picture(s) made in Ready to Upload.")


if __name__ == "__main__":
    main()
