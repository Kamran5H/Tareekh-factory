"""MCP server for the Explanation Videos factory (used by Kilo Code / any MCP client).

Gives an AI agent reliable tools instead of guesses:
  factory_status        what is done / next for every video
  check_script          the full script checker (validate_episodes.py), optional online Commons check
  check_flow_prompts    PROMPTS.txt against the script (flow_validator.py)
  wikipedia_search      search English Wikipedia (research starting point, with links)
  wikipedia_page        plain text of a Wikipedia article (facts + the URL to cite)
  commons_pictures_for  REAL picture files used in a Wikipedia article (exact "File:" names, size, licence)
  commons_file_info     does an exact "File:..." exist? size and licence
  transcript_summary    what the narrator really said (after TRANSCRIBE), sentence by sentence

Start (Kilo config):  uv run --no-project --python 3.12 --with mcp --with numpy factory/factory_mcp.py
Read-only: it never changes episode files, never uploads, never touches YouTube.
"""
import contextlib
import html
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel  # noqa: E402
import paths  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402

ROOT = HERE.parent
EPIS = ROOT / "episodes"
UA = re.sub(r"\W", "", channel.NAME) + "/1.0 (educational documentary videos)"
mcp = FastMCP("explanation-videos-factory")


def _get(url, params=None):
    if params: url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    for attempt in range(3):
        try:
            return json.load(urllib.request.urlopen(req, timeout=40))
        except urllib.error.HTTPError as e:
            if e.code != 429 or attempt == 2: raise
            time.sleep(4 * (attempt + 1))


def _wp(params):
    return _get("https://en.wikipedia.org/w/api.php", dict(params, format="json"))


def _imageinfo(titles):
    out = {}
    titles = list(titles)
    for i in range(0, len(titles), 40):
        d = _wp({"action": "query", "prop": "imageinfo", "iiprop": "size|extmetadata", "iiextmetadatafilter": "LicenseShortName|ImageDescription",
                 "titles": "|".join(titles[i:i + 40])})
        norm = {n["to"]: n["from"] for n in d["query"].get("normalized", [])}
        for p in d["query"]["pages"].values():
            ii = (p.get("imageinfo") or [None])[0]
            name = norm.get(p["title"], p["title"])
            if not ii: out[name] = {"exists": False}; continue
            meta = ii.get("extmetadata") or {}
            desc = re.sub(r"<[^>]+>", "", (meta.get("ImageDescription") or {}).get("value", ""))[:160]
            out[name] = {"exists": True, "width": ii.get("width"), "height": ii.get("height"),
                         "license": (meta.get("LicenseShortName") or {}).get("value", ""), "description": desc}
    return out


