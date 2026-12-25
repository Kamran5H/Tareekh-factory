"""Video factory - video factory v2 (documentary style).

What it does for an episode whose JSON has  "format": 2 :
  * VOICE      your recording is cleaned (noise, rumble, clipping), given body + clarity, compressed and levelled
  * PICTURES   every scene gets a new moving picture every 5-8 seconds (zoom / pan, grain, vignette, smooth fades).
               Pictures come from  images\\tkNNN\\<name>.jpg  or are found automatically on Wikimedia Commons
               from the search words written in the shot; if nothing is found a moving title card is used.
  * MUSIC      original background music (music\\bed_*.wav) that gets quiet when you speak,
               a riser + big drum hit at every chapter change, optional hits for dramatic scenes
  * SUBTITLES  Urdu subtitles burned into the video + an English .srt file (and an Urdu .srt) to upload to YouTube
"""
import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
IMGS = ROOT / "images"; RECS = ROOT / "recordings"; MUSIC = ROOT / "music"
W, H, FPS = 1920, 1080, 30

def _need(mod, pip_name=None):
    """Import a package; if it is missing, install it automatically (needs internet once)."""
    import importlib
    try: return importlib.import_module(mod)
    except ImportError:
        print(f"  installing {pip_name or mod} (one time) ...", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "--user", "--quiet", pip_name or mod], check=False)
        importlib.invalidate_caches()
        try: return importlib.import_module(mod)
        except ImportError: return None


_SCIPY_OK = _need("scipy") is not None

SR = 48000
XF = 15                    # frames of cross-fade between two pictures (0.5 s)
GAP = 0.45                 # seconds of breathing space after every scene
CARD = 3.0                 # seconds of a chapter card
PRESET = os.environ.get("TK_PRESET", "veryfast")
CRF = os.environ.get("TK_CRF", "19")          # single shots (they are encoded once more later)
FINAL_CRF = os.environ.get("TK_FINAL_CRF", "23")   # CPU libx264 final quality (~7-9 Mbit/s with maxrate cap)
FINAL_BITRATE = os.environ.get("TK_FINAL_BITRATE", "7.5M")   # target video bitrate for ~8 Mbit/s final file (Fix 7)
FINAL_MAXRATE = os.environ.get("TK_FINAL_MAXRATE", "9.5M")
BURN = [x.strip() for x in os.environ.get("TK_BURN", "").split(",") if x.strip()]   # "" = none (YouTube subtitles only); "ur" or "ur,en" burns them in
TEST = os.environ.get("TK_TEST") == "1"
MUSIC_GAIN = float(os.environ.get("TK_MUSIC", "0.55"))      # 0.7 = quieter music, 1.4 = louder
AI_VOICE = os.environ.get("TK_VOICE_UR", "ur-PK-AsadNeural")
sys.path.insert(0, str(Path(__file__).resolve().parent)); import channel
_contact = os.environ.get("TK_CONTACT", channel.LINK)
UA = re.sub(r"\W", "", channel.NAME) + "/1.0 (educational documentary videos" + (f"; {_contact}" if _contact else "") + ")"


# ----------------------------------------------------------------------------- basics
def ffmpeg():
    exe = shutil.which("ffmpeg")
    if exe: return exe
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


NVENC = os.environ.get("TK_NVENC") == "1"      # Colab GPU: encode with the graphics card (h264_nvenc) instead of libx264
_NVENC_CHECKED = [None]                        # lazy runtime confirmation that ffmpeg() really supports h264_nvenc


def nvenc_active():
    """Confirm at runtime that the active ffmpeg binary can actually encode with h264_nvenc (Fix 7)."""
    if not NVENC:
        return False
    if _NVENC_CHECKED[0] is None:
        r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                            "-i", "color=size=256x256:duration=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                           capture_output=True)
        _NVENC_CHECKED[0] = (r.returncode == 0)
        if not _NVENC_CHECKED[0]:
            print("  WARNING: TK_NVENC=1 was set, but h264_nvenc failed self-test — falling back to libx264 (CPU).", flush=True)
    return bool(_NVENC_CHECKED[0])


def encoder_name():
    return "h264_nvenc (GPU)" if nvenc_active() else "libx264 (CPU)"


def gpu_args(args, final=False):
    """libx264 -preset P -crf N -> h264_nvenc (when active).
    When final=True, caps bitrate cleanly around ~8 Mbit/s (YouTube re-encodes anyway) without visible quality loss."""
    a = [str(x) for x in args]
    if "libx264" not in a:
        return a
    use_gpu = nvenc_active()
    if not use_gpu:
        if final and "-maxrate" not in a:
            # Cap CPU libx264 bitrate cleanly without losing sharpness
            idx = a.index("libx264")
            return a[:idx + 1] + ["-maxrate", FINAL_MAXRATE, "-bufsize", "15M"] + a[idx + 1:]
        return a
    out, i = [], 0
    while i < len(a):
        if a[i] == "libx264":
            out.append("h264_nvenc")
        elif a[i] == "-preset" and i + 1 < len(a):
            out += ["-preset", "p4" if final else "p2"]; i += 1
        elif a[i] == "-crf" and i + 1 < len(a):
            if final:
                out += ["-rc", "vbr", "-cq", "25", "-b:v", FINAL_BITRATE, "-maxrate", FINAL_MAXRATE, "-bufsize", "15M"]
            else:
                out += ["-rc", "vbr", "-cq", "20", "-b:v", "0"]
            i += 1
        else:
            out.append(a[i])
        i += 1
    return out


def run(args, capture=False, final=False):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y"] + gpu_args(args, final=final),
                       capture_output=capture)
    if r.returncode:
        raise RuntimeError("ffmpeg failed: " + " ".join(map(str, args[:8])) + ((" | " + r.stderr.decode(errors="ignore")[-300:]) if capture else ""))
    return r


def frames_to_s(n): return n / FPS


# ----------------------------------------------------------------------------- fonts and text
_FONT_DIRS = [ROOT / "factory" / "fonts", Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
              Path("/usr/share/fonts/truetype/dejavu"), Path("/usr/share/fonts/truetype/noto")]
_LATIN_B = ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"]
_LATIN_R = ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"]
# Urdu candidates, best first. Any .ttf you put in factory\fonts is tried first.
_URDU_CAND = ["NotoNaskhArabic-Bold.ttf", "NotoNaskhArabic-Regular.ttf", "NotoNaskhArabic[wght].ttf", "segoeuib.ttf", "tahomabd.ttf",
              "arialbd.ttf", "segoeui.ttf", "tahoma.ttf", "arial.ttf", "times.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"]
_NOTO_URL = "https://github.com/google/fonts/raw/main/ofl/notonaskharabic/NotoNaskhArabic%5Bwght%5D.ttf"
URDU_TEST = "ٹ ڈ ڑ ں ے ہ ھ گ چ پ ژ ک ی ء آ أ ؤ ئ ۔ ؟ ب ت ث ج ح خ د ذ ر ز س ش ص ض ط ظ ع غ ف ق ل م ن و"
_fc = {}


def _font(names, size, basic=False):
    key = (tuple(names), size, basic)
    if key in _fc: return _fc[key]
    for n in names:
        for d in _FONT_DIRS:
            p = d / n
            if p.exists():
                kw = {"layout_engine": ImageFont.Layout.BASIC} if basic else {}
                _fc[key] = ImageFont.truetype(str(p), size, **kw); return _fc[key]
    _fc[key] = ImageFont.load_default(); return _fc[key]


def latin(size, bold=True): return _font(_LATIN_B if bold else _LATIN_R, size)


def shape(text):
    """Fallback engine: join the Urdu letters ourselves and reverse them (Pillow draws left to right)."""
    import arabic_reshaper
    try: from bidi import get_display
    except Exception: from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(text))


def _raqm_ok():
    try:
        from PIL import features
        if not features.check("raqm"): return False
        f = ImageFont.truetype(str(_find_any(["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"])), 30,
                               layout_engine=ImageFont.Layout.RAQM)
        Image.new("RGBA", (200, 80)).getbbox(); d = ImageDraw.Draw(Image.new("RGBA", (200, 80)))
        d.text((5, 5), "کے", font=f, direction="rtl", language="ur"); return True
    except Exception:
        return False


def _find_any(names):
    for n in names:
        for d in _FONT_DIRS:
            if (d / n).exists(): return d / n
    return None


def _glyph(f, ch, mode):
    im = Image.new("L", (90, 90), 0); d = ImageDraw.Draw(im)
    if mode == "raqm": d.text((10, 5), ch, font=f, fill=255, direction="rtl", language="ur")
    else: d.text((10, 5), ch, font=f, fill=255)
    return im.tobytes()


def _has_glyphs(path, mode):
    """True if the font really draws every Urdu letter (a missing letter draws as an empty box)."""
    try:
        eng = ImageFont.Layout.RAQM if mode == "raqm" else ImageFont.Layout.BASIC
        f = ImageFont.truetype(str(path), 40, layout_engine=eng)
        text = URDU_TEST if mode == "raqm" else shape(URDU_TEST)
        blank = _glyph(f, "\ue0ff", mode)
        return all(_glyph(f, ch, mode) != blank for ch in text if ch != " ")
    except Exception:
        return False



# ----------------------------------------------------------------------------- Nastaleeq without libraqm (HarfBuzz)
_HB = {}


def _hb(path):
    if path not in _HB:
        import uharfbuzz as hb
        blob = hb.Blob.from_file_path(str(path)); face = hb.Face(blob); _HB[path] = (hb, face, hb.Font(face))
    return _HB[path]


def _hb_shape(text, path, px):
    hb, face, font = _hb(path)
    text = re.sub(r"[A-Za-z0-9.%+\u0660-\u0669\u06f0-\u06f9]+", lambda m: m.group()[::-1], text)   # numbers/latin read left-to-right
    buf = hb.Buffer(); buf.add_str(text); buf.direction = "rtl"; buf.script = "Arab"; buf.language = "ur"
    hb.shape(font, buf, {})
    return buf.glyph_infos, buf.glyph_positions, px / face.upem


def hb_width(text, path, px):
    _, pos, s = _hb_shape(text, path, px)
    return sum(p.x_advance for p in pos) * s


def _flatten(ops, tx, ty, s):
    """TrueType outline (RecordingPen ops) -> list of polygons [(x, y), ...] in pixels (y down)."""
    from fontTools.pens.basePen import decomposeQuadraticSegment
    polys, cur, last = [], [], None
    def pt(p): return (tx + p[0] * s, ty - p[1] * s)
    def quad(p0, p1, p2, n=8):
        return [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0],
                 (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in [i / n for i in range(1, n + 1)]]
    for op, args in ops:
        if op == "moveTo": cur = [pt(args[0])]; last = args[0]
        elif op == "lineTo": cur.append(pt(args[0])); last = args[0]
        elif op == "qCurveTo":
            pts = list(args)
            if pts[-1] is None:                                   # closed contour made only of off-curve points
                pts = pts[:-1]; start = ((pts[-1][0] + pts[0][0]) / 2, (pts[-1][1] + pts[0][1]) / 2); last = start; cur = [pt(start)]; pts.append(start)
            for c, e in decomposeQuadraticSegment(pts):
                for q in quad(last, c, e): cur.append(pt(q))
                last = e
        elif op == "curveTo":
            c1, c2, e = args
            for i in range(1, 9):
                t = i / 8
                x = (1 - t) ** 3 * last[0] + 3 * (1 - t) ** 2 * t * c1[0] + 3 * (1 - t) * t * t * c2[0] + t ** 3 * e[0]
                y = (1 - t) ** 3 * last[1] + 3 * (1 - t) ** 2 * t * c1[1] + 3 * (1 - t) * t * t * c2[1] + t ** 3 * e[1]
                cur.append(pt((x, y)))
            last = e
        elif op in ("closePath", "endPath"):
            if len(cur) > 2: polys.append(cur)
            cur = []
    return polys


