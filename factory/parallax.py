"""2.5D depth parallax motion for still pictures (Fix 2b).

Replaces a flat 2D zoom with a subtle 3D camera push/drift where near objects move
faster than the distant background:
  * Colab GPU (PyTorch + CUDA) : Depth-Anything-V2-Small via transformers (fallback: MiDaS_small),
                                 plus GPU grid_sample rendering.
  * Laptop / CPU (when TK_PARALLAX=1): lightweight ONNX Depth-Anything-V2-Small via onnxruntime
                                 (downloaded once into factory/models/depth/), plus OpenCV remap.
  * Default on laptop (TK_PARALLAX=0) or when no backend is ready: returns False so v2.py uses
                                 the regular smooth zoom.

Depth maps are cached in images/<ep>/_depth/<stem>.png so re-renders are instant.
Frames are piped directly to ffmpeg (no temporary JPEG files on disk) and all sampling
coordinates stay strictly inside an overscanned 16:9 crop -> zero edge stretching artifacts.
"""
import math
import os
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

MODELS_DIR = Path(__file__).resolve().parent / "models" / "depth"
_ONNX_URL = "https://huggingface.co/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx"
_ONNX_MIRROR = "https://hf-mirror.com/onnx-community/depth-anything-v2-small/resolve/main/onnx/model_quantized.onnx"

_BACKEND = {"state": None}   # lazy init: {"kind": "hf"|"midas"|"onnx"|"none", ...}


def is_on():
    return os.environ.get("TK_PARALLAX", "0") == "1"


def is_portrait_source(src_path):
    """True for tall/portrait images that cover2x turns into blurred pillarboxes (skip parallax on those)."""
    try:
        with Image.open(src_path) as im:
            return im.height > im.width * 0.95
    except Exception:
        return False