@mcp.tool()
def factory_status() -> str:
    """What is done and what comes next: TOPICS_DONE (NEXT number), VIDEO_STATUS, and per video which files exist."""
    lines = [(ROOT / "TOPICS_DONE.txt").read_text(encoding="utf-8").strip(), "",
             (ROOT / "VIDEO_STATUS.txt").read_text(encoding="utf-8").strip(), "", "FILES PER VIDEO:"]
    for jf in sorted(EPIS.glob(channel.GLOB + ".json")):
        ep = jf.stem
        rec = ROOT / "recordings" / ep
        flow = paths.FLOW / ep
        ready = paths.READY / ep
        n_rec = len(list(rec.glob("[0-9][0-9].wav"))) if rec.exists() else 0
        n_flow = len([p for p in flow.glob("[0-9]*.*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".mp4")]) if flow.exists() else 0
        lines.append(f"{ep}: script yes | recordings {n_rec} scenes | transcript {'yes' if (flow / 'transcript.json').exists() else 'no'}"
                     f" | PROMPTS.txt {'yes' if (flow / 'PROMPTS.txt').exists() else 'no'} | Flow files {n_flow}"
                     f" | rendered {'yes' if ready.exists() and list(ready.glob('*.mp4')) else 'no'}")
    return "\n".join(lines)


@mcp.tool()
def check_script(video: str, online: bool = True) -> str:
    """Run the script checker on a video (number like "1" or name like "ev001"). online=True also checks that every
    exact Commons file exists. Fix every ERROR before telling Kamran to record or render."""
    import validate_episodes
    f = EPIS / f"{channel.ep(video)}.json"
    if not f.exists(): return f"{f.name} not found in episodes"
    errors, warns = validate_episodes.validate_episode(f, online)
    out = [f"{f.stem}: {len(errors)} error(s), {len(warns)} warning(s)"] + ["ERROR   " + e for e in errors] + ["warning " + w for w in warns]
    return "\n".join(out + (["OK - ready for the next step."] if not errors else []))


@mcp.tool()
def check_flow_prompts(video: str) -> str:
    """Check Flow pictures and videos/evNNN/PROMPTS.txt against the script (headers, scenes, sentences, counts)."""
    import flow_validator
    ep = channel.ep(video)
    if not (paths.FLOW / ep / "PROMPTS.txt").exists(): return f"{ep}: no PROMPTS.txt yet"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        flow_validator.print_validation_result(flow_validator.validate_flow_prompts(ep))
    return buf.getvalue()


@mcp.tool()
def wikipedia_search(query: str, limit: int = 6) -> str:
    """Search English Wikipedia. Returns titles, short snippets and URLs - a starting point for research."""
    d = _wp({"action": "query", "list": "search", "srsearch": query, "srlimit": max(1, min(limit, 10))})
    rows = []
    for x in d["query"]["search"]:
        snip = html.unescape(re.sub(r"<[^>]+>", "", x.get("snippet", "")))
        rows.append(f"- {x['title']}: {snip}\n  https://en.wikipedia.org/wiki/{urllib.parse.quote(x['title'].replace(' ', '_'))}")
    return "\n".join(rows) or "nothing found"


@mcp.tool()
def wikipedia_page(title: str, max_chars: int = 8000) -> str:
    """Plain text of an English Wikipedia article (to check dates, numbers and names), plus its URL to cite.
    Wikipedia is a start: for important claims also open the article's own sources with webfetch."""
    d = _wp({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": title})
    p = next(iter(d["query"]["pages"].values()))
    if "missing" in p: return f"no article named {title!r} - use wikipedia_search first"
    url = "https://en.wikipedia.org/wiki/" + urllib.parse.quote(p["title"].replace(" ", "_"))
    return f"{p['title']}\n{url}\n\n" + (p.get("extract") or "")[:max(500, min(max_chars, 30000))]


@mcp.tool()
def commons_pictures_for(article: str, min_width: int = 1000) -> str:
    """Real picture files used in an English Wikipedia article, with exact "File:" names, size and licence.
    Use these names in "commons" shots (landscape and >= 1000 px first). Never invent a file name."""
    d = _wp({"action": "query", "generator": "images", "titles": article, "gimlimit": 80, "redirects": 1})
    titles = [p["title"] for p in (d.get("query", {}).get("pages") or {}).values()
              if not p["title"].lower().endswith((".svg", ".ogg", ".oga", ".webm", ".pdf", ".tif", ".gif"))]
    if not titles: return f"no pictures found for {article!r} (check the article title with wikipedia_search)"
    info = _imageinfo(titles)
    good = sorted(((n, i) for n, i in info.items() if i.get("exists") and (i.get("width") or 0) >= min_width),
                  key=lambda x: (not (x[1]["width"] >= x[1]["height"]), -x[1]["width"]))
    rows = [f"- {n} | {i['width']}x{i['height']} | {i['license'] or 'licence?'} | "
            f"{'landscape' if i['width'] >= i['height'] else 'portrait'} | {i['description']}" for n, i in good]
    return "\n".join(rows) or f"pictures exist but none is >= {min_width} px wide"


@mcp.tool()
def commons_file_info(files: list[str]) -> str:
    """Check exact Commons file names ("File:Wow signal.jpg"): exists? width x height, licence, description."""
    names = [f if f.startswith("File:") else "File:" + f for f in files]
    info = _imageinfo(names)
    return "\n".join(f"- {n}: " + (f"OK {i['width']}x{i['height']} {i['license']} | {i['description']}" if i.get("exists") else "DOES NOT EXIST")
                     for n, i in info.items())


@mcp.tool()
def transcript_summary(video: str) -> str:
    """After TRANSCRIBE: what the narrator really said, per scene.sentence, with his added words and skipped lines,
    plus the recording stamps needed for "spoken_for"."""
    ep = channel.ep(video)
    tf = paths.FLOW / ep / "transcript.json"
    if not tf.exists(): return f"{ep}: no transcript.json yet - he must run Colab box 2 TRANSCRIBE first"
    t = json.loads(tf.read_text(encoding="utf-8"))
    out = [f"{ep} stamps (use as spoken_for): {json.dumps(t.get('stamps', {}))}",
           f"missing scenes: {t.get('missing_scenes', [])}"]
    for x in t.get("sentences", []):
        out.append(f"{x['scene']}.{x['sentence']} @{x.get('start', 0):.0f}s SAID: {x.get('said', '')}"
                   + (f" | ADDED: {x['added']}" if x.get("added") else "") + (" | SKIPPED" if x.get("skipped") else ""))
    return "\n".join(out)


if __name__ == "__main__":
    mcp.run()