def hb_draw(img, text, path, px, x, y, fill, stroke=0, stroke_fill=(0, 0, 0, 255)):
    """Draw Nastaleeq text (left edge x, top y) onto an RGBA image. Same look as Pillow+raqm, but only needs uharfbuzz."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    hb, face, font = _hb(path)
    infos, pos, s = _hb_shape(text, path, px)
    ext = font.get_font_extents("ltr"); asc = ext.ascender * s; desc = -ext.descender * s
    width = sum(p.x_advance for p in pos) * s
    pad = int(px * 0.35) + stroke * 2 + 4; SS = 3
    w, h = int(width) + 2 * pad, int(asc + desc) + 2 * pad
    mask = Image.new("L", (w * SS, h * SS), 0)
    cx = 0.0
    for info, p in zip(infos, pos):
        pen = DecomposingRecordingPen(None) if False else None
        from fontTools.pens.recordingPen import RecordingPen
        pen = RecordingPen()
        try: font.draw_glyph_with_pen(info.codepoint, pen)
        except Exception: pen = None
        if pen is not None and pen.value:
            ox = pad + cx + p.x_offset * s; oy = pad + asc - p.y_offset * s
            polys = _flatten(pen.value, ox, oy, s)
            if polys:
                xs = [q[0] for pl in polys for q in pl]; ys = [q[1] for pl in polys for q in pl]
                bx0, by0 = int(min(xs)) - 2, int(min(ys)) - 2; bx1, by1 = int(max(xs)) + 3, int(max(ys)) + 3
                g = Image.new("L", ((bx1 - bx0) * SS, (by1 - by0) * SS), 0); gd = ImageDraw.Draw(g)
                def area(pl): return sum(pl[i][0] * pl[(i + 1) % len(pl)][1] - pl[(i + 1) % len(pl)][0] * pl[i][1] for i in range(len(pl)))
                sc = lambda pl: [((q[0] - bx0) * SS, (q[1] - by0) * SS) for q in pl]
                for pl in polys:
                    if area(pl) > 0: gd.polygon(sc(pl), fill=255)           # y flipped: positive area = outer contour
                for pl in polys:
                    if area(pl) <= 0: gd.polygon(sc(pl), fill=0)            # counters
                mask.paste(ImageChops.lighter(mask.crop((bx0 * SS, by0 * SS, bx1 * SS, by1 * SS)), g), (bx0 * SS, by0 * SS))
        cx += p.x_advance * s
    m = mask.resize((w, h), Image.LANCZOS)
    dest = (int(round(x)) - pad, int(round(y)) - pad)
    def put(color, mk):
        a = mk.point(lambda v: int(v * color[3] / 255))
        layer = Image.new("RGBA", (w, h), tuple(color[:3]) + (0,)); layer.putalpha(a)
        L, T = max(dest[0], 0), max(dest[1], 0); R, B = min(dest[0] + w, img.width), min(dest[1] + h, img.height)
        if R <= L or B <= T: return
        sub = layer.crop((L - dest[0], T - dest[1], R - dest[0], B - dest[1]))
        base = img.crop((L, T, R, B)); img.paste(Image.alpha_composite(base, sub), (L, T))
    if stroke: put(stroke_fill, m.filter(ImageFilter.MaxFilter(2 * stroke + 1)))
    put(fill, m)


_UR = {}
_JN_URLS = ["https://cdn.jsdelivr.net/npm/jameel-noori/fonts/jameel-noori-nastaleeq4.woff2",
            "https://unpkg.com/jameel-noori/fonts/jameel-noori-nastaleeq4.woff2"]


def _jameel():
    """factory\\fonts\\JameelNoori.ttf - made once from the free web font (needs internet one time)."""
    dst = ROOT / "factory" / "fonts" / "JameelNoori.ttf"
    if dst.exists() and dst.stat().st_size > 1_000_000: return dst
    try:
        dst.parent.mkdir(exist_ok=True); print("  getting Jameel Noori Nastaleeq (one time) ...", flush=True)
        data = None
        for u in _JN_URLS:
            try: data = _http_get(u, 180); break
            except Exception: continue
        if not data: return None
        _need("brotli"); _need("fontTools", "fonttools")
        import io

        from fontTools.ttLib import TTFont
        f = TTFont(io.BytesIO(data)); f.flavor = None; f.save(str(dst))
        return dst
    except Exception as e:
        print(f"  (Jameel Noori not available: {e})"); return None


def urdu_setup():
    """Pick the Urdu drawing method + font once. Result: {'mode': 'raqm'|'shaped'|None, 'path': Path}."""
    if _UR: return _UR
    modes = (["raqm"] if _raqm_ok() else []) + ["shaped"]
    def pick():
        folder = ROOT / "factory" / "fonts"
        own = sorted(folder.glob("*.ttf")) if folder.exists() else []
        cands = own + [p for p in (_find_any([n]) for n in _URDU_CAND) if p]
        for mode in modes:
            if mode == "shaped":
                try: import arabic_reshaper  # noqa
                except Exception: continue
            for p in cands:
                if _has_glyphs(p, mode): return {"mode": mode, "path": p}
        return None
    r = pick()
    try:                                                # Jameel Noori Nastaleeq, when the machine can shape it
        if _raqm_ok():
            jp = _jameel()
            if jp and _has_glyphs(jp, "raqm"): r = {"mode": "raqm", "path": jp}
    except Exception as e:
        print(f"  (Jameel Noori not used: {e})")
    try:                                                # no libraqm on this PC: HarfBuzz draws the Nastaleeq itself
        jp = ROOT / "factory" / "fonts" / "JameelNoori.ttf"
        if (os.environ.get("TK_FORCE_HB") == "1" or not _raqm_ok()) and jp.exists() and jp.stat().st_size > 1_000_000:
            if _need("uharfbuzz") and _need("fontTools", "fonttools"):
                _hb(jp); r = {"mode": "hb", "path": jp}
    except Exception as e:
        print(f"  (HarfBuzz Nastaleeq not used: {e})")
    if not r:                                           # last chance: download a free Urdu-capable font once
        try:
            dst = ROOT / "factory" / "fonts" / "NotoNaskhArabic[wght].ttf"; dst.parent.mkdir(exist_ok=True)
            print("  downloading a free Urdu font (one time) ...", flush=True)
            dst.write_bytes(_http_get(_NOTO_URL, 120)); r = pick()
        except Exception as e:
            print(f"  (could not download an Urdu font: {e})")
    _UR.update(r or {"mode": None, "path": None})
    print(f"  Urdu text: {_UR['mode']} / {_UR['path'].name if _UR['path'] else 'NO FONT'}")
    return _UR


def urdu(size, bold=True):
    u = urdu_setup()
    if not u["mode"]: return ImageFont.load_default()
    key = ("ur", size)
    if key not in _fc:
        eng = ImageFont.Layout.RAQM if u["mode"] == "raqm" else ImageFont.Layout.BASIC
        sz = int(size * 1.3) if "Jameel" in u["path"].name else size   # Nastaleeq draws small
        f = ImageFont.truetype(str(u["path"]), sz, layout_engine=eng)
        try:                                                # variable font: take the bold weight
            if "wght" in u["path"].name or "[" in u["path"].name: f.set_variation_by_name("Bold")
        except Exception: pass
        _fc[key] = f
    return _fc[key]


_AR_DIG = str.maketrans("0123456789", "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9")


def clean_ur(text):
    """Swap characters that the chosen Urdu font cannot draw (they show as boxes)."""
    u = _UR or {}
    if u.get("path") is not None and "Jameel" in u["path"].name: return text
    t = text.replace("\u2014", "\u060c").replace("\u2013", "\u060c").replace("\u00b7", " ").replace(":", "\u060c")
    t = t.replace(",", "\u060c").replace("?", "\u061f").replace(";", "\u061b").replace("!", "").replace(".", "\u06d4")
    t = t.replace("(", "").replace(")", "").replace('"', "").replace("-", " ").replace("/", " ").replace("%", "")
    return t.translate(_AR_DIG)


def has_rtl(s): return any("\u0600" <= c <= "\u06ff" for c in s)


def tlen(d, text, f, rtl=False):
    if not rtl: return d.textlength(text, font=f)
    u = urdu_setup(); text = clean_ur(text)
    if u["mode"] == "hb": return hb_width(text, u["path"], f.size)
    if u["mode"] == "raqm": return d.textlength(text, font=f, direction="rtl", language="ur")
    return d.textlength(shape(text) if u["mode"] else text, font=f)


def wrap(d, text, f, maxw, rtl=False):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if tlen(d, t, f, rtl) <= maxw: cur = t
        else:
            if cur: lines.append(cur)
            cur = w
    if cur: lines.append(cur)
    return lines


def draw_at(d, text, f, x, y, fill, rtl=False, stroke=0, stroke_fill=(0, 0, 0, 255)):
    """Draw text with its left edge at x."""
    if rtl: urdu_setup(); text = clean_ur(text)
    kw = dict(font=f, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill)
    if rtl:
        u = urdu_setup()
        if u["mode"] == "hb": hb_draw(d._image, text, u["path"], f.size, x, y, fill, stroke, stroke_fill); return
        if u["mode"] == "raqm": d.text((x, y), text, direction="rtl", language="ur", **kw); return
        if u["mode"] == "shaped": text = shape(text)
    d.text((x, y), text, **kw)


def draw_c(d, text, f, cx, y, fill, rtl=False, stroke=0, stroke_fill=(0, 0, 0, 255)):
    draw_at(d, text, f, cx - tlen(d, text, f, rtl) / 2, y, fill, rtl, stroke, stroke_fill)


# ----------------------------------------------------------------------------- overlay pictures
def sub_png(ur, en, dst, show_en=False):
    """Subtitle: Urdu (and optionally English) at the bottom, on a soft dark band."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    fu, fe = urdu(64), latin(36)
    blocks = []                                    # (text, font, rtl, height)
    if ur:
        for ln in wrap(d, ur, fu, 1500, True)[:2]: blocks.append((ln, fu, True, 88))
    if show_en and en:
        for ln in wrap(d, en, fe, 1500)[:2]: blocks.append((ln, fe, False, 50))
    if not blocks: img.save(dst); return
    total = sum(b[3] for b in blocks); widest = max(tlen(d, b[0], b[1], b[2]) for b in blocks)
    pad = 26; bottom = H - 52; top = bottom - total - 2 * pad
    d.rounded_rectangle([(W - widest) / 2 - 44, top, (W + widest) / 2 + 44, bottom], radius=22, fill=(0, 0, 0, 150))
    y = top + pad - 4
    for text, f, rtl, h in blocks:
        draw_c(d, text, f, W / 2, y, (255, 255, 255, 255) if rtl else (255, 214, 120, 255), rtl, stroke=2)
        y += h
    img.save(dst)


def key_png(en, ur, dst):
    """Key name / date panel in the top-left corner."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    fe, fu = latin(50), urdu(50)
    w1 = tlen(d, en, fe) if en else 0; w2 = tlen(d, ur, fu, True) if ur else 0
    w = max(w1, w2) + 70; h = (64 if en else 0) + (72 if ur else 0) + 30
    x0, y0 = 60, 60
    d.rectangle([x0, y0, x0 + w, y0 + h], fill=(0, 0, 0, 165))
    d.rectangle([x0, y0, x0 + 10, y0 + h], fill=(225, 170, 60, 255))
    y = y0 + 12
    if en: d.text((x0 + 36, y), en, font=fe, fill=(255, 255, 255, 255)); y += 64
    if ur: draw_at(d, ur, fu, x0 + w - 28 - w2, y, (255, 214, 120, 255), True)
    img.save(dst)


def _noise_bg(c1, c2, seed=3):
    rng = np.random.default_rng(seed)
    y = np.linspace(0, 1, H)[:, None, None]
    base = (np.array(c1)[None, None, :] * (1 - y) + np.array(c2)[None, None, :] * y) * np.ones((H, W, 3))
    xx, yy = np.meshgrid(np.linspace(-1, 1, W), np.linspace(-1, 1, H))
    glow = np.exp(-((xx * 0.8) ** 2 + (yy * 1.1) ** 2) * 2.2)[:, :, None] * np.array([70, 42, 18])[None, None, :]
    noise = rng.normal(0, 5, (H, W, 1))
    return Image.fromarray(np.clip(base + glow + noise, 0, 255).astype("uint8"))


def _star(d, cx, cy, r, rot, fill):
    pts = []
    for k in range(16):
        ang = rot + k * math.pi / 8; rr = r if k % 2 == 0 else r * 0.72
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    d.polygon(pts, outline=fill)


def card_bg(dst, seed=3, warm=True):
    """Dark textured background with a faint geometric star - used for title cards and missing pictures."""
    bg = _noise_bg((34, 22, 16) if warm else (16, 22, 34), (8, 6, 6) if warm else (6, 8, 12), seed)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    for k, r in enumerate((470, 400, 330, 260)):
        _star(d, W / 2, H / 2, r, k * math.pi / 16, (225, 170, 60, 38 + 10 * k))
        d.ellipse([W / 2 - r * 0.97, H / 2 - r * 0.97, W / 2 + r * 0.97, H / 2 + r * 0.97], outline=(225, 170, 60, 22))
    d.rectangle([40, 40, W - 40, H - 40], outline=(225, 170, 60, 90), width=3)
    d.rectangle([58, 58, W - 58, H - 58], outline=(225, 170, 60, 45), width=1)
    bg = Image.alpha_composite(bg.convert("RGBA"), ov).convert("RGB")
    bg.save(dst, quality=93)


def card_text(dst, lines, y_center=H // 2):
    """lines: list of (text, size, color, is_urdu)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    items = []
    for text, size, color, rtl in lines:
        f = urdu(size) if rtl else latin(size)
        for ln in wrap(d, text, f, W - 420, rtl)[:3]: items.append((ln, f, color, rtl, int(f.size * 1.5) if rtl else int(size * 1.35)))   # Nastaleeq is tall: give it room
    total = sum(i[4] for i in items); y = y_center - total // 2
    for ln, f, color, rtl, h in items:
        draw_c(d, ln, f, W / 2, y, color, rtl, stroke=3); y += h
    img.save(dst)


def _extract_frame(media_path, dst_jpg):
    """Extract a clean RGB still from an image or video file (used for blurred title-card backgrounds)."""
    p = Path(media_path)
    if p.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
        r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", "-ss", "0.5",
                            "-i", str(p), "-frames:v", "1", "-q:v", "2", str(dst_jpg)], capture_output=True)
        if r.returncode != 0 or not Path(dst_jpg).exists():
            subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                            "-i", str(p), "-frames:v", "1", "-q:v", "2", str(dst_jpg)], capture_output=True)
        return Path(dst_jpg) if Path(dst_jpg).exists() else None
    return p


