"""Visual check sheets and automatic render reports (Fix 1c & Fix 6).

  * make_pictures_check : images/<ep>/PICTURES_CHECK.jpg — contact sheet of every real picture
                          with its stem, English subtitle sentence, source, and any rejection reason.
  * make_preview_sheet  : Ready to Upload/<ep>/CHECK - preview.jpg — 1 frame every 10 s with timestamps.
  * write_check_report  : Ready to Upload/<ep>/CHECK - report.txt — length, bitrate, encoder, Flow shots,
                          missing Flow numbers, real pictures, motion check, short shots, stage timings.
"""
import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps


def _mmss(sec):
    s = max(0, int(round(sec)))
    return f"{s // 60}:{s % 60:02d}"


def _wrap_chars(draw, text, font, maxw, max_lines=2):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if not text:
        return []
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
            if len(lines) >= max_lines:
                break
    if cur and len(lines) < max_lines:
        lines.append(cur)
    if len(lines) == max_lines:
        base = lines[-1]
        if draw.textlength(base, font=font) > maxw:
            while len(base) > 4 and draw.textlength(base.rstrip() + "...", font=font) > maxw:
                base = base[:-1]
            lines[-1] = base.rstrip() + "..."
    return lines


def _sentence_en(sc, at):
    if not isinstance(at, int) or at < 1:
        return ""
    for key in ("spoken_en", "subtitle_en"):
        arr = sc.get(key)
        if isinstance(arr, list) and at <= len(arr) and str(arr[at - 1] or "").strip():
            return str(arr[at - 1]).strip()
    return ""