def _crop16x9(im, tw, th):
    """Center-crop RGB PIL image to exact (tw, th) 16:9 frame."""
    im = im.convert("RGB")
    r = max(tw / im.width, th / im.height)
    nw, nh = int(math.ceil(im.width * r)), int(math.ceil(im.height * r))
    if nw != im.width or nh != im.height:
        im = im.resize((nw, nh), Image.LANCZOS)
    l = max(0, (im.width - tw) // 2)
    t = max(0, (im.height - th) // 2)
    return im.crop((l, t, l + tw, t + th))


def _init_backend(log=print):
    if _BACKEND["state"] is not None:
        return _BACKEND["state"]
    # 1. PyTorch CUDA on Colab GPU (fastest & highest quality)
    try:
        import torch
        if torch.cuda.is_available():
            try:
                from transformers import AutoImageProcessor, AutoModelForDepthEstimation
                mid = "depth-anything/Depth-Anything-V2-Small-hf"
                proc = AutoImageProcessor.from_pretrained(mid)
                model = AutoModelForDepthEstimation.from_pretrained(mid).to("cuda").eval()
                _BACKEND["state"] = {"kind": "hf", "torch": torch, "proc": proc, "model": model, "device": "cuda"}
                log("  2.5D parallax depth: Depth-Anything-V2-Small (GPU)")
                return _BACKEND["state"]
            except Exception as e1:
                try:
                    model = torch.hub.load("intel-isl/MiDaS", "MiDaS_small", trust_repo=True).to("cuda").eval()
                    tf = torch.hub.load("intel-isl/MiDaS", "transforms", trust_repo=True).small_transform
                    _BACKEND["state"] = {"kind": "midas", "torch": torch, "tf": tf, "model": model, "device": "cuda"}
                    log("  2.5D parallax depth: MiDaS_small (GPU)")
                    return _BACKEND["state"]
                except Exception as e2:
                    log(f"  (GPU depth models unavailable: {e1}; {e2} — trying ONNX)")
    except Exception:
        pass

    # 2. ONNX Runtime (works cleanly on CPU or CUDA if onnxruntime is installed)
    try:
        import onnxruntime as ort
        MODELS_DIR.mkdir(parents=True, exist_ok=True)
        model_path = MODELS_DIR / "depth_anything_v2_small_q.onnx"
        if not model_path.exists() or model_path.stat().st_size < 5_000_000:
            import v2
            log("  downloading 2.5D depth model (27 MB, one time) ...", flush=True)
            data = None
            for u in (_ONNX_URL, _ONNX_MIRROR):
                try:
                    data = v2._http_get(u, 180)
                    if data and len(data) > 5_000_000:
                        break
                except Exception:
                    continue
            if data and len(data) > 5_000_000:
                model_path.write_bytes(data)
        if model_path.exists() and model_path.stat().st_size > 5_000_000:
            provs = [p for p in ("CUDAExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
            sess = ort.InferenceSession(str(model_path), providers=provs or ["CPUExecutionProvider"])
            inp_name = sess.get_inputs()[0].name
            _BACKEND["state"] = {"kind": "onnx", "sess": sess, "inp": inp_name}
            log(f"  2.5D parallax depth: Depth-Anything-V2-Small ONNX ({provs[0] if provs else 'CPU'})")
            return _BACKEND["state"]
    except Exception as e:
        log(f"  (2.5D parallax depth not available, using smooth zoom: {e})")

    _BACKEND["state"] = {"kind": "none"}
    return _BACKEND["state"]


def _normalize_depth(raw):
    """Robustly normalize raw depth prediction to float32 [0, 1] where 1.0 = near, 0.0 = far."""
    d = np.asarray(raw, dtype=np.float32)
    d = np.nan_to_num(d, nan=0.0, posinf=0.0, neginf=0.0)
    lo, hi = np.percentile(d, 2), np.percentile(d, 98)
    if hi - lo < 1e-5:
        return np.full_like(d, 0.5, dtype=np.float32)
    return np.clip((d - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)


def estimate_depth(src_path, cache_png=None, log=print):
    """Estimate (or load cached) 16:9 depth map as float32 HxW in [0, 1] (1=near). Returns None if unavailable."""
    src_path = Path(src_path)
    st = src_path.stat()
    sig = f"{st.st_size}|{int(st.st_mtime)}|v1"
    meta_path = Path(cache_png).with_suffix(".meta") if cache_png else None

    if cache_png and Path(cache_png).exists() and meta_path and meta_path.exists():
        try:
            if meta_path.read_text(encoding="utf-8").strip() == sig:
                im = Image.open(cache_png).convert("L")
                return np.asarray(im, dtype=np.float32) / 255.0
        except Exception:
            pass

    bk = _init_backend(log=log)
    if bk["kind"] == "none":
        return None

    # Estimate depth on the exact 16:9 crop that will be rendered
    im = _crop16x9(Image.open(src_path), 1024, 576)

    if bk["kind"] == "hf":
        torch = bk["torch"]
        inputs = bk["proc"](images=im, return_tensors="pt")
        inputs = {k: v.to(bk["device"]) for k, v in inputs.items()}
        with torch.no_grad():
            pred = bk["model"](**inputs).predicted_depth
        raw = pred.squeeze().detach().float().cpu().numpy()
        d = _normalize_depth(raw)
    elif bk["kind"] == "midas":
        torch = bk["torch"]
        inp = bk["tf"](np.asarray(im)).to(bk["device"])
        with torch.no_grad():
            pred = bk["model"](inp)
        raw = pred.squeeze().detach().float().cpu().numpy()
        d = _normalize_depth(raw)
    elif bk["kind"] == "onnx":
        # Depth-Anything-V2-Small standard preprocessing: 518x518, RGB [0,1], ImageNet mean/std
        im518 = im.resize((518, 518), Image.BICUBIC)
        arr = np.asarray(im518, dtype=np.float32) / 255.0
        mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
        std = np.array([0.229, 0.224, 0.225], dtype=np.float32)
        arr = ((arr - mean) / std).transpose(2, 0, 1)[None, ...]
        out = bk["sess"].run(None, {bk["inp"]: arr})[0]
        raw = np.squeeze(out)
        d = _normalize_depth(raw)
    else:
        return None

    # Resize depth cleanly to 16:9 cache size (512x288 is plenty for smooth parallax & tiny on disk)
    d_img = Image.fromarray(np.clip(d * 255.0, 0, 255).astype("uint8"), mode="L").resize((512, 288), Image.BICUBIC)
    if cache_png:
        Path(cache_png).parent.mkdir(parents=True, exist_ok=True)
        d_img.save(cache_png)
        if meta_path:
            meta_path.write_text(sig, encoding="utf-8")
    return np.asarray(d_img, dtype=np.float32) / 255.0


def _smooth_depth(d, w, h):
    """Upsample depth map to (w, h) and soften sharp discontinuities to avoid foreground edge tearing."""
    import cv2
    df = cv2.resize(d.astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    # Soften transitions with Gaussian blur (~1.6% of width) so edges glide cleanly with no taffy stretch
    sigma = max(w * 0.016, 12.0)
    df = cv2.GaussianBlur(df, (0, 0), sigmaX=sigma, sigmaY=sigma)
    # Re-center around 0.5 in [-0.5, +0.5]
    return np.clip(df, 0.0, 1.0) - 0.5


def _ease_io(t):
    # Subtle smooth documentary drift: blend linear (75%) + smoothstep (25%) so motion feels steady & alive
    s = t * t * (3.0 - 2.0 * t)
    return 0.75 * t + 0.25 * s


def _params(motion, p):
    """Return (base_zoom, pan_x, pan_y, parallax_zoom, parallax_x, parallax_y) in normalized [-1, 1] units.
    Bounds keep all sampled coordinates strictly inside [-0.985, +0.985] of the overscanned source."""
    m = motion % 4
    c = p - 0.5  # [-0.5, +0.5]
    if m == 0:      # 3D push-in (near layer grows noticeably faster than far layer)
        return 1.08 + 0.065 * p, 0.0, 0.0, 0.052 * p, 0.0, 0.008 * c
    elif m == 1:    # 3D drift right + gentle push
        return 1.09 + 0.04 * p, 0.022 * c, 0.0, 0.026 * p, 0.028 * c, 0.0
    elif m == 2:    # 3D pull-out (near layer pulls back faster than background)
        return 1.145 - 0.065 * p, 0.0, 0.0, 0.052 * (1.0 - p), 0.0, -0.008 * c
    else:           # 3D drift left + gentle push
        return 1.09 + 0.04 * p, -0.022 * c, 0.0, 0.026 * p, -0.028 * c, 0.0


def parallax_clip(src_path, frames, motion, out, cache_png=None, w=1920, h=1080, fps=30, log=print):
    """Render a 2.5D parallax clip directly to `out` via ffmpeg stdin. Returns True on success, False to fall back."""
    if not is_on() or is_portrait_source(src_path):
        return False
    depth = estimate_depth(src_path, cache_png=cache_png, log=log)
    if depth is None:
        return False

    import cv2
    import v2
    # Overscan 1.16x gives crisp full-res sampling at every zoom level with zero border clamping
    ow, oh = int(round(w * 1.16)), int(round(h * 1.16))
    src_im = _crop16x9(Image.open(src_path), ow, oh)
    src_rgb = np.asarray(src_im, dtype=np.uint8)
    d_rel = _smooth_depth(depth, w, h)  # (h, w) in [-0.5, +0.5]

    # Precompute base normalized grid u, v in [-1, 1]
    u = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
    v = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]

    # Launch ffmpeg reading raw rgb24 frames from stdin (no disk I/O for individual frames!)
    vf = f"{v2.GRADE},noise=alls=3:allf=t,format=yuv420p"
    ff_args = v2.gpu_args([
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", fps, "-i", "pipe:0",
        "-vf", vf, "-frames:v", frames,
        "-c:v", "libx264", "-preset", v2.PRESET, "-crf", v2.CRF,
        "-pix_fmt", "yuv420p", "-r", fps, str(out)
    ])
    cmd = [v2.ffmpeg(), "-hide_banner", "-loglevel", "error", "-y"] + ff_args
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)

    use_gpu_warp = False
    try:
        bk = _BACKEND.get("state") or {}
        if bk.get("device") == "cuda":
            import torch
            import torch.nn.functional as F
            use_gpu_warp = True
            src_t = torch.from_numpy(src_rgb).to("cuda", dtype=torch.float32).permute(2, 0, 1).unsqueeze(0)
            d_t = torch.from_numpy(d_rel).to("cuda", dtype=torch.float32)
            u_t = torch.from_numpy(u).to("cuda", dtype=torch.float32).expand(h, w)
            v_t = torch.from_numpy(v).to("cuda", dtype=torch.float32).expand(h, w)
    except Exception:
        use_gpu_warp = False

    half_ow = (ow - 1) * 0.5
    half_oh = (oh - 1) * 0.5
    denom = max(frames - 1, 1)

    try:
        if use_gpu_warp:
            with torch.no_grad():
                for f in range(frames):
                    p = _ease_io(f / denom)
                    z, px, py, pz, dxp, dyp = _params(motion, p)
                    lz = z + pz * d_t
                    gx = torch.clamp(u_t / lz + px + dxp * d_t, -0.995, 0.995)
                    gy = torch.clamp(v_t / lz + py + dyp * d_t, -0.995, 0.995)
                    grid = torch.stack((gx, gy), dim=-1).unsqueeze(0)
                    warped = F.grid_sample(src_t, grid, mode="bilinear", padding_mode="reflection", align_corners=True)
                    frame = warped.squeeze(0).permute(1, 2, 0).clamp(0, 255).to(torch.uint8).cpu().numpy()
                    proc.stdin.write(frame.tobytes())
        else:
            for f in range(frames):
                p = _ease_io(f / denom)
                z, px, py, pz, dxp, dyp = _params(motion, p)
                inv_z = 1.0 / (z + pz * d_rel)
                gx = np.clip(u * inv_z + px + dxp * d_rel, -0.995, 0.995)
                gy = np.clip(v * inv_z + py + dyp * d_rel, -0.995, 0.995)
                map_x = (gx * half_ow + half_ow).astype(np.float32)
                map_y = (gy * half_oh + half_oh).astype(np.float32)
                frame = cv2.remap(src_rgb, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)
                proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        err = proc.stderr.read().decode(errors="ignore")
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg parallax encode failed: {err[-300:]}")
        return True
    except Exception as e:
        try:
            proc.kill()
        except Exception:
            pass
        log(f"    (2.5D parallax skipped for {Path(src_path).name}: {e} — using zoom)")
        return False