def blurred_card_bg(src_media, dst, seed=3, warm=True, work_dir=None):
    """Blurred, darkened scene image with subtle gold accents for title & chapter cards (Fix 2c).
    Falls back to card_bg() only when no scene/neighbor picture exists."""
    im = None
    if src_media and Path(src_media).exists():
        try:
            tmp = (Path(work_dir) if work_dir else Path(dst).parent) / f"_cbg_fr_{seed}.jpg"
            fp = _extract_frame(src_media, tmp)
            if fp and Path(fp).exists():
                im = Image.open(fp).convert("RGB")
        except Exception:
            im = None
    if im is None:
        card_bg(dst, seed=seed, warm=warm); return False
    r = max(W / im.width, H / im.height)
    im = im.resize((int(math.ceil(im.width * r)), int(math.ceil(im.height * r))), Image.LANCZOS)
    l, t = max(0, (im.width - W) // 2), max(0, (im.height - H) // 2)
    bg = im.crop((l, t, l + W, t + H)).filter(ImageFilter.GaussianBlur(28))
    # Darken & add gentle radial vignette so white/gold Urdu & English text pops cleanly
    bg = Image.blend(bg, Image.new("RGB", (W, H), (8, 8, 12)), 0.58)
    arr = np.asarray(bg, dtype=np.float32)
    yy, xx = np.mgrid[0:H, 0:W]
    vig = ((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.65)) ** 2
    arr *= np.clip(1.0 - 0.35 * vig, 0.45, 1.0)[:, :, None]
    bg = Image.fromarray(np.clip(arr, 0, 255).astype("uint8")).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    d.rectangle([48, 48, W - 48, H - 48], outline=(225, 170, 60, 105), width=2)
    d.rectangle([W // 2 - 140, H - 115, W // 2 + 140, H - 111], fill=(225, 170, 60, 170))
    Image.alpha_composite(bg, ov).convert("RGB").save(dst, quality=92)
    return True


def animated_card_clip(bg_jpg, text_png, frames, out):
    """Slow push-in blurred background + smooth upward slide-in & fade text animation (Fix 2c).
    Decodes text_png once in RAM (no -loop 1 disk re-reads) so Google Drive and Colab compose fast."""
    T = frames / FPS
    bw, bh = int(W * 1.12), int(H * 1.12)
    bg_f = (f"[0:v]scale={bw}:{bh},zoompan=z='min(1+0.08*on/{frames},1.08)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},{GRADE}[bg]")
    if text_png and Path(text_png).exists():
        fo = max(T - 0.42, 0.65)
        txt_f = (f"[1:v]format=rgba,loop=loop=-1:size=1:start=0,setpts=N/({FPS}*TB),"
                 f"fade=t=in:st=0.12:d=0.45:alpha=1,fade=t=out:st={fo:.2f}:d=0.38:alpha=1[tx]")
        ov_f = "[bg][tx]overlay=x=0:y='if(lt(t\\,0.55)\\,26*(1-t/0.55)*(1-t/0.55)\\,0)':shortest=1,format=yuv420p[v]"
        run(["-i", bg_jpg, "-i", text_png,
             "-filter_complex", f"{bg_f};{txt_f};{ov_f}", "-map", "[v]",
             "-frames:v", frames, "-c:v", "libx264", "-preset", PRESET, "-crf", CRF,
             "-pix_fmt", "yuv420p", "-r", FPS, out])
    else:
        run(["-i", bg_jpg, "-vf", f"scale={bw}:{bh},zoompan=z='min(1+0.08*on/{frames},1.08)':"
             f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS},{GRADE},format=yuv420p",
             "-frames:v", frames, "-c:v", "libx264", "-preset", PRESET, "-crf", CRF,
             "-pix_fmt", "yuv420p", "-r", FPS, out])


# ----------------------------------------------------------------------------- pictures
def find_pic(ep, stem):
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        p = IMGS / ep / f"{stem}{ext}"
        if p.exists(): return p
    return None


def find_vid(ep, stem):
    """A real video clip dropped into images\\<ep>\\ with the shot's name (for example 01a.mp4) is used instead of a picture."""
    for ext in (".mp4", ".mov", ".webm", ".mkv"):
        p = IMGS / ep / f"{stem}{ext}"
        if p.exists(): return p
    return None


import paths as _paths

FLOW = _paths.FLOW
_MEDIA = (".jpg", ".jpeg", ".png", ".webp", ".mp4", ".mov", ".webm", ".mkv")


def flow_file(ep, n):
    """Flow/tkNNN/07.jpg or 07.mp4 ... = the Google Flow output number n (saved by hand)."""
    try: n = f"{int(n):02d}"
    except (TypeError, ValueError): return None
    for name in (n, n.lstrip("0") or "0"):                       # 07.jpg, or 7.jpg if the zero was forgotten
        for ext in _MEDIA:
            p = FLOW / ep / f"{name}{ext}"
            if p.exists() and p.stat().st_size > 1000: return p
    return None


def take_flow(ep, stem, n):
    """Copy Flow output n into images/tkNNN/<stem>.<ext> (only when it is new or changed). Returns the copy or None."""
    src = flow_file(ep, n)
    if not src: return None
    folder = IMGS / ep; folder.mkdir(parents=True, exist_ok=True)
    dst = folder / f"{stem}{src.suffix.lower()}"
    if dst.exists() and dst.stat().st_size == src.stat().st_size and dst.stat().st_mtime >= src.stat().st_mtime: return dst
    for e in _MEDIA: (folder / f"{stem}{e}").unlink(missing_ok=True)
    shutil.copy2(src, dst); return dst


def flow_newer(ep, data, t):
    """True if a Flow output used by this episode was saved after time t (the video must be made again)."""
    co = data.get("cold_open")
    if isinstance(co, dict) and co.get("flow") is not None:
        p = flow_file(ep, co["flow"])
        if p and p.stat().st_mtime > t: return True
    for si, sc in enumerate(data.get("scenes", []), 1):
        for sh in norm_shots(si, sc):
            if sh.get("flow") is None: continue
            p = flow_file(ep, sh["flow"])
            if p and p.stat().st_mtime > t: return True
    return False


def vid_seconds(src):
    r = subprocess.run([ffmpeg(), "-hide_banner", "-i", str(src)], capture_output=True, text=True, errors="ignore")
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", r.stderr or "")
    return int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0


def video_clip(src, frames, out, fade_in=0.0):
    """A video clip (e.g. from Google Flow) for one shot. It is never looped (a restart looks cheap): if the clip is
    shorter than the shot it is slowed down a little (max 1.6x) and its last frame is held."""
    need = frames / FPS; have = vid_seconds(src)
    slow = min(max(need / have, 1.0), 1.6) if have > 0 else 1.0
    pre = f"setpts={slow:.4f}*PTS," if slow > 1.001 else ""
    fin = f",fade=t=in:st=0:d={fade_in:.2f}" if fade_in > 0 else ""
    vf = (f"{pre}fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},{GRADE},noise=alls=3:allf=t,"
          f"tpad=stop_mode=clone:stop_duration={need + 1:.2f}{fin},format=yuv420p")
    run(["-i", src, "-vf", vf, "-frames:v", frames, "-an", "-c:v", "libx264", "-preset", PRESET,
         "-crf", CRF, "-pix_fmt", "yuv420p", "-r", FPS, out])


def norm_shots(si, sc):
    """Every scene gets a list of shot dicts: {stem, search, kind, ur, en, w}."""
    out = []
    raw = sc.get("shots") or []
    if not raw:                                      # old style: one picture per scene
        raw = [{"img": f"{sc.get('image', si):02d}"}]
    for k, s in enumerate(raw):
        if isinstance(s, str): s = {"search": s}
        s = dict(s)
        if s.get("skip"): continue                       # checked by hand: wrong picture -> shot dropped (letters of the others stay the same)
        s.setdefault("img", f"{si:02d}{chr(97 + k)}"); s["stem"] = s["img"]
        s.setdefault("w", 1.0)
        out.append(s)
    return out


def cover2x(src, dst, w=W, h=H):
    """Prepare overscanned 16:9 canvas for smooth zoom/pan.
    Uses 1.4x overscan (2688x1512) instead of 2x (4K) so zoompan runs ~2x faster while still covering max 1.34x zoom,
    and runs AI super-resolution (FSRCNN) only when the source image is genuinely smaller than 1080p (Fix 7)."""
    im = Image.open(src).convert("RGB")
    scale = max(1.40, 1.0 + ZOOM + 0.06)
    tw, th = int(round(w * scale)), int(round(h * scale))
    if w > h and im.height > im.width * 0.95:          # tall picture (a mask, a statue, a portrait): show ALL of it over a soft blurred copy
        bg = im.resize((tw, int(im.height * tw / im.width) + 1), Image.BILINEAR)
        t = (bg.height - th) // 2; bg = bg.crop((0, t, tw, t + th)).filter(ImageFilter.GaussianBlur(42))
        bg = Image.blend(bg, Image.new("RGB", bg.size, (0, 0, 0)), 0.45)
        fh = int(th * 0.94)
        if im.height < h * 0.85:
            try:
                import enhance; im = enhance.upscale(im, min(fh / im.height, 2.5))
            except Exception as e: print(f"    (sharp enlarging skipped: {e})")
        fg = im.resize((int(im.width * fh / im.height), fh), Image.LANCZOS)
        bg.paste(fg, ((tw - fg.width) // 2, (th - fh) // 2)); bg.save(dst, quality=92); return
    if im.width < w * 0.90 or im.height < h * 0.90:    # genuinely small picture (< ~1728x972): AI super-resolution first
        r_sr = max(w / im.width, h / im.height)
        if r_sr > 1.15:
            try:
                import enhance; im = enhance.upscale(im, r_sr)
            except Exception as e: print(f"    (sharp enlarging skipped: {e})")
    r = max(tw / im.width, th / im.height)
    im = im.resize((int(im.width * r) + 1, int(im.height * r) + 1), Image.LANCZOS)
    l, t = (im.width - tw) // 2, (im.height - th) // 2
    im.crop((l, t, l + tw, t + th)).save(dst, quality=92)


ZOOM = float(os.environ.get("TK_ZOOM", "0.34"))          # how far a picture zooms during one shot (0.24 = the old, slower move)
SPLIT_S = float(os.environ.get("TK_SPLIT", "5.5"))        # a picture shown longer than this (seconds) gets a second, different move
_Z = f"{ZOOM:.3f}"; _P = f"{1 + ZOOM * 0.8:.3f}"
MOTIONS = [
    (f"min(1+{_Z}*on/{{F}},1+{_Z})", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                     # push in
    (_P, "(iw-iw/zoom)*on/{F}", "ih/2-(ih/zoom/2)"),                                              # pan right
    (f"max(1+{_Z}-{_Z}*on/{{F}},1)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),                     # pull out
    (_P, "(iw-iw/zoom)*(1-on/{F})", "ih/2-(ih/zoom/2)"),                                          # pan left
    (f"min(1+{_Z}*on/{{F}},1+{_Z})", "(iw-iw/zoom)*0.25", "(ih-ih/zoom)*(0.9-0.8*on/{F})"),       # drift up-left
    (f"min(1+{_Z}*on/{{F}},1+{_Z})", "(iw-iw/zoom)*0.75", "(ih-ih/zoom)*(0.1+0.8*on/{F})"),       # drift down-right
]
TRANS = ["fade", "smoothleft", "dissolve", "smoothright", "slideleft", "fadeblack", "wipeleft", "circleopen"]
GRADE = "eq=contrast=1.06:saturation=1.10:gamma=0.97,vignette=PI/5"


def shot_clip(img2x, frames, motion, out, fade_in=0.0):
    z, x, y = [k.replace("{F}", str(frames)) for k in MOTIONS[motion % len(MOTIONS)]]
    fin = f",fade=t=in:st=0:d={fade_in:.2f}" if fade_in > 0 else ""
    vf = f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={W}x{H}:fps={FPS},{GRADE},noise=alls=3:allf=t{fin},format=yuv420p"
    run(["-i", img2x, "-vf", vf, "-frames:v", frames, "-c:v", "libx264", "-preset", PRESET, "-crf", CRF,
         "-pix_fmt", "yuv420p", "-r", FPS, out])


WM_PNG = [None]
OVERLAYS_ON = os.environ.get("TK_OVERLAYS", "1") != "0"      # names/titles of people + locator maps  (TK_OVERLAYS=0 = off)
SKETCH_ON = os.environ.get("TK_SKETCH", "1") != "0"          # pencil sketch of the main person


def make_watermark(path):
    """Small see-through channel mark in the top-right corner (Urdu name + English name)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    a = 85
    fe = latin(20, True); fu = urdu(27, True)
    en = channel.NAME.upper(); ur = channel.NAME_UR
    we = tlen(d, en, fe); wu = tlen(d, ur, fu, True) if ur else 0
    x_right = W - 36
    draw_at(d, en, fe, x_right - we, 82 if ur else 40, (255, 255, 255, a), stroke=1, stroke_fill=(0, 0, 0, 70))
    if ur: draw_at(d, ur, fu, x_right - wu, 34, (255, 255, 255, a), rtl=True, stroke=1, stroke_fill=(0, 0, 0, 70))
    img.save(path); return str(path)


def compose(clips, vis, overlays, out, ep_seed=0):
    """One pass: cross-fade the shot clips (clips[j] is vis[j]+XF frames long, the last one vis[-1])
    and burn the overlays on top.  overlays: [(png, start_s, end_s, fade)] or [(png, start_s, end_s, fade, slide)].
    Each overlay PNG is decoded ONCE in RAM (instead of -loop 1 disk re-reads) for major speed gains (Fix 7).
    Output has sum(vis) frames."""
    total = sum(vis); n = len(clips)
    args = []
    for c in clips: args += ["-i", c]
    for ov_item in overlays: args += ["-i", ov_item[0]]
    wm = WM_PNG[0] if WM_PNG and WM_PNG[0] and Path(WM_PNG[0]).exists() else None
    if wm: args += ["-i", wm]
    parts, prev, acc = [], "[0:v]", 0
    for k in range(1, n):
        acc += vis[k - 1]
        tr = TRANS[(ep_seed + k - 1) % len(TRANS)]
        parts.append(f"{prev}[{k}:v]xfade=transition={tr}:duration={XF / FPS:.4f}:offset={acc / FPS:.4f}[x{k}]")
        prev = f"[x{k}]"
    for k, ov_item in enumerate(overlays):
        png, a, b, fade = ov_item[:4]
        slide = ov_item[4] if len(ov_item) > 4 else False
        src = f"[{n + k}:v]"
        if fade:
            parts.append(f"{src}format=rgba,loop=loop=-1:size=1:start=0,setpts=N/({FPS}*TB),"
                         f"fade=t=in:st={a:.2f}:d=0.38:alpha=1,fade=t=out:st={max(b - 0.35, a):.2f}:d=0.35:alpha=1[o{k}]")
            src = f"[o{k}]"
            sh_flag = ":shortest=1"
        else:
            sh_flag = ""
        if slide:
            yexpr = f"'if(lt(t-{a:.2f}\\,0.50)\\,22*pow(1-max(0\\,t-{a:.2f})/0.50\\,2)\\,0)'"
            parts.append(f"{prev}{src}overlay=x=0:y={yexpr}{sh_flag}:enable='between(t,{a:.3f},{b:.3f})'[y{k}]")
        else:
            parts.append(f"{prev}{src}overlay=0:0{sh_flag}:enable='between(t,{a:.3f},{b:.3f})'[y{k}]")
        prev = f"[y{k}]"
    if wm:
        parts.append(f"{prev}[{n + len(overlays)}:v]overlay=0:0[wm]"); prev = "[wm]"
    if not parts: parts.append(f"{prev}null[z]"); prev = "[z]"
    run(args + ["-filter_complex", ";".join(parts), "-map", prev, "-frames:v", total, "-c:v", "libx264",
                "-preset", PRESET, "-crf", FINAL_CRF, "-pix_fmt", "yuv420p", "-r", FPS, out], final=True)


# ----------------------------------------------------------------------------- Wikimedia Commons
_DOH = {}
_KNOWN_IP = {"commons.wikimedia.org": "103.102.166.224", "en.wikipedia.org": "103.102.166.224",
             "upload.wikimedia.org": "103.102.166.240", "www.wikidata.org": "103.102.166.224"}   # Wikimedia edge addresses (checked 2026-11-12)


def _doh(host):
    """Backup DNS: ask Google / Cloudflare directly (by IP) when this computer's own DNS cannot find the site."""
    if host in _DOH: return _DOH[host]
    import ssl
    import urllib.request
    for base in ("https://8.8.8.8/resolve?name=%s&type=A", "https://1.1.1.1/dns-query?name=%s&type=A", "https://dns.google/resolve?name=%s&type=A"):
        try:
            req = urllib.request.Request(base % host, headers={"accept": "application/dns-json", "User-Agent": UA})
            try: raw = urllib.request.urlopen(req, timeout=15).read()
            except Exception: raw = urllib.request.urlopen(req, timeout=15, context=ssl._create_unverified_context()).read()
            j = json.loads(raw.decode())
            ips = [a["data"] for a in j.get("Answer", []) if a.get("type") == 1]
            if ips: _DOH[host] = ips[0]; return ips[0]
        except Exception: continue
    _DOH[host] = _KNOWN_IP.get(host)                                   # last resort: address written into the program
    return _DOH[host]


def _get_via_ip(url, timeout=60):
    import http.client
    import socket
    import ssl
    import urllib.parse
    import urllib.request
    u = urllib.parse.urlparse(url); host = u.hostname; ip = _doh(host)
    if not ip: raise OSError("backup DNS also failed for " + host)
    curl = shutil.which("curl") or shutil.which("curl.exe")
    if curl:
        r = subprocess.run([curl, "-L", "-f", "-s", "-S", "--connect-timeout", "10", "--max-time", str(min(timeout, 45)), "--retry", "2", "--resolve", f"{host}:443:{ip}", "-A", UA, url], capture_output=True)
        if r.returncode == 0 and r.stdout: return r.stdout
    ctx = ssl.create_default_context()

    class Conn(http.client.HTTPSConnection):
        def connect(self):
            sock = socket.create_connection((ip, self.port or 443), self.timeout)
            self.sock = ctx.wrap_socket(sock, server_hostname=host)

    class H(urllib.request.HTTPSHandler):
        def https_open(self, req): return self.do_open(Conn, req)
    op = urllib.request.build_opener(H())
    op.addheaders = [("User-Agent", UA)]
    return op.open(url, timeout=timeout).read()


def _http_get(url, timeout=60):
    curl = shutil.which("curl") or shutil.which("curl.exe")
    if curl:
        r = subprocess.run([curl, "-L", "-f", "-s", "-S", "--connect-timeout", "10", "--max-time", str(min(timeout, 45)), "--retry", "2", "-A", UA, url], capture_output=True)
        if r.returncode == 0 and r.stdout: return r.stdout
    import ssl
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try: return urllib.request.urlopen(req, timeout=timeout).read()
    except Exception:
        try: return urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context()).read()
        except Exception as e2:
            try: return _get_via_ip(url, timeout)                      # this computer's DNS cannot find the site -> backup DNS
            except Exception as e3: raise e2 if "11001" not in str(e2) and "getaddrinfo" not in str(e2) else e3


def _clean(s): return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s or "")).strip()


# Safety: never show banned-organisation / militant / separatist material (a flag of such a group can put the presenter in danger in Pakistan)
_BAN = re.compile(r"\bBLA\b|baloch(istan)? liberation|liberation army|\bBLF\b|\bBRA\b|separatis|insurgen|militant|terror|rebel|guerr|fighters|"
                  r"flag|banner|emblem|massacre|attack|bombing|jaish|lashkar|\bTTP\b|\bISIS\b|al-?qaeda|extremis|jihad|suicide|"
                  r"taliban|offensive|pompeo|negotiat|mutin|assassinat|hoplite|killing|mad ?max|fury|execut|corpse|prison|guantanamo", re.I)


def purge_banned(ep, data=None):
    """Delete already-downloaded pictures that break the safety rule, and refresh shots the script asked to refresh."""
    folder = IMGS / ep; n = 0
    cf = folder / "credits.txt"; uf = folder / "commons_used.json"
    if cf.exists():
        keep = []
        for ln in cf.read_text(encoding="utf-8").splitlines():
            stem = ln.split("|")[0].strip(); title = ln.split("|")[1] if "|" in ln else ""
            if _BAN.search(title):
                for ext in (".jpg", ".jpeg", ".png", ".webp"):
                    f = folder / f"{stem}{ext}"
                    if f.exists(): f.unlink(); n += 1
            else: keep.append(ln)
        if n: cf.write_text("\n".join(keep), encoding="utf-8")
    rp = (data or {}).get("refresh_pics") or {}
    mark = folder / f".refresh_v{rp.get('v', 0)}"
    if rp.get("all") and not mark.exists():                      # start the pictures again from scratch
        for f in folder.glob("*"):
            if re.fullmatch(r"\d\d[a-z]\.(jpg|jpeg|png|webp)", f.name) and f.stem not in (rp.get("keep") or []): f.unlink(); n += 1
        for nm in ("commons_used.json", "credits.txt"):
            if (folder / nm).exists(): (folder / nm).unlink()
        mark.write_text("done", encoding="utf-8")
    if rp.get("stems") and not mark.exists():
        for stem in rp["stems"]:
            for ext in (".jpg", ".jpeg", ".png", ".webp"):
                f = folder / f"{stem}{ext}"
                if f.exists(): f.unlink(); n += 1
        mark.write_text("done", encoding="utf-8")
    rv = (data or {}).get("rerender_v")
    rm = folder / f".rerender_v{rv}"
    if rv and not rm.exists():
        rm.write_text("done", encoding="utf-8"); n += 1                  # forces the video to be made again once
    return n


_COMMONS_DEAD = [False]
_OTHER_USED = {}
_JUNK = re.compile(r"\d{6}-[A-Z]-[A-Z0-9]{4,}|\bnato\b|air force|\bisaf\b|ten-miler|airbus|a310|airlines?|super ?market|grande|express train|railway|carpets? being|pomegranate|rubab|butterfly|forget-me-not|genetic|\d{6}-D-|\bnavy\b|\bseals?\b|\barmy\b|marines?\b|operation|soldier|troop|military|\busace\b|cricket|\bvs\b|shahid|shaheen|imran|bhutto|hilal|feld|restaurant|kabab|kebab|bread|hound|stadium|economic forum|\bwef\b|literacy|princes of hope|kartarpur|gurdwara|genealogy library|nordisk|webley|revolver|guardi|football|player|parable|unforgiving|graph\b|mercedes|jersey|\bgym\b|concert|actor|actress|singer|minister|president|chief of|general\b|screenshot|microsoft|office|powerpoint|interchange|cloverleaf|unleashing|marin|dominican|infobox|logo|icon|flag|ribbon|symbol|seal_of|coat_of|signature|blank|edit-|wikidata|question_book|commons-|stub|\.svg|medal|emblem", re.I)

# Fix 1b: expanded search-result blocklist (checked on filename + Wikimedia description/categories)
_SEARCH_BLOCK = re.compile(
    r"\b(?:magazine|journal|book)?[\s_-]*cover\b|front[\s_-]*cover|\blogo\b|\bicon\b|"
    r"\bskyline\b|\bhotel\b|\bskyscraper\b|\bdowntown\b|\bshopping[\s_-]*mall\b|\bairport\b|\bhighway\b|"
    r"\bcoal[\s_-]*min(?:e|ing)\b|\bopen[\s_-]*cast\b|\bstrip[\s_-]*min(?:e|ing)\b|"
    r"\b(?:us[\s_-]*)?army\b|\bmilitary\b|\busace\b|\bnato\b|\bnavy\b|\bmarines?\b|\btroops?\b|\bsoldiers?\b|\bhumvee\b|"
    r"\bwound(?:s|ed)?\b|\babscess\b|\bulcer\b|\bnecrosis\b|\blesion\b|\bincision\b|\bsuture\b|"
    r"\bblood(?:y)?\b|\bhemorrhage\b|\bhaemorrhage\b|\bgore\b|\bautopsy\b|\bcadaver\b|\bgangrene\b|\btumor\b|\bbiopsy\b|"
    r"surgery[\s_-]*in[\s_-]*progress|surgical[\s_-]*procedure|open[\s_-]*surgery|operating[\s_-]*(?:room|theatre|theater)|"
    r"\bamputat(?:ion|ed)\b", re.I
)
_MAP_ONLY = re.compile(r"\bmap_of\b|\blocator\b|\bblank[\s_-]*map\b|\blocation[\s_-]*map\b|\bmap\b", re.I)
_ANIMALS = re.compile(
    r"\b(wolf|wolves|dog|dogs|cat|cats|bird|birds|butterfly|butterflies|insect|insects|fish|bear|bears|deer|"
    r"fox|foxes|spider|snake|frog|rabbit|cow|pig|goat|sheep|monkey|lion|tiger|whale|shark|owl|eagle|duck|"
    r"chicken|rat|mouse|beetle|moth|horse|camel|elephant)\b", re.I
)


def _check_search_candidate(title, ii, query="", sentence="", rejections=None):
    """Validate one Wikimedia search candidate (Fix 1b). Returns (True, item) or (False, reason)."""
    def _rej(reason):
        if rejections is not None:
            rejections.append(f"{title} — {reason}")
        return False, reason

    if ii.get("mime") not in ("image/jpeg", "image/png"):
        return _rej(f"unsupported type ({ii.get('mime')})")
    w, h = int(ii.get("width", 0) or 0), int(ii.get("height", 0) or 0)
    if w < 1000 or h < 500:
        return _rej(f"too small ({w}x{h}, need >=1000px wide)")
    if h > w * 0.9:
        return _rej(f"portrait-shaped ({w}x{h}, height > 0.9*width)")
    meta = ii.get("extmetadata", {}) or {}
    lic = _clean(meta.get("LicenseShortName", {}).get("value"))
    if not lic or re.search(r"fair use|non-?commercial|\bNC\b|\bND\b", lic, re.I):
        return _rej(f"non-free/missing licence ({lic or 'none'})")

    desc = " ".join(_clean(meta.get(k, {}).get("value")) for k in ("ObjectName", "ImageDescription", "Categories"))
    title_sp = re.sub(r"[_\-.]+", " ", title)
    hay = re.sub(r"[_\-.]+", " ", f"{title} {desc}")
    if _BAN.search(hay):
        return _rej("safety blocklist")
    m_junk = _JUNK.search(title) or _JUNK.search(title_sp)
    if m_junk:
        return _rej(f"blocklist filename ('{m_junk.group(0)}')")
    m_blk = _SEARCH_BLOCK.search(hay)
    if m_blk:
        return _rej(f"blocklist match ('{m_blk.group(0)}')")

    ctx = f"{query} {sentence}".lower()
    if "map" not in ctx and _MAP_ONLY.search(title_sp):
        return _rej("map-only image (map not requested)")

    ani_hay = re.sub(r"[_\-.]+", " ", f"{title} {_clean(meta.get('ObjectName', {}).get('value'))} {_clean(meta.get('ImageDescription', {}).get('value'))[:200]}")
    m_ani = _ANIMALS.search(ani_hay)
    if m_ani:
        ani = m_ani.group(1).lower()
        stem = ani.rstrip("s")
        if ani not in ctx and stem not in ctx:
            return _rej(f"unrelated animal ('{ani}' not in sentence)")

    return True, dict(
        url=ii.get("thumburl") or ii.get("url"),
        title=title,
        license=lic,
        author=_clean(meta.get("Artist", {}).get("value"))[:90],
        page=ii.get("descriptionurl", ""),
        width=w, height=h,
    )


def commons_file(name, rejections=None):
    """Fetch an EXACT Wikimedia Commons file (Fix 1a): {"commons": "File:Edwin Smith Papyrus v2.jpg"}.
    Checks free licence + safety blocklist and returns dict(url, title, license, author, page, width, height) or None."""
    from urllib.parse import quote
    title = str(name or "").strip()
    if not title:
        return None
    if not title.lower().startswith("file:"):
        title = "File:" + title
    if _BAN.search(title):
        if rejections is not None: rejections.append(f"{title} — safety blocklist")
        return None

    endpoints = [
        "https://commons.wikimedia.org/w/api.php?action=query&format=json&redirects=1&prop=imageinfo&iiprop=url|size|mime|extmetadata&iiurlwidth=3840&titles=",
        "https://en.wikipedia.org/w/api.php?action=query&format=json&redirects=1&prop=imageinfo&iiprop=url|size|mime|extmetadata&iiurlwidth=3840&titles=",
    ]
    if _COMMONS_DEAD[0]:
        endpoints = endpoints[::-1]
    data = None
    for ep_url in endpoints:
        try:
            data = json.loads(_http_get(ep_url + quote(title), 60).decode("utf-8", "ignore"))
            pages = list((data.get("query", {}).get("pages", {})).values())
            if pages and pages[0].get("imageinfo"):
                break
        except Exception:
            continue
    if not data:
        if rejections is not None: rejections.append(f"{title} — Commons/Wikipedia lookup failed")
        return None
    for p in (data.get("query", {}).get("pages", {})).values():
        ii = (p.get("imageinfo") or [{}])[0]
        if not ii or not (ii.get("thumburl") or ii.get("url")):
            continue
        if ii.get("mime") not in ("image/jpeg", "image/png", "image/webp", "image/tiff"):
            if rejections is not None: rejections.append(f"{title} — unsupported mime ({ii.get('mime')})")
            return None
        meta = ii.get("extmetadata", {}) or {}
        lic = _clean(meta.get("LicenseShortName", {}).get("value"))
        if not lic or re.search(r"fair use|non-?commercial|\bNC\b|\bND\b", lic, re.I):
            if rejections is not None: rejections.append(f"{title} — non-free/missing licence ({lic or 'none'})")
            return None
        desc = _clean(meta.get("ImageDescription", {}).get("value"))
        if _BAN.search(f"{p.get('title', title)} {desc}"):
            if rejections is not None: rejections.append(f"{title} — safety blocklist")
            return None
        return dict(
            url=ii.get("thumburl") or ii.get("url"),
            title=p.get("title", title),
            license=lic,
            author=_clean(meta.get("Artist", {}).get("value"))[:90],
            page=ii.get("descriptionurl", ""),
            width=int(ii.get("width", 0) or 0),
            height=int(ii.get("height", 0) or 0),
        )
    if rejections is not None:
        rejections.append(f"{title} — file not found on Wikimedia Commons")
    return None


def wiki_search(query, used, want_landscape=True, sentence="", rejections=None):
    """Find one free picture through the pictures used on matching English Wikipedia articles (works where Commons is blocked)."""
    from urllib.parse import quote
    base = "https://en.wikipedia.org/w/api.php?format=json&action=query&"
    try:
        j = json.loads(_http_get(base + f"generator=search&gsrnamespace=0&gsrlimit=4&gsrsearch={quote(query)}&prop=images&imlimit=40").decode("utf-8", "ignore"))
    except Exception as e:
        print(f"      (Wikipedia search failed: {e})"); return None
    arts = [a for a in sorted((j.get("query", {}).get("pages", {})).values(), key=lambda p: p.get("index", 99)) if not _BAN.search(a.get("title", ""))]
    _stop = {"the", "and", "of", "in", "for", "from", "with", "old", "map"}
    qtok = {w for w in re.findall(r"[a-z]{3,}", query.lower()) if w not in _stop}
    cand = []
    for ai, a in enumerate(arts):
        atok = set(re.findall(r"[a-z]{3,}", a.get("title", "").lower()))
        for oi, im in enumerate(a.get("images", [])):
            t = im.get("title", "")
            if not re.search(r"\.(jpe?g|png)$", t, re.I) or t in used or any(t == c[3] for c in cand):
                continue
            if _BAN.search(t):
                if rejections is not None: rejections.append(f"{t} — safety blocklist")
                continue
            if _JUNK.search(t):
                if rejections is not None: rejections.append(f"{t} — blocklist filename")
                continue
            ft = set(re.findall(r"[a-z]{3,}", t.lower()))
            score = 2 * len(qtok & ft) + len(qtok & atok) * 0.5          # picture name that matches the search words wins
            cand.append((-score, ai, oi, t))
    cand.sort()
    titles = [c[3] for c in cand]
    for i in range(0, min(len(titles), 40), 20):
        chunk = titles[i:i + 20]
        try:
            ij = json.loads(_http_get(base + "prop=imageinfo&iiprop=url|size|mime|extmetadata&iiurlwidth=3840&titles=" + quote("|".join(chunk))).decode("utf-8", "ignore"))
        except Exception: continue
        pages = sorted((ij.get("query", {}).get("pages", {})).values(), key=lambda p: chunk.index(p["title"]) if p.get("title") in chunk else 99)
        for p in pages:
            ii = (p.get("imageinfo") or [{}])[0]
            ok, res = _check_search_candidate(p.get("title", ""), ii, query=query, sentence=sentence, rejections=rejections)
            if ok:
                return res
    return None


def wiki_lead(query, used, sentence="", rejections=None):
    """The search words are the exact name of an English Wikipedia article: take its first clean, landscape,
    high-res picture (skipping portrait, small, or blocklisted images and trying the next image of the article)."""
    from urllib.parse import quote
    base = "https://en.wikipedia.org/w/api.php?format=json&action=query&"
    try:
        j = json.loads(_http_get(base + "redirects=1&prop=pageimages|images&piprop=name&pilicense=free&imlimit=80&titles=" + quote(query)).decode("utf-8", "ignore"))
    except Exception: return None
    pages = [p for p in (j.get("query", {}).get("pages", {})).values() if "missing" not in p and not _BAN.search(p.get("title", ""))]
    if not pages: return None
    pg = pages[0]
    qtok = {w for w in re.findall(r"[a-z]{4,}", (query + " " + pg.get("title", "")).lower())}
    titles = []
    if pg.get("pageimage"): titles.append("File:" + pg["pageimage"].replace("_", " "))
    rest = [im.get("title", "") for im in pg.get("images", [])]
    rest = [t for t in rest if re.search(r"\.(jpe?g|png)$", t, re.I)]
    rest.sort(key=lambda t: -len(qtok & set(re.findall(r"[a-z]{4,}", t.lower()))))      # file names that contain the subject's name first
    titles += [t for t in rest if t not in titles]
    kept = []
    for t in titles:
        if t in used: continue
        if _BAN.search(t):
            if rejections is not None: rejections.append(f"{t} — safety blocklist")
            continue
        if _JUNK.search(t):
            if rejections is not None: rejections.append(f"{t} — blocklist filename")
            continue
        kept.append(t)
        if len(kept) >= 24: break
    if not kept: return None
    try:
        ij = json.loads(_http_get(base + "prop=imageinfo&iiprop=url|size|mime|extmetadata&iiurlwidth=3840&titles=" + quote("|".join(kept))).decode("utf-8", "ignore"))
    except Exception: return None
    norm = {n.get("to"): n.get("from") for n in ij.get("query", {}).get("normalized", [])}
    def pos(p):
        t = p.get("title", ""); t = t if t in kept else norm.get(t, t)
        return kept.index(t) if t in kept else 99
    for p in sorted((ij.get("query", {}).get("pages", {})).values(), key=pos):
        ii = (p.get("imageinfo") or [{}])[0]
        ok, res = _check_search_candidate(p.get("title", ""), ii, query=query, sentence=sentence, rejections=rejections)
        if ok:
            return res
    return None


def commons_search(query, used, want_landscape=True, limit=12, sentence="", rejections=None):
    """Find one free picture on Wikimedia Commons (filtered for size, landscape shape, licence, and blocklist)."""
    from urllib.parse import quote
    hit = wiki_search(query, used, want_landscape, sentence=sentence, rejections=rejections)
    if hit or _COMMONS_DEAD[0]: return hit
    api = ("https://commons.wikimedia.org/w/api.php?action=query&format=json&generator=search&gsrnamespace=6"
           f"&gsrlimit={limit}&gsrsearch={quote(query + ' filetype:bitmap')}"
           "&prop=imageinfo&iiprop=url|size|mime|extmetadata&iiurlwidth=3840")
    data = None
    for attempt in range(3):
        try: data = json.loads(_http_get(api).decode("utf-8", "ignore")); break
        except Exception as e:
            err = e; import time; time.sleep(1.5 * (attempt + 1))
    if data is None:
        _COMMONS_DEAD[0] = True
        print("      (Commons is blocked here - using Wikipedia pictures only)"); return None
    pages = sorted((data.get("query", {}).get("pages", {})).values(), key=lambda p: p.get("index", 99))
    for p in pages:
        if p.get("title") in used: continue
        ii = (p.get("imageinfo") or [{}])[0]
        ok, res = _check_search_candidate(p.get("title", ""), ii, query=query, sentence=sentence, rejections=rejections)
        if ok:
            return res
    return None


def net_check(log=print):
    """Is the internet (and Wikimedia) reachable from this computer? Returns True/False and says why."""
    import socket
    bad = []
    for host in ("commons.wikimedia.org", "upload.wikimedia.org"):
        try: socket.getaddrinfo(host, 443)
        except OSError as e: bad.append((host, e))
    if not bad: return True
    if all(_doh(h) for h, _ in bad):
        log("  (This computer's DNS cannot find Wikimedia - using backup DNS 8.8.8.8 instead. Pictures will still download.)")
        return True
    try: socket.getaddrinfo("www.google.com", 443); web = True
    except OSError: web = False
    log("")
    log("  !! PICTURES: this computer cannot reach " + ", ".join(h for h, _ in bad) + " (" + str(bad[0][1]) + ")")
    log("  !! " + ("Other websites work, so Wikimedia is being blocked by your DNS/ISP." if web else "No internet connection right now."))
    log("  !! Fix: connect to the internet (or turn the VPN on), or change Windows DNS to 8.8.8.8 and 1.1.1.1,")
    log("  !!      then double-click RENDER.bat again. Nothing is lost - voices and music are kept.")
    return False


def _shot_sentence_en(sc, at):
    if not isinstance(at, int) or at < 1: return ""
    for key in ("spoken_en", "subtitle_en"):
        arr = sc.get(key)
        if isinstance(arr, list) and at <= len(arr) and str(arr[at - 1] or "").strip():
            return str(arr[at - 1]).strip()
    return ""


def fetch_pictures(ep, scenes, data=None):
    """Download every missing shot picture (commons / url / search -> Wikimedia). Writes credits.txt, _pic_meta.json and SHOTLIST."""
    folder = IMGS / ep; folder.mkdir(parents=True, exist_ok=True)
    used_file = folder / "commons_used.json"
    used = set(json.loads(used_file.read_text(encoding="utf-8"))) if used_file.exists() else set()
    credits_file = folder / "credits.txt"
    credits = credits_file.read_text(encoding="utf-8").splitlines() if credits_file.exists() else []
    meta_file = folder / "_pic_meta.json"
    pic_meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    shotlist, got, miss = [], 0, 0
    flow_missing = []
    co = (data or {}).get("cold_open")
    if isinstance(co, dict) and co.get("flow") is not None:
        if not take_flow(ep, "00_cold", co["flow"]):
            flow_missing.append(f"{int(co['flow']):02d}")
    for si, sc in enumerate(scenes, 1):                                 # Google Flow outputs (Flow/epNNN/NN.jpg or .mp4) come first
        for sh in norm_shots(si, sc):
            if sh.get("flow") is not None and not take_flow(ep, sh["stem"], sh["flow"]):
                flow_missing.append(f"{int(sh['flow']):02d}")
    if flow_missing and os.environ.get("TK_ALLOW_MISSING_FLOW") != "1":
        miss_list = ", ".join(sorted(set(flow_missing)))
        raise RuntimeError(f"Google Flow files missing in the folder Flow/{ep}: {miss_list}. Save them with exactly these numbers "
                           f"(e.g. 07.jpg or 07.mp4) and run RENDER again. Nothing was rendered.")
    need = any(not (find_pic(ep, sh["stem"]) or find_vid(ep, sh["stem"])) and (sh.get("commons") or sh.get("search")) and not sh.get("card")
               for si, sc in enumerate(scenes, 1) for sh in norm_shots(si, sc))
    if need and not net_check():
        if os.environ.get("TK_NO_PICS") != "1":
            raise RuntimeError("No access to Wikimedia pictures. Fix the internet/DNS (see above) and run RENDER.bat again. "
                               "(To render with title cards only, set TK_NO_PICS=1.)")
    for si, sc in enumerate(scenes, 1):
        for sh in norm_shots(si, sc):
            stem = sh["stem"]; have = find_pic(ep, stem) or find_vid(ep, stem)
            note = "picture/video in folder" if have else ""
            rejections = []
            if have and sh.get("flow") is not None and flow_file(ep, sh["flow"]):
                note = f"Google Flow {int(sh['flow']):02d}"
            # 1a. Exact Wikimedia Commons file: {"commons": "File:Edwin Smith Papyrus v2.jpg", "at": 3}
            if not have and sh.get("commons") and not sh.get("card"):
                print(f"  picture {stem}: fetching exact Commons '{sh['commons']}' ...", end=" ", flush=True)
                hit = commons_file(sh["commons"], rejections=rejections)
                if hit:
                    try:
                        raw = _http_get(hit["url"], 120)
                        tmp = folder / f"{stem}.part"; tmp.write_bytes(raw)
                        Image.open(tmp).convert("RGB").save(folder / f"{stem}.jpg", quality=92); tmp.unlink()
                        used.add(hit["title"]); got += 1; have = True
                        note = f"Commons: {hit['title']} | {hit['author']} | {hit['license']} | {hit['page']}"
                        credits.append(f"{stem} | {note}")
                        pic_meta[stem] = {"status": "ok", "source": note, "rejections": rejections}
                        print("ok")
                    except Exception as e:
                        print(f"download failed ({e})"); note = f"Commons download failed ({e})"
                        rejections.append(f"{sh['commons']} — download failed ({e})")
                else:
                    print("failed/rejected"); note = "Commons file unavailable or licence rejected"
                    pic_meta[stem] = {"status": "rejected", "source": sh["commons"], "rejections": rejections}
                if not have and not sh.get("search") and not sh.get("url"):
                    miss += 1
            # Ready-made URL
            if not have and sh.get("url"):
                print(f"  picture {stem}: downloading illustration ...", end=" ", flush=True)
                try:
                    tmp = folder / f"{stem}.part"; tmp.write_bytes(_http_get(sh["url"], 120))
                    Image.open(tmp).convert("RGB").save(folder / f"{stem}.jpg", quality=92); tmp.unlink()
                    got += 1; have = True; note = f"URL: {sh['url'][:80]}"
                    pic_meta[stem] = {"status": "ok", "source": sh["url"], "rejections": rejections}
                    print("ok")
                except Exception as e:
                    print(f"failed ({e}) - trying search fallback" if sh.get("search") else f"failed ({e})")
                    rejections.append(f"URL — download failed ({e})")
            # 1b. Filtered Wikipedia / Commons search (legacy / fallback)
            if not have and sh.get("search") and not sh.get("card"):
                print(f"  picture {stem}: searching Commons for '{sh['search']}' ...", end=" ", flush=True)
                if _OTHER_USED.get(ep) is None:
                    o = set()
                    for uf in IMGS.glob("*/commons_used.json"):
                        if uf.parent.name != ep:
                            try: o |= set(json.loads(uf.read_text(encoding="utf-8")))
                            except Exception: pass
                    _OTHER_USED[ep] = o
                sent_en = _shot_sentence_en(sc, sh.get("at"))
                hit = (wiki_lead(sh["search"], used, sentence=sent_en, rejections=rejections)
                       or commons_search(sh["search"], used | _OTHER_USED[ep], sentence=sent_en, rejections=rejections)
                       or commons_search(sh["search"], used, sentence=sent_en, rejections=rejections))
                if hit:
                    try:
                        raw = _http_get(hit["url"], 120)
                        tmp = folder / f"{stem}.part"; tmp.write_bytes(raw)
                        Image.open(tmp).convert("RGB").save(folder / f"{stem}.jpg", quality=92); tmp.unlink()
                        used.add(hit["title"]); got += 1; have = True
                        note = f"Commons: {hit['title']} | {hit['author']} | {hit['license']} | {hit['page']}"
                        credits.append(f"{stem} | {note}")
                        pic_meta[stem] = {"status": "ok", "source": note, "rejections": rejections}
                        print("ok")
                    except Exception as e:
                        print(f"download failed ({e})"); note = "download failed"
                        rejections.append(f"{hit['title']} — download failed ({e})")
                else:
                    print("nothing passed filter"); note = "no suitable picture (all candidates rejected/missing - shot skipped)"
                    pic_meta[stem] = {"status": "rejected", "source": sh["search"], "rejections": rejections}
                if not have: miss += 1
            elif not have:
                note = "title card" if sh.get("card") else ("animated map" if sh.get("map") else "no search words - shot skipped")
            elif stem not in pic_meta and sh.get("flow") is None and not sh.get("card") and not sh.get("map"):
                pic_meta[stem] = {"status": "ok", "source": sh.get("commons") or sh.get("url") or sh.get("search") or "local file", "rejections": []}

            label = sh.get("commons") or sh.get("search") or (f"Flow {int(sh['flow']):02d}" if sh.get("flow") is not None else "") or sh.get("card") or ("map" if sh.get("map") else "")
            shotlist.append(f"{stem:6s} | {label} | {note}")
            for rj in rejections[:12]:
                shotlist.append(f"         REJECTED: {rj}")
    used_file.write_text(json.dumps(sorted(used)), encoding="utf-8")
    # Deduplicate credit lines preserving order
    credits_dedup = list(dict.fromkeys(credits))
    credits_file.write_text("\n".join(credits_dedup), encoding="utf-8")
    meta_file.write_text(json.dumps(pic_meta, ensure_ascii=False, indent=1), encoding="utf-8")
    (folder / f"SHOTLIST_{ep}.txt").write_text(
        "Every shot of the video (including rejected search candidates and reasons). "
        "To use your own picture, save it here as <name>.jpg (the first column) and render again.\n\n" + "\n".join(shotlist) + "\n",
        encoding="utf-8")
    return got, miss


# ----------------------------------------------------------------------------- voice
VOICE_CHAIN = ("adeclip,highpass=f=80,"
               "silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.12:detection=peak,"
               "areverse,silenceremove=start_periods=1:start_threshold=-50dB:start_silence=0.18:detection=peak,areverse,"
               "afftdn=nr=14:nf=-48,"
               "equalizer=f=110:t=q:w=1.0:g=3,equalizer=f=330:t=q:w=1.2:g=-2.5,"
               "equalizer=f=3200:t=q:w=1.0:g=3.5,equalizer=f=8000:t=q:w=0.9:g=1.5,"
               "acompressor=threshold=0.09:ratio=3.2:attack=6:release=110:makeup=3,"
               "alimiter=limit=0.9")


def read_audio(path, filters=None, channels=1):
    args = ["-i", path]
    if filters: args += ["-af", filters]
    args += ["-ac", channels, "-ar", SR, "-f", "f32le", "pipe:1"]
    r = run(args, capture=True)
    a = np.frombuffer(r.stdout, dtype="<f4").astype(np.float32)
    return a.reshape(-1, channels) if channels > 1 else a


async def _tts(text, voice, out):
    import edge_tts
    await edge_tts.Communicate(text, voice, rate="-4%").save(str(out))


PRE_CHAIN = "adeclip,highpass=f=80,lowpass=f=15000"
POST_CHAIN = VOICE_CHAIN.split("afftdn=nr=14:nf=-48,", 1)[1]            # EQ, compressor, limiter (no old denoiser)
NOISE_CUT = float(os.environ.get("TK_DENOISE", "1.0"))                  # 0 = off, 1 = normal, 1.5 = stronger


def denoise(a, strength=None):
    """Spectral noise removal: learns the room noise from the quietest parts of the take, then removes it
    from the whole take; the pauses between words are pushed down much further than the speech."""
    strength = NOISE_CUT if strength is None else strength
    if strength <= 0 or len(a) < SR or not _SCIPY_OK: return a
    from scipy.signal import istft, stft
    nper, hop = 2048, 512
    f, t, Z = stft(a, SR, nperseg=nper, noverlap=nper - hop, boundary="zeros")
    mag = np.abs(Z)
    en = mag.sum(axis=0)
    quiet = en <= np.percentile(en, 15)
    noise = np.median(mag[:, quiet], axis=1, keepdims=True) * 1.25 + 1e-9
    snr = mag / noise
    gain = np.clip(1 - (1.6 * strength) / np.maximum(snr, 1e-3), 10 ** (-24 / 20), 1.0)
    gain = np.apply_along_axis(lambda x: np.convolve(x, np.ones(3) / 3, "same"), 0, gain)     # smooth over frequency
    sm = gain.copy()
    for k in range(1, sm.shape[1]):                                                           # fast attack, slower release
        sm[:, k] = np.maximum(gain[:, k], sm[:, k - 1] * 0.82)
    for k in range(sm.shape[1] - 2, -1, -1):
        sm[:, k] = np.maximum(sm[:, k], sm[:, k + 1] * 0.6)
    # extra expander in the gaps: frames whose total energy is near the noise floor are lowered further
    gate = np.clip((en / (np.median(en[quiet]) + 1e-9) - 1.5) / 4.0, 0.12, 1.0)
    gate = np.convolve(gate, np.ones(5) / 5, "same")
    out = istft(Z * sm * gate[None, :] ** strength, SR, nperseg=nper, noverlap=nper - hop)[1][: len(a)]
    return out.astype(np.float32)


PAUSE_MAX = float(os.environ.get("TK_PAUSE_MAX", "0.5"))              # seconds; longer pauses inside a take are shortened to about 0.4 s
PAUSE_KEEP = float(os.environ.get("TK_PAUSE_KEEP", "0.2"))            # seconds of silence kept on each side of a shortened pause


def trim_pauses(a, maxp=None):
    maxp = PAUSE_MAX if maxp is None else maxp
    hop = 480; v = voiced_mask(a, hop); n = len(v)
    idx = np.flatnonzero(v)
    if idx.size == 0: return a
    keep = np.ones(len(a), bool); j = idx[0]; end = idx[-1]
    while j < end:
        if not v[j]:
            k = j
            while k < end and not v[k]: k += 1
            if (k - j) * hop / SR > maxp:
                cut0 = j * hop + int(PAUSE_KEEP * SR); cut1 = k * hop - int(PAUSE_KEEP * SR)
                if cut1 > cut0: keep[cut0:cut1] = False
            j = k
        else: j += 1
    if keep.all(): return a
    return a[keep]


def clean_voice(src, work):
    a = read_audio(src, PRE_CHAIN)
    a = denoise(a)
    tmp = Path(work) / "_dn.wav"; write_wav(tmp, a)
    b = read_audio(tmp, "silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.12:detection=peak,"
                        "areverse,silenceremove=start_periods=1:start_threshold=-55dB:start_silence=0.18:detection=peak,areverse," + POST_CHAIN)
    return trim_pauses(b)


def scene_voice(ep, i, sc, work, rec_dir):
    """Cleaned, levelled voice of one scene as float32 mono at 48 kHz."""
    mine = rec_dir / f"{i:02d}.wav"
    if mine.exists(): src, who = mine, "your voice"
    elif TEST:
        n = int(max(3, len((sc.get("narration_roman") or "x").split()) / 2.4) * SR)
        return np.zeros(n, np.float32), "test-silence"
    else:
        src = work / f"{i:02d}_ai.mp3"; who = "AI voice"
        if not src.exists():
            text = sc.get("narration_ur") or sc.get("narration_hi") or ""
            for attempt in range(3):
                try: asyncio.run(_tts(text, AI_VOICE, src)); break
                except Exception as e:
                    if attempt == 2: raise RuntimeError(f"AI voice failed (internet?): {e}")
    a = clean_voice(src, work)
    if a.size < SR // 2: raise RuntimeError(f"scene {i}: recording is empty or too quiet ({src})")
    voiced = a[np.abs(a) > 0.01]
    rms = np.sqrt(np.mean(voiced ** 2)) + 1e-9 if voiced.size else 0.05
    a = a * (10 ** (-19 / 20) / rms)                                   # same loudness in every scene
    a = np.tanh(a * 0.85) / 0.85 if np.max(np.abs(a)) > 0.95 else a   # soft limit
    return a.astype(np.float32), who


def voiced_mask(a, hop=480):
    """10 ms frames that contain speech (short gaps inside words are bridged)."""
    n = len(a) // hop
    env = np.sqrt(np.mean(a[:n * hop].reshape(n, hop) ** 2, axis=1))
    v = env > 10 ** (-46 / 20)
    k = 18                                                              # bridge gaps up to 180 ms
    out = v.copy(); gap = 0
    for j in range(n):
        if v[j]:
            if 0 < gap <= k: out[j - gap:j] = True
            gap = 0
        else: gap += 1
    return out


# ----------------------------------------------------------------------------- subtitles
def split_sentences(text):
    return [s.strip() for s in re.findall(r"[^\u06d4\u061f!?]+[\u06d4\u061f!?]?", text or "") if s.strip(" \u06d4")]


def chunk_words(sent, maxw=9):
    """Cut a long sentence into subtitle pieces at commas first, then into equal word groups."""
    parts = [x.strip() for x in re.split(r"(?<=[\u060c:\u061b,])\s+", sent) if x.strip()]
    merged = []
    for x in parts:
        if merged and (len(x.split()) < 3 or len(merged[-1].split()) < 3) and len(merged[-1].split()) + len(x.split()) <= maxw:
            merged[-1] += " " + x
        else: merged.append(x)
    out = []
    for x in merged:
        ws = x.split()
        if len(ws) <= maxw: out.append(x); continue
        n = math.ceil(len(ws) / maxw); size = math.ceil(len(ws) / n)
        out += [" ".join(ws[k:k + size]) for k in range(0, len(ws), size)]
    return out or [sent]


def chunk_chars(sent, limit=84):
    out, cur = [], ""
    for w in sent.split():
        if cur and len(cur) + 1 + len(w) > limit: out.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
    if cur: out.append(cur)
    return out


def sentence_starts(sc, mask, hop=0.01):
    """Start time (seconds) of every Urdu sentence, timed on the real speech like the subtitles."""
    ur_s = split_sentences(sc.get("narration_ur", ""))
    if not ur_s: return []
    cum = np.concatenate([[0], np.cumsum(mask) * hop]); total = cum[-1]
    if total <= 0: return [0.0] * len(ur_s)
    times = np.arange(len(mask) + 1) * hop
    w = np.array([max(len(x.replace(" ", "")), 1) for x in ur_s], float); w = np.concatenate([[0], np.cumsum(w)[:-1]]) / w.sum() * total
    return [float(times[min(np.searchsorted(cum, v, "right"), len(times) - 1)]) for v in w]


def make_cues(sc, mask, hop=0.01):
    """Returns [(start, end, ur, en)] timed on the real speech (pauses are skipped)."""
    ur_s = split_sentences(sc.get("narration_ur", ""))
    en_s = sc.get("subtitle_en") or []
    if isinstance(en_s, str): en_s = [en_s]
    times = np.arange(len(mask) + 1) * hop
    cum = np.concatenate([[0], np.cumsum(mask) * hop]); total = cum[-1]
    if total <= 0 or not ur_s: return [], []
    chunks = []                                                         # (sentence index, text)
    for j, s in enumerate(ur_s):
        for c in chunk_words(s): chunks.append((j, c))
    w = np.array([max(len(c.replace(" ", "")), 1) for _, c in chunks], float); w = np.cumsum(w) / w.sum() * total
    starts = np.concatenate([[0], w[:-1]])
    def t_start(v): return times[min(np.searchsorted(cum, v, "right"), len(times) - 1)]
    def t_end(v): return times[min(np.searchsorted(cum, v, "left"), len(times) - 1)]
    cues = [[t_start(s), t_end(e), c, j] for s, e, (j, c) in zip(starts, w, chunks)]
    out = []
    if en_s and len(en_s) == len(ur_s):                                  # English follows the Urdu sentence it translates
        for j, e in enumerate(en_s):
            mine = [c for c in cues if c[3] == j]
            if not mine: continue
            a, b = mine[0][0], mine[-1][1]; parts = chunk_chars(e); tot = sum(len(p) for p in parts); t = a
            for p in parts:
                d = (b - a) * len(p) / tot; out.append((t, t + d, "", p)); t += d
    elif en_s:
        a0, b0 = cues[0][0], cues[-1][1]; tot = sum(len(s) for s in en_s); t = a0
        for e in en_s:
            for p in chunk_chars(e):
                d = (b0 - a0) * len(p) / tot; out.append((t, t + d, "", p)); t += d
    return [(c[0], c[1], c[2], "") for c in cues], out


def srt_time(t):
    ms = int(round(max(t, 0) * 1000)); return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def write_srt(path, cues):
    path.write_text("".join(f"{k}\n{srt_time(a)} --> {srt_time(b)}\n{t}\n\n" for k, (a, b, t) in enumerate(cues, 1)), encoding="utf-8")


# ----------------------------------------------------------------------------- music
MUSIC_PRE = [""]                                      # e.g. "pro2_" = the fuller guitar/drum music set, variant 2 (music_pro.py)


def load_music(name, channels=2):
    for pre in (MUSIC_PRE[0], ""):                    # the new set first, then the old file names / your own files
        for ext in (".wav", ".mp3", ".m4a"):
            p = MUSIC / f"{pre}{name}{ext}"
            if p.exists(): return read_audio(p, None, channels)
    return None


MUSIC_SHIFT = [0]                                      # semitones the new set is moved from D (so the old music matches its key)
OLD_LAYER = {"calm": 0.55, "tense": 0.75, "epic": 0.75}   # how much of the first music (deep drone, rubab, big drums) is mixed in


def load_old_layer(name):
    """The FIRST music (music\\bed_*.wav, hit, riser) moved to the key of the new set, to be layered under it. None if missing."""
    if os.environ.get("TK_MUSIC_SET", "mix") in ("pro", "old"): return None
    for ext in (".wav", ".mp3", ".m4a"):
        p = MUSIC / f"{name}{ext}"
        if p.exists():
            a = read_audio(p, None, 2)
            sh = MUSIC_SHIFT[0]
            if sh and name.startswith("bed_"):                 # loop is seamless, so resample around the circle
                r = 2 ** (sh / 12.0); n = len(a); m = int(n / r)
                pos = (np.arange(m) * r) % n; i0 = pos.astype(int); fr = (pos - i0)[:, None]; i1 = (i0 + 1) % n
                a = (a[i0] * (1 - fr) + a[i1] * fr).astype(np.float32)
            return a
    return None


def smooth(x, n):
    if n <= 1: return x
    k = np.ones(n) / n; pad = np.pad(x, (n // 2, n - n // 2 - 1), mode="edge")
    return np.convolve(pad, k, mode="valid")


# ---------- emotional voice colour (warmth + saturation + mood room) ----------
VOICE_FX = float(os.environ.get("TK_VOICEFX", "1.0"))
REVERB = float(os.environ.get("TK_REVERB", "0.0"))             # echo / room: 0 = none (default), 0.3 = a little, 1 = strong          # 0 = off, 1 = normal, 1.5 = stronger
_FXP = {  # low-boost, presence dB, parallel-compression mix, reverb length(s), decay(s), wet
    "calm":  (0.10, 2.0, 0.10, 0.6, 0.25, 0.20),
    "tense": (0.18, 2.5, 0.15, 0.9, 0.40, 0.30),
    "epic":  (0.20, 2.5, 0.15, 1.2, 0.55, 0.40),
}


def _ir(n, tau, seed):
    from scipy.signal import butter, sosfilt
    rng = np.random.default_rng(seed)
    t = np.arange(n) / SR
    x = rng.standard_normal(n) * np.exp(-t / tau)
    x = sosfilt(butter(2, 3500 / (SR / 2), output="sos"), x)        # soft, dark tail (no sizzle over consonants)
    x[: int(0.04 * SR)] = 0                                         # 40 ms pre-delay keeps words clean
    return (x / (np.sqrt(np.sum(x ** 2)) + 1e-9)).astype(np.float32)


def _env(x, ms):
    from scipy.signal import butter, sosfilt
    return sosfilt(butter(1, (1000 / ms) / (SR / 2), output="sos"), np.abs(x))


def emotive(a, mood="calm", amount=None):
    """mono voice -> stereo voice: clearer, warmer, more intense; the room only blooms in the pauses."""
    amount = VOICE_FX if amount is None else amount
    if amount <= 0 or not _SCIPY_OK: return np.stack([a, a], 1)
    from scipy.signal import butter, fftconvolve, sosfilt
    low, pres, pc, rlen, tau, wet = _FXP.get(mood, _FXP["calm"])
    x = a.astype(np.float64)
    x = x + low * amount * sosfilt(butter(2, 200 / (SR / 2), output="sos"), x)          # chest / warmth
    mud = sosfilt(butter(2, [250 / (SR / 2), 450 / (SR / 2)], btype="band", output="sos"), x)
    x = x - 0.35 * mud                                                                  # remove boxiness
    air = sosfilt(butter(2, 6500 / (SR / 2), btype="high", output="sos"), x)
    x = x + 0.08 * amount * air                                                         # air / crispness
    pk = sosfilt(butter(2, [2200 / (SR / 2), 4200 / (SR / 2)], btype="band", output="sos"), x)
    x = x + (10 ** (pres * amount / 20) - 1) * pk                                       # consonant clarity
    e = _env(x, 60) + 0.01                                                              # parallel compression = intensity
    loud = x * np.clip((0.12 / e) ** 0.7, 0.4, 2.5)
    x = x * (1 - pc * amount) + loud * pc * amount * 0.6
    x = x / max(1.0, np.max(np.abs(x)) / 0.95)
    n = int(rlen * SR)
    out = np.zeros((len(x) + n, 2))
    send = sosfilt(butter(2, 350 / (SR / 2), btype="high", output="sos"), x)
    gate = 1 - 0.92 * np.clip(_env(x, 140) / 0.05, 0, 1)                                # reverb ducked while speaking
    gate = np.concatenate([gate, np.full(n, gate[-1] if len(gate) else 1)])
    for ch in (0, 1):
        out[: len(x), ch] += x
        if REVERB <= 0: continue
        r = fftconvolve(send, _ir(n, tau, 11 + ch))[: len(out)]
        r = r * np.interp(np.arange(len(r)), np.arange(len(gate)), gate) * wet * amount * 4.0 * REVERB
        out[: len(r), ch] += r
    return out.astype(np.float32)


def build_master(timeline, total_samples, voices, hits, risers):
    """timeline: list of (start_sample, end_sample, mood). Returns stereo float32 (n, 2)."""
    voice = np.zeros(total_samples, np.float32)
    voice2 = np.zeros((total_samples, 2), np.float32)
    for off, a in voices:
        m = next((mm for s_, e_, mm in timeline if s_ <= off + 1 < e_ + 1), "calm")
        st = emotive(a, m)[: max(0, total_samples - off)]
        voice2[off:off + len(st)] += st
        voice[off:off + len(a)] += a[:max(0, total_samples - off)]
    # music beds, one tiled track per mood, faded in/out with 1.5 s smoothing
    music = np.zeros((total_samples, 2), np.float32)
    grid = 100                                                          # envelope resolution (Hz)
    moods = sorted({m for _, _, m in timeline})
    for m in moods:
        bed = load_music("bed_" + m)
        if bed is None: bed = load_music("bed_calm")
        if bed is None: continue
        reps = int(math.ceil(total_samples / len(bed))) + 1
        tile = np.tile(bed, (reps, 1))[:total_samples]
        if MUSIC_PRE[0]:                                              # combination: new guitar/drums + the first music underneath
            ob = load_old_layer("bed_" + m)
            if ob is not None:
                tile = tile + np.tile(ob, (int(math.ceil(total_samples / len(ob))) + 1, 1))[:total_samples] * OLD_LAYER.get(m, 0.6)
        env = np.zeros(total_samples // (SR // grid) + 2)
        for s, e, mm in timeline:
            if mm == m: env[s // (SR // grid):e // (SR // grid)] = 1
        env = smooth(env, int(1.6 * grid))
        music += tile * np.interp(np.arange(total_samples), np.arange(len(env)) * (SR // grid), env)[:, None].astype(np.float32)
    # duck the music while the voice speaks
    hop = SR // 50
    n = total_samples // hop + 1
    vp = np.pad(np.abs(voice), (0, n * hop - total_samples)).reshape(n, hop).max(axis=1)
    speaking = (vp > 10 ** (-42 / 20)).astype(float)
    # bridge the tiny gaps between words (closing, 0.3 s) so the music only comes up in REAL pauses and topic changes
    w = 15
    dil = np.convolve(speaking, np.ones(w), mode="same") > 0
    speaking = (np.convolve(dil.astype(float), np.ones(w), mode="same") >= w - 0.5).astype(float) if n > w else speaking
    speaking = np.maximum(speaking, (vp > 10 ** (-42 / 20)).astype(float))
    env_d = np.ones(n); g = 1.0
    for k in range(n):                                                  # under the voice: low (0.30); in pauses: full; attack 80 ms, release 0.7 s
        target = 0.30 if speaking[k] else 1.0
        coef = 1 - math.exp(-0.02 / (0.08 if target < g else 0.7)); g += (target - g) * coef; env_d[k] = g
    duck = np.interp(np.arange(total_samples), np.arange(n) * hop, env_d).astype(np.float32)
    music *= duck[:, None]
    mix = music * 0.8 * MUSIC_GAIN
    mix += voice2
    for off, a in hits + risers:
        end = min(off + len(a), total_samples)
        if off < total_samples: mix[off:end] += a[:end - off] * 0.9
    peak = np.max(np.abs(mix)) + 1e-9
    return (mix / peak * 0.95).astype(np.float32) if peak > 0.95 else mix


def write_wav(path, a):
    pcm = (np.clip(a, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1 if a.ndim == 1 else a.shape[1]); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())


# ----------------------------------------------------------------------------- thumbnail
def thumb_card(data, ep, out):
    """1280x720 thumbnail (the design lives in covers.py)."""
    import covers; covers.thumbnail(data, ep, out)


# ----------------------------------------------------------------------------- the episode
def chapter_of(sc):
    c = sc.get("chapter")
    if not c: return None
    if isinstance(c, str): c = {"en": c}
    return c


def _pick_card_media(ep, scenes, si, shots, k=None):
    """Pick the best existing scene/neighbor image or video frame for a blurred title/chapter card background (Fix 2c)."""
    def _media_of(sh):
        return find_pic(ep, sh["stem"]) or find_vid(ep, sh["stem"])

    if k is not None:
        # 1. Prefer previous/next shot in this scene (nearest first), or this scene's Flow shot
        flow_cands = [(_media_of(s), abs(j - k)) for j, s in enumerate(shots) if s.get("flow") is not None and _media_of(s)]
        if flow_cands:
            flow_cands.sort(key=lambda x: x[1])
            return flow_cands[0][0]
        for dist in range(1, len(shots)):
            for j in (k - dist, k + dist):
                if 0 <= j < len(shots):
                    m = _media_of(shots[j])
                    if m: return m
    else:
        # Chapter card: prefer this scene's first Flow media, then first real picture
        for s in shots:
            if s.get("flow") is not None:
                m = _media_of(s)
                if m: return m
        for s in shots:
            m = _media_of(s)
            if m: return m
    # Fallback: adjacent scene's media
    for adj in (si - 1, si + 1):
        if 1 <= adj <= len(scenes):
            adj_shots = norm_shots(adj, scenes[adj - 1])
            seq = reversed(adj_shots) if adj < si else adj_shots
            for s in seq:
                m = _media_of(s)
                if m: return m
    return None


def _spare_pictures(ep, scenes, si):
    """Pictures of the scenes around scene si (earlier ones first), for a shot that would stay longer than 8 s (pacing.py).
    Flow shots first. A real photo proves something in ITS scene, so it is only a last choice ("_proof") and never a portrait:
    the face of one person must not stand there while another one is named."""
    import overlays
    flow, real = [], []
    for adj in (si - 1, si - 2, si + 1, si + 2, si - 3, si + 3):
        if not 1 <= adj <= len(scenes): continue
        seq = [s for s in norm_shots(adj, scenes[adj - 1]) if not s.get("map") and not s.get("card")]
        for s in (reversed(seq) if adj < si else seq):
            pic = find_pic(ep, s["stem"])
            if not pic and not find_vid(ep, s["stem"]): continue
            if s.get("flow") is not None: flow.append(s); continue
            if s.get("search") and overlays.person_for(s["search"]): continue
            if pic:
                try:
                    with Image.open(pic) as im: wide = im.width >= im.height * 1.2
                except Exception: continue
                if not wide: continue
            real.append(dict(s, _proof=True))
    return flow + real


def _protect_opening_shots(ep, shots, cold_open_flow=None, log=print):
    """Fix 3a: Protect the first 45 seconds (Scene 1).
    If Scene 1 has Flow shots, put a Flow shot FIRST (no real photo, map, or magazine cover before it).
    Returns (shots, warning_or_None)."""
    def _has_media(s):
        return bool(find_vid(ep, s["stem"]) or find_pic(ep, s["stem"]))

    def _is_vid(s):
        return bool(find_vid(ep, s["stem"]))

    flow_idxs = [j for j, s in enumerate(shots) if s.get("flow") is not None and _has_media(s)]
    has_flow_vid = any(_is_vid(shots[j]) for j in flow_idxs)
    if cold_open_flow is not None:
        co_vid = find_vid(ep, "00_cold")
        if co_vid: has_flow_vid = True

    warn = None
    if not has_flow_vid:
        warn = "Scene 1 has NO Google Flow video in the opening! Pair sentence 1 with your strongest Flow video."
        log("  WARNING: " + warn)

    if not flow_idxs:
        return shots, warn

    # If Scene 1 already starts with a Flow shot, keep order; otherwise promote best Flow shot to position 0
    if shots[0].get("flow") is None:
        # Prefer a Flow video (and if cold_open already used that exact flow number, prefer another Flow shot if available)
        def _rank(j):
            s = shots[j]
            same_as_co = (cold_open_flow is not None and s.get("flow") == cold_open_flow)
            return (1 if same_as_co else 0, 0 if _is_vid(s) else 1, j)
        best_j = min(flow_idxs, key=_rank)
        opener = dict(shots[best_j])
        opener["at"] = 1
        opener["_opening_protected"] = True
        rest = []
        for j, s in enumerate(shots):
            if j == best_j: continue
            # Drop plain opening card at sentence 1 (top-left key panel already shows the opening date/text)
            if j < best_j and s.get("card") and (s.get("at") or 1) == 1:
                continue
            s2 = dict(s)
            if isinstance(s2.get("at"), int) and s2["at"] < 2:
                s2["at"] = 2
            rest.append(s2)
        shots = [opener] + rest
        log(f"  Opening protected: Scene 1 starts with Google Flow {int(opener['flow']):02d} ({'VIDEO' if _is_vid(opener) else 'IMAGE'}).")
    else:
        shots[0] = dict(shots[0], _opening_protected=True)
    return shots, warn


def render_episode(ep, data, work, out_video, out_dir, rec_dir=None, only=None, log=print):
    """Builds the finished video. only=[scene numbers] makes a short sample. Returns a detailed report dict."""
    import mapanim
    import pacing
    import parallax
    import qa_report
    import retention
    from music_synth import ensure_music

    t_all = time.time()
    timings = {}
    rec_dir = rec_dir or (RECS / ep)
    work.mkdir(parents=True, exist_ok=True)
    scenes = data["scenes"]
    idx = list(range(1, len(scenes) + 1)) if not only else list(only)
    ensure_music(MUSIC)
    MUSIC_PRE[0] = ""
    if os.environ.get("TK_MUSIC_SET", "mix") != "old":      # set TK_MUSIC_SET=old to go back to the first music
        try:
            import music_pro
            vv = music_pro.variant_for(ep); music_pro.ensure_pro(MUSIC, vv); MUSIC_PRE[0] = f"pro{vv}_"; MUSIC_SHIFT[0] = music_pro.VARIANTS[vv]["shift"]
        except Exception as e: print(f"  (new music skipped, using the old one: {e})")
    if os.environ.get("TK_WATERMARK", "1") != "0":
        try: WM_PNG[0] = make_watermark(work / "watermark.png")
        except Exception as e: print(f"  (watermark skipped: {e})"); WM_PNG[0] = None

    enc = encoder_name()
    px_on = parallax.is_on()
    log(f"  Encoder: {enc}  |  2.5D Parallax: {'ON' if px_on else 'OFF (zoom)'}")

    # 1. pictures
    t0 = time.time()
    got, miss = fetch_pictures(ep, scenes, data=data)
    timings["Pictures"] = time.time() - t0

    # Collect expected Flow numbers for CHECK - report.txt
    flow_expected = []
    co_spec = data.get("cold_open") if isinstance(data.get("cold_open"), dict) else None
    if co_spec and co_spec.get("flow") is not None:
        flow_expected.append(f"{int(co_spec['flow']):02d}")
    for si in idx:
        for sh in norm_shots(si, scenes[si - 1]):
            if sh.get("flow") is not None:
                flow_expected.append(f"{int(sh['flow']):02d}")
    flow_expected = sorted(set(flow_expected))
    flow_missing_nums = [n for n in flow_expected if not flow_file(ep, int(n))]

    # 2. voices and durations
    t0 = time.time()
    log("  cleaning your voice ...")
    voices_raw = {}
    for i in idx:
        voices_raw[i] = scene_voice(ep, i, scenes[i - 1], work, rec_dir)
    timings["Voice cleanup"] = time.time() - t0

    # 2b. listen to your voice: subtitles of what you REALLY said, pictures timed on your real sentences
    t0 = time.time()
    texts = {}
    try:
        import transcribe
        if transcribe.ON and any(w == "your voice" for _, w in voices_raw.values()):
            log("  listening to your voice for the subtitles (first time takes a while) ...")
            for i in idx:
                a_, who_ = voices_raw[i]
                if who_ != "your voice": continue
                try: texts[i] = transcribe.scene_text(ep, i, scenes[i - 1], a_, rec_dir / f"{i:02d}.wav", rec_dir / "_text")
                except Exception as e:
                    log(f"    (listening failed - script subtitles used from here on: {e})"); break
            if texts:
                lines = []
                for i in sorted(texts):
                    if not texts[i]: continue
                    add = [t[0] for t in texts[i]["tokens"] if t[4]]
                    lines.append(f"Scene {i}\nHEARD: {texts[i].get('heard', '')}\nYOUR OWN ADDED WORDS: {' '.join(add) or '-'}\n")
                out_dir.mkdir(parents=True, exist_ok=True)
                (out_dir / f"{ep}_what_you_said.txt").write_text("\n".join(lines), encoding="utf-8")
    except Exception as e:
        log(f"  (speech recognition not available - script subtitles used: {e})")
    timings["Transcribe"] = time.time() - t0

    # 3. build cold-open (optional) + every scene
    t_scenes = time.time()
    segs, timeline, voice_items, hit_items, riser_items = [], [], [], [], []
    cues_ur_all, cues_en_all = [], []
    clip_secs = {}                                                    # stem -> length of its video (None = a picture)
    said_rows = []                                                    # every sentence with its time in the final video -> timeline.json
    marks = [(0.0, "Intro")]
    hit = load_music("hit"); riser = load_music("riser")
    if MUSIC_PRE[0]:                                                  # big hit / roll = new (mid-range) + first (deep boom)
        def _comb(x, name, g):
            o = load_old_layer(name)
            if x is None or o is None: return x
            n = max(len(x), len(o)); y = np.zeros((n, 2), np.float32); y[:len(x)] += x; y[:len(o)] += o * g
            return (y / max(1.0, float(np.max(np.abs(y))) / 0.95)).astype(np.float32)
        hit = _comb(hit, "hit", 0.6); riser = _comb(riser, "riser", 0.4)
    FILL_ON = os.environ.get("TK_FILLS", "1") != "0"
    fills = {k: load_music(k) for k in ("fill_a", "fill_b", "fill_c", "fill_tense", "fill_epic", "stinger")}
    fill_n = 0
    mood = scenes[idx[0] - 1].get("mood", "tense") if idx else "calm"
    shot_no = 0
    tot_frames = 0
    sketched, seen_people, seen_places = [False], set(), set()
    shot_log, flow_used_log, real_used_log, warnings_list = [], [], [], []
    cold_open_info = None
    first_shot_desc = ""
    depth_dir = IMGS / ep / "_depth"
    import overlays

    # Fix 3b: Optional Cold-Open ("cold_open": {"flow": N, "secs": 4}) before narration starts
    if co_spec and co_spec.get("flow") is not None and (not only or 1 in idx):
        co_flow = int(co_spec["flow"])
        co_secs = max(1.5, min(float(co_spec.get("secs", 4.0)), 12.0))
        co_fr = int(round(co_secs * FPS))
        take_flow(ep, "00_cold", co_flow)
        co_vid = find_vid(ep, "00_cold")
        co_pic = find_pic(ep, "00_cold")
        if co_vid or co_pic:
            if not co_vid and co_secs > pacing.HOLD_MAX_S: co_secs = pacing.HOLD_MAX_S; co_fr = int(round(co_secs * FPS))
            log(f"  cold-open: Flow {co_flow:02d} ({'VIDEO' if co_vid else 'IMAGE'}, {co_secs:.1f}s) before narration ...")
            cdir = work / "s00_cold"; cdir.mkdir(exist_ok=True)
            co_raw = cdir / "raw.mp4"; co_out = cdir / "cold.mp4"
            if co_vid:
                video_clip(co_vid, co_fr, co_raw, fade_in=0.35)
                co_mot = "flow_video"
            else:
                used_px = parallax.parallax_clip(co_pic, co_fr, 0, co_raw, cache_png=depth_dir / "00_cold.png", log=log) if px_on else False
                if used_px:
                    co_mot = "parallax"
                else:
                    c2 = cdir / "cold2x.jpg"; cover2x(co_pic, c2)
                    shot_clip(c2, co_fr, 0, co_raw, fade_in=0.35)
                    co_mot = "zoom"
            compose([co_raw], [co_fr], [], co_out, ep_seed=0)
            segs.append(co_out)
            if hit is not None:
                hit_items.append((int(round(0.05 * SR)), hit * 0.95))
            co_samples = int(round(co_fr / FPS * SR))
            timeline.append((0, co_samples, mood))
            tot_frames += co_fr
            cold_open_info = {"flow": co_flow, "secs": co_fr / FPS, "kind": "VIDEO" if co_vid else "IMAGE"}
            flow_used_log.append(dict(flow=co_flow, is_video=bool(co_vid), start_s=0.0, dur_s=co_fr / FPS, scene=0, stem="00_cold"))
            shot_log.append(dict(scene=0, stem="00_cold", start_s=0.0, dur_s=co_fr / FPS, motion=co_mot, kind="cold_open"))
        else:
            wmsg = f"cold_open asked for Flow {co_flow:02d}, but that file was not found — cold-open skipped."
            log("  WARNING: " + wmsg); warnings_list.append(wmsg)

    for n, i in enumerate(idx, 1):
        sc = scenes[i - 1]; a, who = voices_raw[i]
        ch = chapter_of(sc); card_fr = int(round(CARD * FPS)) if ch else 0
        body_fr = int(math.ceil((len(a) / SR + GAP) * FPS))
        mood = sc.get("mood", mood)
        log(f"  scene {n}/{len(idx)} ({who}, {len(a) / SR:.0f}s{', chapter' if ch else ''}) ...")
        sdir = work / f"s{i:02d}"; sdir.mkdir(exist_ok=True)

        # shots (filter out failed search-only shots when scene has other valid shots — Fix 1b)
        raw_shots = norm_shots(i, sc)
        valid_shots = []
        for s in raw_shots:
            is_missing_search = (s.get("search") or s.get("commons")) and not s.get("card") and not s.get("map") and s.get("flow") is None and not (find_pic(ep, s["stem"]) or find_vid(ep, s["stem"]))
            if is_missing_search:
                continue
            valid_shots.append(s)
        shots = valid_shots if valid_shots else raw_shots

        # Fix 3a: Protect Scene 1 opening (first 45 seconds)
        if i == 1:
            shots, open_warn = _protect_opening_shots(
                ep, shots, cold_open_flow=(cold_open_info["flow"] if cold_open_info else None), log=log)
            if open_warn:
                warnings_list.append(open_warn)

        # Chapter card (Fix 2c: blurred darkened scene image + subtle slide-up Urdu/English text animation)
        if ch:
            cbg = sdir / "card_bg.jpg"
            bg_src = _pick_card_media(ep, scenes, i, shots, k=None)
            blurred_card_bg(bg_src, cbg, seed=i, warm=True, work_dir=sdir)
            cbase = sdir / "card_base.mp4"
            animated_card_clip(cbg, None, card_fr, cbase)
            num = ch.get("n"); lab = f"CHAPTER {num}" if num else "CHAPTER"
            pa = sdir / "card_a.png"; pb = sdir / "card_b.png"
            card_text(pa, [(lab, 54, (225, 170, 60, 255), False)], H // 2)
            lines = [(lab, 46, (225, 170, 60, 255), False)]
            if ch.get("ur"): lines.append((ch["ur"], 110, (255, 255, 255, 255), True))
            if ch.get("en"): lines.append((ch["en"], 62, (255, 232, 170, 255), False))
            card_text(pb, lines, H // 2)
            card = sdir / "card.mp4"
            compose([cbase], [card_fr], [(str(pa), 0.15, 1.35, True, True), (str(pb), 1.35, CARD, True, True)], card)

        # Shot timings
        ns = max(1, int(round(body_fr / FPS / 6.5)))
        anchored = bool(shots) and all(isinstance(s.get("at"), int) for s in shots) \
            and all(shots[k]["at"] <= shots[k + 1]["at"] for k in range(len(shots) - 1))
        if anchored:                                                    # "at": N = this picture appears when sentence N starts (picture matches the words)
            st = transcribe.sentence_starts(texts[i], len(a) / SR) if texts.get(i) else sentence_starts(sc, voiced_mask(a))
            b = [0 if k == 0 or not st else int(round(st[min(max(s["at"], 1), len(st)) - 1] * FPS)) for k, s in enumerate(shots)]
            for k in range(len(b) - 1):                                 # same sentence: the first shot (e.g. the real picture) stays "secs" s (default 2)
                if shots[k + 1]["at"] == shots[k]["at"]:
                    b[k + 1] = max(b[k + 1], b[k] + int(round(float(shots[k].get("secs", 2.0)) * FPS)))
            # Fix 3a: Protect Flow shot timing inside the first 45 s of Scene 1
            if i == 1:
                for k, s in enumerate(shots):
                    if s.get("flow") is not None and b[k] < 45 * FPS and k + 1 < len(b):
                        fv = find_vid(ep, s["stem"])
                        min_s = min(max(vid_seconds(fv) if fv else 5.5, 5.0), 9.0) if k == 0 else (min(max(vid_seconds(fv) if fv else 4.5, 4.0), 8.0))
                        b[k + 1] = max(b[k + 1], b[k] + int(round(min_s * FPS)))
                # Keep timestamps non-decreasing and drop non-Flow shots squeezed < 1.5s in the protected opening
                kept_s, kept_b = [shots[0]], [0]
                for k in range(1, len(shots)):
                    tk = max(b[k], kept_b[-1])
                    if tk >= body_fr - int(1.6 * FPS):
                        if shots[k].get("flow") is not None:
                            kept_s.append(shots[k]); kept_b.append(min(tk, body_fr - 2 * XF))
                        continue
                    nxt_t = b[k + 1] if k + 1 < len(b) else body_fr
                    if shots[k].get("flow") is None and (nxt_t - tk) < int(1.5 * FPS) and tk < 45 * FPS:
                        continue
                    kept_s.append(shots[k]); kept_b.append(tk)
                shots, b = kept_s, kept_b
            b = [min(x, body_fr - 2 * XF) for x in b]
            vis = np.array([b[k + 1] - b[k] if k + 1 < len(b) else body_fr - b[k] for k in range(len(b))], int)
            vis = np.maximum(vis, 2 * XF); vis[-1] += body_fr - vis.sum()
            if vis[-1] < 2 * XF:                                        # sentences too close together: share the time equally instead
                vis = np.maximum(np.round(np.ones(len(shots)) / len(shots) * body_fr).astype(int), 2 * XF); vis[-1] += body_fr - vis.sum()
        else:
            if len(shots) < ns:                                         # not enough shots listed: repeat the last picture with another move
                while len(shots) < ns: shots.append(dict(shots[-1], stem=shots[-1]["stem"], w=1.0))
            ws = np.array([s.get("w", 1.0) for s in shots], float)
            vis = np.maximum(np.round(ws / ws.sum() * body_fr).astype(int), 2 * XF); vis[-1] += body_fr - vis.sum()
        # nothing stands longer than 8 s: a longer hold gets a second picture, a map step or a Flow shot
        def _clip_s(stem):
            if stem not in clip_secs: fv = find_vid(ep, stem); clip_secs[stem] = vid_seconds(fv) if fv else None
            return clip_secs[stem]
        shots, vis = pacing.split_holds(shots, vis, _spare_pictures(ep, scenes, i), FPS, XF, _clip_s, mapanim.step_spec,
                                         ready=lambda st: bool(find_pic(ep, st) or find_vid(ep, st)))
        if anchored:
            if SPLIT_S > 0:                                             # a picture longer than SPLIT_S seconds gets a second, different move
                s2, v2_ = [], []
                for s_, v_ in zip(shots, vis):
                    if s_.get("map") or s_.get("card") or find_vid(ep, s_["stem"]) or v_ <= SPLIT_S * FPS:
                        s2.append(s_); v2_.append(int(v_)); continue
                    parts = int(math.ceil(v_ / (SPLIT_S * FPS))); base_ = int(v_ // parts)
                    for q in range(parts):
                        s2.append(s_ if q == 0 else dict(s_, _again=True)); v2_.append(int(base_ if q < parts - 1 else v_ - base_ * (parts - 1)))
                shots, vis = s2, v2_
        vis = np.array(vis, int)

        clips = []
        scene_body_start_s = (tot_frames + card_fr) / FPS
        t_cursor = 0.0
        for k, s in enumerate(shots):
            fr = int(vis[k] + (XF if k < len(shots) - 1 else 0)); shot_no += 1
            dur_s = float(vis[k]) / FPS
            abs_start = scene_body_start_s + t_cursor
            t_cursor += dur_s
            vid = find_vid(ep, s["stem"])
            pic = find_pic(ep, s["stem"])

            if i == 1 and k == 0:
                if s.get("flow") is not None:
                    first_shot_desc = f"Google Flow {int(s['flow']):02d} ({'VIDEO' if vid else 'IMAGE'}) at {_mmss_plain(abs_start)}"
                elif s.get("map"):
                    first_shot_desc = f"Map ({s['stem']})"
                elif s.get("card"):
                    first_shot_desc = f"Title card ({s['stem']})"
                else:
                    first_shot_desc = f"Real picture ({s['stem']})"

            if not s.get("_again"):
                if s.get("flow") is not None and (vid or pic):
                    flow_used_log.append(dict(flow=int(s["flow"]), is_video=bool(vid), start_s=abs_start, dur_s=dur_s, scene=i, stem=s["stem"]))
                elif pic and s.get("flow") is None and not s.get("card") and not s.get("map"):
                    real_used_log.append(dict(stem=s["stem"], start_s=abs_start, dur_s=dur_s, scene=i))

            if vid:
                clip = sdir / f"shot{k}.mp4"; video_clip(vid, fr, clip); clips.append(clip)
                shot_log.append(dict(scene=i, stem=s["stem"], start_s=abs_start, dur_s=dur_s, motion="flow_video" if s.get("flow") is not None else "video"))
                continue
            if s.get("map"):                                            # animated map: places light up, a line travels between them
                try:
                    clip = sdir / f"shot{k}.mp4"; mapanim.map_clip(s["map"], fr, clip, sdir / f"map{k}"); clips.append(clip)
                    shot_log.append(dict(scene=i, stem=s["stem"], start_s=abs_start, dur_s=dur_s, motion="map"))
                    continue
                except Exception as e: log(f"    (map animation failed: {e} - picture/card used instead)")
            if pic and SKETCH_ON and i <= 4 and not sketched[0] and s.get("sketch") is not False:   # the main person of the video: pencil sketch
                pe = overlays.person_for(s.get("search"))
                if pe and pe.get("sketch"):
                    try:
                        clip = sdir / f"shot{k}.mp4"; overlays.sketch_clip(pic, fr, clip, sdir / f"sk{k}", FPS)
                        clips.append(clip); sketched[0] = True
                        shot_log.append(dict(scene=i, stem=s["stem"], start_s=abs_start, dur_s=dur_s, motion="sketch"))
                        continue
                    except Exception as e: log(f"    (pencil sketch failed: {e} - normal picture used)")
            if pic:
                clip = sdir / f"shot{k}.mp4"
                used_px = False
                if px_on:
                    used_px = parallax.parallax_clip(pic, fr, shot_no, clip, cache_png=depth_dir / f"{s['stem']}.png", log=log)
                if used_px:
                    clips.append(clip)
                    shot_log.append(dict(scene=i, stem=s["stem"], start_s=abs_start, dur_s=dur_s, motion="parallax"))
                else:
                    c2 = sdir / f"shot{k}_2x.jpg"; cover2x(pic, c2)
                    shot_clip(c2, fr, shot_no, clip); clips.append(clip)
                    shot_log.append(dict(scene=i, stem=s["stem"], start_s=abs_start, dur_s=dur_s, motion="zoom"))
            else:
                # Fix 2c: Title card over blurred, darkened scene/neighbor shot + animated Urdu/English text
                bgp = sdir / f"shot{k}_bg.jpg"
                bg_src = _pick_card_media(ep, scenes, i, shots, k=k)
                blurred_card_bg(bg_src, bgp, seed=shot_no, warm=(shot_no % 2 == 0), work_dir=sdir)
                tp = sdir / f"shot{k}_t.png"
                cd = s.get("card") if isinstance(s.get("card"), dict) else {}
                lines = []
                if cd.get("ur"): lines.append((cd["ur"], 120, (255, 255, 255, 255), True))
                if cd.get("en"): lines.append((cd["en"], 64, (255, 214, 120, 255), False))
                if lines: card_text(tp, [l for l in lines if l[0]], H // 2)
                clip = sdir / f"shot{k}.mp4"
                animated_card_clip(bgp, tp if lines else None, fr, clip); clips.append(clip)
                shot_log.append(dict(scene=i, stem=s["stem"], start_s=abs_start, dur_s=dur_s, motion="card_anim"))

        for e_, s_ in zip(shot_log[-len(shots):], shots):              # for the pacing check: what counts as one hold
            e_["hold"] = s_.get("_hold") or s_["stem"]
            if e_["motion"] in ("flow_video", "video"): e_["still_s"] = pacing.frozen_s(e_["dur_s"], _clip_s(s_["stem"]))

        # subtitles + key panel
        mask = voiced_mask(a)
        if texts.get(i): cues_ur, cues_en = transcribe.cues(texts[i], sc, len(a) / SR)
        else: cues_ur, cues_en = make_cues(sc, mask) if sc.get("narration_ur") else ([], [])
        ov = []
        if OVERLAYS_ON:                                                 # name + title of every person, small locator map for every place
            has_map = any(s.get("map") for s in shots); t0s = np.concatenate([[0], np.cumsum(vis)]) / FPS; loc_end = 0.0
            for k, s in enumerate(shots):
                if not s.get("search") or s.get("_again"): continue
                ta, tb = float(t0s[k]), float(t0s[k + 1])
                try:
                    pe = overlays.person_for(s["search"]); pl = None if pe else overlays.place_for(s["search"])
                    if pe and s["search"].lower() not in seen_people:
                        seen_people.add(s["search"].lower())
                        lp = sdir / f"lt{k}.png"
                        overlays.lowerthird_png(pe["en"], pe.get("ur", ""), pe.get("role", ""), pe.get("role_ur", ""), pe.get("years", ""), lp)
                        ov.append((str(lp), ta + 0.5, min(ta + 6.0, max(tb + 1.0, ta + 3.0)), True))
                    elif pl and not has_map and s["search"].lower() not in seen_places and ta + 0.3 >= loc_end:
                        seen_places.add(s["search"].lower())
                        lp = sdir / f"loc{k}.png"
                        overlays.locator_png(overlays.display_name(s["search"]), pl.get("ur", ""), pl["lat"], pl["lon"], pl.get("half", 7), lp)
                        loc_end = ta + 5.2; ov.append((str(lp), ta + 0.4, ta + 5.2, True))
                except Exception as e: log(f"    (overlay skipped: {e})")
        key = sc.get("key") or {}
        if not key and sc.get("text_on_screen"):
            parts = [p.strip() for p in sc["text_on_screen"].split("|")]
            key = {"en": parts[0], "ur": parts[-1] if len(parts) > 1 and has_rtl(parts[-1]) else ""}
        if key.get("en") or key.get("ur"):
            kp = sdir / "key.png"; key_png(key.get("en", ""), key.get("ur", ""), kp); ov.append((str(kp), 0.5, 5.0, True))
        show_en = "en" in BURN
        en_at = lambda t: next((e for (a1, b1, _, e) in cues_en if a1 - 0.01 <= t < b1), "")
        if "ur" in BURN or show_en:
            for k, (a1, b1, u, _) in enumerate(cues_ur):
                sp = sdir / f"sub{k}.png"; sub_png(u if "ur" in BURN else "", en_at((a1 + b1) / 2) if show_en else "", sp, show_en)
                ov.append((str(sp), a1, max(b1, a1 + 0.5), False))
        body = sdir / "body.mp4"; compose(clips, [int(v) for v in vis], ov, body, ep_seed=i)
        # bookkeeping
        start_s = (tot_frames) / FPS
        if ch: marks.append((start_s, ch.get("en") or ch.get("ur") or f"Chapter {ch.get('n', '')}"))
        if card_fr: segs.append(sdir / "card.mp4")
        segs.append(body)
        voice_start = start_s + card_fr / FPS
        voice_items.append((int(round(voice_start * SR)), a))
        if ch and riser is not None and hit is not None:
            r_off = int(round((start_s + 1.4) * SR)) - len(riser)
            riser_items.append((max(r_off, 0), riser)); hit_items.append((int(round((start_s + 1.4) * SR)), hit))
        elif sc.get("sfx") == "hit" and hit is not None:
            hit_items.append((int(round(voice_start * SR)), hit * 0.8))
        if FILL_ON:
            if not ch and (key.get("en") or key.get("ur")) and fills.get("stinger") is not None:      # date / name panel
                hit_items.append((int(round((voice_start + 0.4) * SR)), fills["stinger"] * 0.55))
            nxt = scenes[idx[n] - 1] if n < len(idx) else None
            if nxt is not None and not chapter_of(nxt):                                                  # guitar in the pause
                fk = {"tense": "fill_tense", "epic": "fill_epic"}.get(mood) or ("fill_a", "fill_b", "fill_c")[fill_n % 3]
                fill_n += 1
                if fills.get(fk) is not None:
                    hit_items.append((int(round((voice_start + len(a) / SR - 0.15) * SR)), fills[fk] * 0.5))
        tot_frames += card_fr + body_fr
        timeline.append((int(round(start_s * SR)), int(round(tot_frames / FPS * SR)), mood))
        try:
            st_ = transcribe.sentence_starts(texts[i], len(a) / SR) if texts.get(i) else sentence_starts(sc, mask)
            said_rows += retention.scene_rows(i, sc, texts.get(i), st_, voice_start, len(a) / SR)
        except Exception as e: log(f"    (no sentence times for scene {i}: {e})")
        for (a1, b1, u, _) in cues_ur: cues_ur_all.append((voice_start + a1, voice_start + b1, u))
        for (a1, b1, _, e) in cues_en: cues_en_all.append((voice_start + a1, voice_start + b1, e))
    timings["Scenes & compose"] = time.time() - t_scenes

    # 4. join video, mix sound, final file
    t0 = time.time()
    log("  joining scenes ...")
    lst = work / "list.txt"
    lst.write_text("".join(f"file '{p.as_posix()}'\n" for p in segs), encoding="utf-8")
    joined = work / "joined.mp4"
    run(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined])
    total_samples = int(round(tot_frames / FPS * SR))
    log("  mixing voice + music + drums ...")
    master = build_master(timeline, total_samples, voice_items, hit_items, riser_items)
    mw = work / "master.wav"; write_wav(mw, master)
    out_video.parent.mkdir(parents=True, exist_ok=True)
    run(["-i", joined, "-i", mw, "-map", "0:v", "-map", "1:a", "-af", "loudnorm=I=-15:TP=-1.5:LRA=9",
         "-c:v", "copy", "-c:a", "aac", "-b:a", "256k", "-shortest", out_video])
    if cues_ur_all: write_srt(out_dir / f"{ep}_subtitles_Urdu.srt", cues_ur_all)
    if cues_en_all: write_srt(out_dir / f"{ep}_subtitles_English.srt", cues_en_all)
    def mmss(t): t = int(t); return f"{t // 60}:{t % 60:02d}"
    (out_dir / f"{ep}_chapters.txt").write_text("\n".join(f"{mmss(t)} {name}" for t, name in marks) + "\n", encoding="utf-8")
    cr = IMGS / ep / "credits.txt"
    if cr.exists() and cr.read_text(encoding="utf-8").strip():
        (out_dir / f"{ep}_picture_credits.txt").write_text(
            "Picture credits (Wikimedia Commons) - paste into the video description:\n\n" + cr.read_text(encoding="utf-8"), encoding="utf-8")
    timings["Join & audio mix"] = time.time() - t0

    try: retention.save(out_dir, ep, tot_frames / FPS, said_rows, shot_log)       # AI HELP > 5 reads it (retention graph)
    except Exception as e: log(f"  (timeline.json not saved: {e})")

    # 5. Fix 6: Automatic CHECK - preview.jpg & CHECK - report.txt
    t0 = time.time()
    log("  making CHECK - preview.jpg and CHECK - report.txt ...")
    vinfo = qa_report.probe_video(out_video)
    try:
        qa_report.make_preview_sheet(out_video, out_dir / "CHECK - preview.jpg", interval=10, cols=6)
    except Exception as e:
        log(f"  (CHECK - preview.jpg failed: {e})")
    timings["Preview & report"] = time.time() - t0
    timings["Total (long video)"] = time.time() - t_all

    report_info = dict(
        ep=ep, title=data.get("title", ""), seconds=vinfo["seconds"] or (tot_frames / FPS),
        size_mb=vinfo["size_mb"], bitrate_mbps=vinfo["bitrate_mbps"],
        encoder=enc, parallax_on=px_on,
        cold_open=cold_open_info, first_shot_desc=first_shot_desc, warnings=warnings_list,
        flow_used=flow_used_log, flow_expected=flow_expected, flow_missing=flow_missing_nums,
        real_used=real_used_log, real_skipped=miss,
        shot_log=shot_log, timings=timings,
    )
    qa_report.write_check_report(out_dir / "CHECK - report.txt", report_info)
    log("  Stage timings: " + " | ".join(f"{k}: {v:.1f}s" for k, v in timings.items()))
    return {"seconds": tot_frames / FPS, "downloaded": got, "missing_pictures": miss,
            "timings": timings, "report_info": report_info}


# ============================================================
# Parallel rendering support functions
# ============================================================

def extract_flow_frame(ep: str, stem: str, out_path: Path):
    """Extract first frame from a Flow video for 2x image prep."""
    vid = find_vid(ep, stem)
    if not vid:
        # Try Flow folder
        for ext in (".mp4", ".mov", ".webm", ".mkv"):
            p = FLOW / ep / f"{stem}{ext}"
            if p.exists():
                vid = p
                break
    if not vid:
        raise FileNotFoundError(f"No video found for {stem} in {ep}")

    # Extract first frame with ffmpeg
    run([
        "-i", str(vid),
        "-vf", "select=eq(n\\,0),scale=3840:2160:force_original_aspect_ratio=increase,crop=3840:2160",
        "-frames:v", "1",
        "-y", str(out_path)
    ])


def compose_clips(clip_files: list[Path], vis_frames: list[int], out_path: str):
    """Compose multiple clips with crossfades into a single scene clip."""
    if not clip_files:
        raise ValueError("No clips to compose")
    if len(clip_files) == 1:
        shutil.copy2(clip_files[0], out_path)
        return

    # Build concat with crossfades
    XF = 15  # crossfade frames
    total_frames = sum(vis_frames)
    args = []
    for c in clip_files:
        args += ["-i", str(c)]

    parts, prev, acc = [], "[0:v]", 0
    for k in range(1, len(clip_files)):
        acc += vis_frames[k - 1]
        tr = TRANS[k % len(TRANS)]
        parts.append(f"{prev}[{k}:v]xfade=transition={tr}:duration={XF / FPS:.4f}:offset={acc / FPS:.4f}[x{k}]")
        prev = f"[x{k}]"

    if not parts:
        parts.append(f"{prev}null[z]")
        prev = "[z]"

    run(args + ["-filter_complex", ";".join(parts), "-map", prev,
                "-frames:v", total_frames, "-c:v", "libx264",
                "-preset", PRESET, "-crf", CRF, "-pix_fmt", "yuv420p", "-r", FPS, out_path])


def prepare_overlays(ep: str, episode_data: dict, scene_results: list) -> list:
    """Prepare overlay images for final composition."""
    # This is a simplified version - full overlay logic is in render.py
    # Returns list of (png_path, start_sec, end_sec, fade_bool)
    return []


def compose_final(clips: list[str], vis: list[int], overlays: list, out_path: str, episode_data: dict, settings: Any):
    """Compose final video from scene clips with overlays, music, subtitles."""
    # This is the main compose logic from render.py, adapted for parallel results
    total = sum(vis)
    n = len(clips)

    args = []
    for c in clips:
        args += ["-i", c]
    for ov_item in overlays:
        args += ["-loop", "1", "-framerate", FPS, "-i", ov_item[0]]

    parts, prev, acc = [], "[0:v]", 0
    for k in range(1, n):
        acc += vis[k - 1]
        tr = TRANS[k % len(TRANS)]
        parts.append(f"{prev}[{k}:v]xfade=transition={tr}:duration={XF / FPS:.4f}:offset={acc / FPS:.4f}[x{k}]")
        prev = f"[x{k}]"

    for k, ov_item in enumerate(overlays):
        png, a, b, fade = ov_item[:4]
        slide = ov_item[4] if len(ov_item) > 4 else False
        src = f"[{n + k}:v]"
        if fade:
            parts.append(f"{src}format=rgba,fade=t=in:st={a:.2f}:d=0.38:alpha=1,fade=t=out:st={max(b - 0.35, a):.2f}:d=0.35:alpha=1[o{k}]")
            src = f"[o{k}]"
        if slide:
            yexpr = f"'if(lt(t-{a:.2f}\\,0.50)\\,22*pow(1-max(0\\,t-{a:.2f})/0.50\\,2)\\,0)'"
            parts.append(f"{prev}{src}overlay=x=0:y={yexpr}:enable='between(t,{a:.3f},{b:.3f})'[y{k}]")
        else:
            parts.append(f"{prev}{src}overlay=0:0:enable='between(t,{a:.3f},{b:.3f})'[y{k}]")
        prev = f"[y{k}]"

    if not parts:
        parts.append(f"{prev}null[z]")
        prev = "[z]"

    # Use GPU args if available
    from settings import get_settings
    s = get_settings()
    final_args = s.gpu_args(args + ["-filter_complex", ";".join(parts), "-map", prev,
                    "-frames:v", total, "-c:v", "libx264",
                    "-preset", PRESET, "-crf", FINAL_CRF, "-pix_fmt", "yuv420p", "-r", FPS, out_path], final=True)
    run(final_args, final=True)


def _mmss_plain(sec):
    s = max(0, int(round(sec)))
    return f"{s // 60}:{s % 60:02d}"


if __name__ == "__main__":
    print("v2.py is used by RENDER.bat. To test the picture search:  python factory\\v2.py search \"Pashtun jirga\"")
    if len(sys.argv) > 2 and sys.argv[1] == "search":
        print(commons_search(" ".join(sys.argv[2:]), set()))
