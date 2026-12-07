"""Sharp enlarging of small pictures (AI super-resolution), so they do not look blurred or blocky on a 1080p screen.

Uses OpenCV's super-resolution network FSRCNN (small and fast on a normal laptop). The model files (about 40 KB each)
are downloaded once from GitHub into factory\\models\\. If anything is missing, a careful Lanczos enlarge with
light sharpening is used instead.
"""
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

MODELS = Path(__file__).resolve().parent / "models"
URLS = {2: "https://github.com/Saafke/FSRCNN_Tensorflow/raw/master/models/FSRCNN_x2.pb",
        3: "https://github.com/Saafke/FSRCNN_Tensorflow/raw/master/models/FSRCNN_x3.pb",
        4: "https://github.com/Saafke/FSRCNN_Tensorflow/raw/master/models/FSRCNN_x4.pb"}
ON = os.environ.get("TK_SUPERRES", "1") != "0"
_SR = {}
_FAILED = [False]


def _net(scale):
    if scale in _SR: return _SR[scale]
    import v2
    cv2 = v2._need("cv2", "opencv-contrib-python-headless")
    if cv2 is None or not hasattr(cv2, "dnn_superres"):
        raise RuntimeError("OpenCV super-resolution is not installed")
    MODELS.mkdir(parents=True, exist_ok=True)
    f = MODELS / f"FSRCNN_x{scale}.pb"
    if not f.exists() or f.stat().st_size < 5000:
        f.write_bytes(v2._http_get(URLS[scale], 60))
    sr = cv2.dnn_superres.DnnSuperResImpl_create()
    sr.readModel(str(f)); sr.setModel("fsrcnn", scale)
    _SR[scale] = (sr, cv2)
    return _SR[scale]


def _plain(im, r):
    out = im.resize((max(1, int(im.width * r)), max(1, int(im.height * r))), Image.LANCZOS)
    return out.filter(ImageFilter.UnsharpMask(radius=1.6, percent=70, threshold=2))


def upscale(im, r):
    """Return the picture enlarged by about r (at least as big as asked)."""
    im = im.convert("RGB")
    if r <= 1.05: return im
    if not ON or _FAILED[0] or im.width * im.height > 3_000_000:
        return _plain(im, r)
    try:
        scale = 2 if r <= 2.2 else (3 if r <= 3.2 else 4)
        sr, cv2 = _net(scale)
        bgr = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
        big = sr.upsample(bgr)
        out = Image.fromarray(cv2.cvtColor(big, cv2.COLOR_BGR2RGB))
        if r > scale * 1.05:                                   # still too small: finish with a careful enlarge
            out = out.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
        return out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=45, threshold=3))
    except Exception as e:
        print(f"    (AI enlarging not available, using normal sharp enlarging: {e})")
        _FAILED[0] = True
        return _plain(im, r)