def make_pictures_check(ep, scenes, pic_meta=None, out_jpg=None):
    """Build images/<ep>/PICTURES_CHECK.jpg covering every real-picture shot (non-Flow, non-map, non-card)."""
    import v2
    folder = v2.IMGS / ep
    folder.mkdir(parents=True, exist_ok=True)
    out_jpg = Path(out_jpg) if out_jpg else (folder / "PICTURES_CHECK.jpg")
    if pic_meta is None:
        mp = folder / "_pic_meta.json"
        pic_meta = json.loads(mp.read_text(encoding="utf-8")) if mp.exists() else {}

    items = []
    for si, sc in enumerate(scenes, 1):
        for sh in v2.norm_shots(si, sc):
            if sh.get("flow") is not None or sh.get("map") or sh.get("card"):
                continue
            stem = sh["stem"]
            pic = v2.find_pic(ep, stem)
            vid = v2.find_vid(ep, stem)
            if vid and not pic:
                continue
            if not (pic or sh.get("commons") or sh.get("search") or sh.get("url")):
                continue
            m = pic_meta.get(stem, {})
            kind = "COMMONS" if sh.get("commons") else ("URL" if sh.get("url") else ("SEARCH" if sh.get("search") else "LOCAL"))
            sent = _sentence_en(sc, sh.get("at")) or sh.get("search") or sh.get("commons") or ""
            source = m.get("source") or sh.get("commons") or sh.get("url") or sh.get("search") or "local file"
            rejects = m.get("rejections") or []
            status = m.get("status") or ("ok" if pic else "missing")
            items.append(dict(stem=stem, scene=si, at=sh.get("at"), kind=kind, pic=pic,
                              sentence=sent, source=source, rejects=rejects, status=status))

    cols = 4
    tw, th = 560, 445
    iw, ih = 528, 297
    pad = 16
    hdr_h = 84
    n = len(items)
    rows = max(1, math.ceil(n / cols))
    W = cols * tw + (cols + 1) * pad
    H = hdr_h + rows * th + (rows + 1) * pad

    sheet = Image.new("RGB", (W, H), (18, 20, 26))
    d = ImageDraw.Draw(sheet)
    f_hdr = v2.latin(30, True)
    f_sub = v2.latin(20, False)
    f_b = v2.latin(20, True)
    f_s = v2.latin(17, False)
    f_xs = v2.latin(15, False)

    n_ok = sum(1 for x in items if x["pic"])
    n_bad = n - n_ok
    d.rectangle([0, 0, W, hdr_h], fill=(28, 32, 42))
    d.text((pad + 6, 14), f"PICTURES CHECK — {ep}", font=f_hdr, fill=(255, 214, 120))
    d.text((pad + 6, 50),
           f"Real pictures: {n} total  |  {n_ok} ready  |  {n_bad} skipped/missing  "
           f"(Check every picture matches its sentence and fits 16:9)",
           font=f_sub, fill=(210, 215, 225))

    if not items:
        d.text((pad + 20, hdr_h + 40), "No real-picture shots in this episode.", font=f_hdr, fill=(200, 200, 200))
        sheet.save(out_jpg, quality=90)
        return out_jpg

    for idx, it in enumerate(items):
        r, c = divmod(idx, cols)
        x0 = pad + c * (tw + pad)
        y0 = hdr_h + pad + r * (th + pad)
        d.rounded_rectangle([x0, y0, x0 + tw, y0 + th], radius=10, fill=(30, 34, 44), outline=(60, 66, 82), width=2)
        ix, iy = x0 + (tw - iw) // 2, y0 + 12

        dim_txt = ""
        warn_badge = ""
        if it["pic"]:
            try:
                im = Image.open(it["pic"])
                orig_w, orig_h = im.size
                dim_txt = f"{orig_w}x{orig_h}"
                if orig_h > orig_w * 0.9:
                    warn_badge = "PORTRAIT"
                elif orig_w < 1000:
                    warn_badge = "SMALL"
                im.draft("RGB", (iw * 2, ih * 2))
                im = im.convert("RGB")
                # letterbox inside 16:9 frame so the reviewer sees the true aspect ratio without hidden cropping
                bg = Image.new("RGB", (iw, ih), (12, 14, 18))
                thumb = ImageOps.contain(im, (iw, ih), Image.BILINEAR)
                bg.paste(thumb, ((iw - thumb.width) // 2, (ih - thumb.height) // 2))
                sheet.paste(bg, (ix, iy))
            except Exception as e:
                d.rectangle([ix, iy, ix + iw, iy + ih], fill=(70, 24, 24))
                d.text((ix + 16, iy + ih // 2 - 12), f"Unreadable image: {str(e)[:40]}", font=f_s, fill=(255, 190, 190))
        else:
            d.rectangle([ix, iy, ix + iw, iy + ih], fill=(64, 26, 28))
            d.text((ix + 18, iy + 90), "NO PICTURE (SKIPPED / REJECTED)", font=f_b, fill=(255, 160, 160))
            if it["rejects"]:
                ry = iy + 126
                for rj in it["rejects"][:4]:
                    for ln in _wrap_chars(d, rj, f_xs, iw - 36, 1):
                        d.text((ix + 18, ry), ln, font=f_xs, fill=(240, 200, 200))
                        ry += 20

        # top-left stem + kind badge
        tag = f" {it['stem']} · {it['kind']} " + (f"({dim_txt}) " if dim_txt else "")
        bw = int(d.textlength(tag, font=f_b)) + 10
        d.rounded_rectangle([ix + 6, iy + 6, ix + 6 + bw, iy + 34], radius=6, fill=(0, 0, 0, 210))
        d.text((ix + 11, iy + 8), tag, font=f_b, fill=(255, 214, 120))
        if warn_badge:
            ww = int(d.textlength(warn_badge, font=f_b)) + 16
            d.rounded_rectangle([ix + iw - ww - 6, iy + 6, ix + iw - 6, iy + 34], radius=6, fill=(195, 110, 20))
            d.text((ix + iw - ww + 2, iy + 8), warn_badge, font=f_b, fill=(255, 255, 255))

        # footer: English sentence + source
        fy = iy + ih + 10
        sc_lbl = f"Scene {it['scene']}" + (f" · sent {it['at']}" if it["at"] else "")
        d.text((ix, fy), sc_lbl, font=f_xs, fill=(155, 170, 195))
        fy += 20
        for ln in _wrap_chars(d, it["sentence"], f_s, iw, 2):
            d.text((ix, fy), ln, font=f_s, fill=(242, 244, 248))
            fy += 22
        src_str = str(it["source"])
        if len(src_str) > 85:
            src_str = src_str[:82] + "..."
        for ln in _wrap_chars(d, "Source: " + src_str, f_xs, iw, 2):
            d.text((ix, fy + 2), ln, font=f_xs, fill=(165, 205, 170) if it["pic"] else (245, 155, 155))
            fy += 18

    sheet.save(out_jpg, quality=90)
    return out_jpg


def probe_video(video_path):
    """Return dict(seconds, size_mb, bitrate_mbps) using ffmpeg output."""
    import v2
    p = Path(video_path)
    secs = v2.vid_seconds(p) if p.exists() else 0.0
    size_b = p.stat().st_size if p.exists() else 0
    size_mb = size_b / (1024 * 1024)
    bitrate_mbps = (size_b * 8 / secs / 1_000_000) if secs > 0 else 0.0
    return dict(seconds=secs, size_mb=size_mb, bitrate_mbps=bitrate_mbps)


def make_preview_sheet(video_path, out_jpg, interval=10, cols=6):
    """Extract 1 frame every `interval` seconds from the rendered video, stamp MM:SS, stitch into CHECK - preview.jpg."""
    import v2
    video_path = Path(video_path)
    out_jpg = Path(out_jpg)
    tw, th = 320, 180
    pad = 8
    hdr_h = 56
    tmp = Path(tempfile.mkdtemp(prefix="ev_prev_"))
    try:
        # Extract 1 frame every `interval` seconds starting right past fade-in (t=0.5s, 10.5s, 20.5s...)
        vf = (f"select='isnan(prev_selected_t)*gte(t\\,0.5)+gte(t-prev_selected_t\\,{interval})',"
              f"scale={tw}:{th}:force_original_aspect_ratio=decrease,"
              f"pad={tw}:{th}:(ow-iw)/2:(oh-ih)/2")
        subprocess.run([v2.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(video_path), "-vf", vf, "-fps_mode", "vfr", "-q:v", "3",
                        str(tmp / "f%05d.jpg")], check=True)
        frames = sorted(tmp.glob("f*.jpg"))
        if not frames:
            raise RuntimeError("No frames extracted from rendered video")
        n = len(frames)
        rows = max(1, math.ceil(n / cols))
        W = cols * tw + (cols + 1) * pad
        H = hdr_h + rows * th + (rows + 1) * pad
        sheet = Image.new("RGB", (W, H), (16, 18, 24))
        d = ImageDraw.Draw(sheet)
        f_hdr = v2.latin(24, True)
        f_ts = v2.latin(20, True)
        info = probe_video(video_path)
        clean_title = re.sub(r"[^\x20-\x7E]+", " ", video_path.stem.split("–")[0]).strip()
        clean_title = re.sub(r"\s+", " ", clean_title)[:58] or "Rendered Video"
        d.rectangle([0, 0, W, hdr_h], fill=(28, 32, 42))
        d.text((pad + 8, 14),
               f"RENDER PREVIEW — {clean_title}   |   {_mmss(info['seconds'])}   |   "
               f"{info['size_mb']:.0f} MB ({info['bitrate_mbps']:.1f} Mbit/s)   |   1 frame / {interval}s",
               font=f_hdr, fill=(255, 214, 120))
        for idx, fp in enumerate(frames):
            r, c = divmod(idx, cols)
            x0 = pad + c * (tw + pad)
            y0 = hdr_h + pad + r * (th + pad)
            im = Image.open(fp).convert("RGB")
            sheet.paste(im, (x0, y0))
            ts = _mmss(idx * interval)
            bw = int(d.textlength(ts, font=f_ts)) + 16
            d.rounded_rectangle([x0 + 6, y0 + 6, x0 + 6 + bw, y0 + 34], radius=5, fill=(0, 0, 0))
            d.text((x0 + 14, y0 + 8), ts, font=f_ts, fill=(255, 255, 255))
        out_jpg.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(out_jpg, quality=90)
        return out_jpg, n
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def write_check_report(out_txt, info):
    """Write Ready to Upload/<ep>/CHECK - report.txt and return the text."""
    lines = []
    ep = info.get("ep", "")
    secs = float(info.get("seconds", 0.0))
    lines.append(f"=== RENDER CHECK REPORT — {ep} ===")
    if info.get("title"):
        lines.append(f"Title       : {info['title']}")
    lines.append(f"Length      : {_mmss(secs)} ({secs:.1f} s)")
    if info.get("size_mb") is not None:
        lines.append(f"File size   : {info['size_mb']:.1f} MB  ({info.get('bitrate_mbps', 0):.2f} Mbit/s)")
    lines.append(f"Encoder     : {info.get('encoder', 'unknown')}  |  2.5D Parallax: {'ON' if info.get('parallax_on') else 'OFF'}")
    lines.append("")

    # Opening check
    lines.append("OPENING CHECK (first 45 s)")
    if info.get("cold_open"):
        co = info["cold_open"]
        lines.append(f"  Cold-open : Flow {int(co['flow']):02d} ({co.get('kind', 'clip')}) for {co['secs']:.1f} s before narration")
    else:
        lines.append("  Cold-open : none")
    if info.get("first_shot_desc"):
        lines.append(f"  Scene 1   : starts with {info['first_shot_desc']}")
    for w in info.get("warnings", []):
        lines.append(f"  WARNING   : {w}")
    lines.append("")

    # Flow shots
    flow_used = info.get("flow_used", [])
    flow_expected = info.get("flow_expected", [])
    flow_missing = info.get("flow_missing", [])
    uniq_used = len({int(x["flow"]) for x in flow_used})
    n_vid = sum(1 for x in flow_used if x.get("is_video"))
    n_img = len(flow_used) - n_vid
    extra_pl = f", {len(flow_used)} placements" if len(flow_used) != uniq_used else ""
    lines.append(f"GOOGLE FLOW SHOTS USED: {uniq_used} of {len(flow_expected)}  ({n_vid} videos, {n_img} images{extra_pl})")
    for x in flow_used:
        kind = "VIDEO" if x.get("is_video") else "IMAGE"
        lines.append(f"  Flow {int(x['flow']):02d} ({kind:5s})  at {_mmss(x['start_s'])}  ({x['dur_s']:.1f}s)  scene {x['scene']}  [{x['stem']}]")
    lines.append("Missing Flow numbers: " + (", ".join(flow_missing) if flow_missing else "None"))
    lines.append("")

    # Real pictures
    real_used = info.get("real_used", [])
    lines.append(f"REAL PICTURES USED: {len(real_used)}  (skipped/missing: {info.get('real_skipped', 0)})")
    if real_used:
        sample = ", ".join(f"{x['stem']}@{_mmss(x['start_s'])}" for x in real_used[:24])
        if len(real_used) > 24:
            sample += f" ... (+{len(real_used) - 24} more)"
        lines.append(f"  Stems: {sample}")
    lines.append("")

    # Motion & pacing check
    shot_log = info.get("shot_log", [])
    static_shots = [s for s in shot_log if s.get("motion") in ("zoom", "card", "static")]
    lines.append("MOTION & PACING CHECK")
    if static_shots:
        longest_static = max(static_shots, key=lambda s: s["dur_s"])
        lines.append(f"  Longest shot without video/parallax motion : {longest_static['dur_s']:.1f} s  "
                     f"(scene {longest_static['scene']}, {longest_static['stem']} at {_mmss(longest_static['start_s'])}, {longest_static['motion']})")
    else:
        lines.append("  Longest shot without video/parallax motion : None (all shots have video, 2.5D parallax, map, or animated card)")
    if shot_log:
        longest_any = max(shot_log, key=lambda s: s["dur_s"])
        lines.append(f"  Longest single shot overall                : {longest_any['dur_s']:.1f} s  "
                     f"(scene {longest_any['scene']}, {longest_any['stem']} at {_mmss(longest_any['start_s'])}, {longest_any['motion']})")
        # breakdown by motion type
        counts = {}
        for s in shot_log:
            counts[s["motion"]] = counts.get(s["motion"], 0) + 1
        lines.append("  Motion breakdown                           : " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    import pacing
    held = pacing.long_holds(shot_log)
    if held:
        lines.append(f"  One picture / map / card longer than {pacing.HOLD_MAX_S:.0f} s ({len(held)}):")
        for s in held:
            lines.append(f"    {s['level']:7s}: {_mmss(s['start_s'])}  scene {s['scene']}  [{s['stem']}]  {s['dur_s']:.1f} s ({s['motion']})"
                         + ("  - in the first 60 s: add a Flow shot or picture here" if s["level"] == "ERROR" else "  - add a second picture"))
    else:
        lines.append(f"  One picture / map / card longer than {pacing.HOLD_MAX_S:.0f} s   : None")
    short_shots = [s for s in shot_log if s["dur_s"] < 1.5]
    if short_shots:
        lines.append(f"  Shots shown < 1.5 s ({len(short_shots)}):")
        for s in short_shots:
            lines.append(f"    - {_mmss(s['start_s'])}  scene {s['scene']}  [{s['stem']}]  {s['dur_s']:.2f} s ({s['motion']})")
    else:
        lines.append("  Shots shown < 1.5 s                        : None")
    lines.append("")

    # Stage timings
    timings = info.get("timings") or {}
    if timings:
        lines.append("STAGE TIMINGS")
        for stage, dt in timings.items():
            lines.append(f"  {stage:20s}: {dt:6.1f} s  ({dt / 60:.1f} min)")
    text = "\n".join(lines) + "\n"
    Path(out_txt).parent.mkdir(parents=True, exist_ok=True)
    Path(out_txt).write_text(text, encoding="utf-8")
    return text
