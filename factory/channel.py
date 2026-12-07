"""The channel's own settings, read from _factory/CHANNEL.txt (name, watermark, hashtag, video number prefix)."""
import re
from pathlib import Path

_F = Path(__file__).resolve().parent.parent / "CHANNEL.txt"
_S = {}
if _F.exists():
    for line in _F.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1); _S[k.strip().lower()] = v.strip()

NAME = _S.get("name") or "Explanation Videos"
NAME_UR = _S.get("name_ur", "")
HASHTAG = _S.get("hashtag") or "#" + re.sub(r"\W", "", NAME)
CHANNEL_ID = _S.get("channel_id", "")
LINK = _S.get("link", "")
PREFIX = (re.sub(r"[^a-z]", "", (_S.get("prefix") or "ev").lower()) or "ev")[:6]

GLOB = PREFIX + "[0-9][0-9][0-9]"                # episodes/ev001.json, Ready to Upload/ev001 ...
EP_RE = re.compile(re.escape(PREFIX) + r"\d{3}")


def ep(arg):
    """'16', 'ev016', 'video 16' -> 'ev016'  ('' when there is no number)."""
    d = re.sub(r"\D", "", str(arg or ""))
    return PREFIX + d.zfill(3) if d else ""


def is_ep(s):
    return bool(EP_RE.fullmatch(str(s or "")))
