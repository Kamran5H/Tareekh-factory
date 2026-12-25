"""AI HELP: do the "Claude steps" with ANY AI chat (ChatGPT, Gemini, Claude.ai ...).

    python factory/ai_help.py script            -> copies a full request for a NEW SCRIPT to the clipboard
    python factory/ai_help.py prompts 16        -> copies a request for the FACT CHECK + 10-14 FLOW PROMPTS of ev016
    python factory/ai_help.py save 16           -> reads the AI's answer from the clipboard and saves it in the right place

The answer may contain: the episode JSON (new script), the upload file, PROMPTS.txt, and/or exact subtitle fixes.
"""
import datetime
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
ROOT = HERE.parent
import channel
import flowprompts
import pace
import paths
import rerecord

EPIS = ROOT / "episodes"
MASTER = next(ROOT.glob("PROMPT - *.txt"))
EXAMPLES = ROOT / "examples"
SPLIT = re.compile(r"[۔؟!?]")


def ep_name(arg):
    return channel.ep(arg)


def n_sentences(ur):
    return len([p for p in SPLIT.split(ur or "") if p.strip()])


def to_clipboard(text):
    f = Path(tempfile.gettempdir()) / "tk_ai_request.txt"
    f.write_text(text, encoding="utf-8")
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"Set-Clipboard -Value (Get-Content -Raw -Encoding UTF8 '{f}')"], check=True)
    return f


def from_clipboard():
    r = subprocess.run(["powershell", "-NoProfile", "-Command",
                        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.stdout or ""


def latest_example():
    """A short example episode (first 2 scenes, without recording fields) so the AI copies the exact JSON shape."""
    d = json.loads((EXAMPLES / "example_episode.json").read_text(encoding="utf-8"))
    d = dict(d); d["scenes"] = []
    for sc in json.loads((EXAMPLES / "example_episode.json").read_text(encoding="utf-8"))["scenes"][:2]:
        sc = {k: v for k, v in sc.items() if not k.startswith("spoken")}
        sc["shots"] = [s for s in sc.get("shots", []) if s.get("flow") is None and not s.get("skip")]
        d["scenes"].append(sc)
    d.pop("shorts", None)
    return json.dumps(d, ensure_ascii=False, indent=1)


def req_script():
    topics = (ROOT / "TOPICS_DONE.txt").read_text(encoding="utf-8")
    up = (EXAMPLES / "example_upload.txt").read_text(encoding="utf-8")
    return f"""You are the script writer of the Urdu YouTube explainer documentary channel "{channel.NAME}".
Follow EVERY rule of the MASTER PROMPT below exactly. Write the NEXT video (the NEXT line of TOPICS_DONE),
unless I name another topic here: ____________

Research first and use only real, checkable facts with sources. Then give parts A to L of the master prompt.
LENGTH: 7-8 minutes. {pace.MIN_SCENES}-{pace.MAX_SCENES} scenes, {pace.MIN_SENTENCES}-{pace.MAX_SENTENCES} short sentences each, {pace.AIM_WORDS} Urdu words in total
(under {pace.MIN_WORDS:,} or over {pace.MAX_WORDS:,} words is rejected by my computer; I speak {pace.SPOKEN_WPM} words per minute).
ONE STORY, not a tour: follow the STORY SPINE section (one question asked in the hook and answered only in the last
60 seconds, 3-5 stops from the weakest to the strongest evidence, no "آج ہم دیکھیں گے" opener).
Never write stage words (موسیقی، میوزک، وقفہ، music, pause) inside narration_ur or narration_say: I read them aloud.
TITLE: one line, max {pace.TITLE_CHARS} characters. The Urdu and Hindi lines go in the description. thumb_text: max {pace.THUMB_WORDS} words.
VERY IMPORTANT for my computer, at the end give exactly these two blocks and nothing after them:
1) the factory JSON (part K) inside ONE ```json code block  (same structure as the EXAMPLE JSON below,
   "id" = the new number, subtitle_en has exactly one English line per Urdu sentence)
2) the upload file inside ONE ```text code block, with exactly the same headings as the EXAMPLE UPLOAD FILE below.

===== MASTER PROMPT =====
{MASTER.read_text(encoding="utf-8")}

===== TOPICS_DONE.txt =====
{topics}

===== EXAMPLE JSON (only the first 2 scenes of an earlier video, copy this shape) =====
{latest_example()}

===== EXAMPLE UPLOAD FILE =====
{up}
"""


def req_prompts(ep):
    jf = EPIS / f"{ep}.json"; tf = paths.FLOW / ep / "transcript.json"
    if not jf.exists(): sys.exit(f"  {jf.name} not found - is the script saved?")
    if not tf.exists(): sys.exit(f"  {ep}: run TRANSCRIBE first (no transcript.json).")
    d = json.loads(jf.read_text(encoding="utf-8")); t = json.loads(tf.read_text(encoding="utf-8"))
    rows = t["sentences"]; lines = []
    for k, x in enumerate(rows):
        nxt = rows[k + 1] if k + 1 < len(rows) and rows[k + 1]["scene"] == x["scene"] else None
        length = f"{nxt['start'] - x['start']:.0f}s" if nxt else "last"
        shots = [s for s in d["scenes"][x["scene"] - 1].get("shots", []) if s.get("at") == x["sentence"] and s.get("flow") is None and not s.get("skip")]
        kinds = ", ".join("map" if s.get("map") else "card" if s.get("card") else "photo:" + str(s.get("commons") or s.get("search") or "url") for s in shots) or "none"
        lines.append(f"{x['scene']}.{x['sentence']} | {length} | shots already: {kinds}\n   SAID: {x['said']}\n   SCRIPT: {x['script']}"
                     + (f"\n   ADDED BY HIM: {x['added']}" if x.get("added") else ""))
    return f"""You help the Urdu YouTube explainer documentary channel "{channel.NAME}" ({ep}: {d.get('title','')}).
The narrator recorded the script and spoke freely. Below is EXACTLY what he said, sentence by sentence
(scene.sentence | how long the sentence lasts | pictures already planned there).
Follow the MASTER PROMPT rules (SAFETY, PICTURES AND VIDEO, VISUAL QUALITY, AFTER THE RECORDING, FLOW PROMPT FORMAT).

Give me, in this order:
A) FACT CHECK: every wrong word, name, number, date or fact he said (scene.sentence, what he said, the correct
   wording, source) and which scenes he should record again.
B) 10 to 14 Google Flow prompts (4-5 VIDEO + 6-9 IMAGE) inside ONE ```text code block. Each header line MUST be exactly:
   === 07 | IMAGE | scene 5 | sentence 4 | when you say: <his first Urdu words of that sentence>
   then one paragraph prompt. Spread them evenly over the whole video; the hook sentence of scene 1 (sentence 1)
   MUST be paired with the strongest, most shocking Flow VIDEO (so the first 30-45 seconds open with Flow first);
   VIDEO only on sentences of 5-10 s, NEVER two videos next to each other;
   prefer sentences with "shots already: none". Start the block with this line:
   Save each output in this folder as 01 ... NN (pictures .jpg, videos .mp4). Aspect ratio 16:9.
C) Corrected subtitles ONLY for sentences where he said something WRONG (the subtitles must show the correct
   fact) inside ONE ```json code block like:  {{"spoken": {{"2.6": ["correct Urdu sentence", "correct English sentence"]}}}}

===== FOUND BY THE COMPUTER (check these first; add your own in part A) =====
{chr(10).join(rerecord.lines(rows))}
===== WHAT HE SAID =====
{chr(10).join(lines)}

===== MASTER PROMPT =====
{MASTER.read_text(encoding="utf-8")}
"""


def blocks(text):
    return [(m.group(1).lower(), m.group(2)) for m in re.finditer(r"```(\w*)[^\n]*\n(.*?)```", text, re.S)]


def find_json(text, key):
    for lang, body in blocks(text):
        try:
            v = json.loads(body)
            if isinstance(v, dict) and key in v: return v
        except Exception: pass
    dec = json.JSONDecoder()                                   # no code fences: look for a {...} that parses
    for m in re.finditer(r"\{", text):
        try:
            v, _ = dec.raw_decode(text[m.start():])
            if isinstance(v, dict) and key in v: return v
        except Exception: continue
    return None


def find_prompts(text):
    for lang, body in blocks(text):
        if flowprompts.HEAD.search(body): return body.strip() + "\n"
    i = text.find("=== 01")
    if i < 0: return None
    body = text[i:]
    j = body.find("```")
    return (body[:j] if j > 0 else body).strip() + "\n"


def find_upload(text):
    for lang, body in blocks(text):
        if "TITLE" in body and "DESCRIPTION" in body and not body.lstrip().startswith("{"): return body.strip() + "\n"
    return None


def save(ep_arg):
    text = from_clipboard()
    if len(text) < 50: sys.exit("  The clipboard is empty. In the AI chat, press the COPY button under its answer first.")
    done = []
    # 1. a new script
    d = find_json(text, "scenes")
    if d:
        ep = ep_name(str(d.get("id", ""))) or ep_name(ep_arg)
        if not ep: sys.exit(f"  The script JSON has no \"id\" - ask the AI to add \"id\": \"{channel.ep(1)}\".")
        d["id"] = ep; d.setdefault("format", 2)
        bad = [f"scene {i}: {n_sentences(sc.get('narration_ur'))} Urdu sentences but {len(sc.get('subtitle_en') or [])} English lines"
               for i, sc in enumerate(d.get("scenes", []), 1) if n_sentences(sc.get("narration_ur")) != len(sc.get("subtitle_en") or [])]
        jf = EPIS / f"{ep}.json"
        if jf.exists():
            old = jf.with_name(f"{ep}_before_{datetime.datetime.now():%Y%m%d_%H%M}.json"); jf.rename(old)
            print(f"  (the old {jf.name} was kept as {old.name})")
        jf.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        done.append(f"script saved: episodes/{jf.name}  ({len(d.get('scenes', []))} scenes)")
        if bad: done.append("WARNING - ask the AI to fix: " + "; ".join(bad))
        up = find_upload(text)
        if up: (EPIS / f"{ep}_upload.txt").write_text(up, encoding="utf-8"); done.append(f"upload file saved: episodes/{ep}_upload.txt")
        td = ROOT / "TOPICS_DONE.txt"
        if ep not in td.read_text(encoding="utf-8"):
            with td.open("a", encoding="utf-8") as f: f.write(f"\n{ep} | AI HELP | {d.get('title', '')} | {datetime.date.today()}\n")
        ep_arg = ep
    # 2. Flow prompts
    ep = ep_name(ep_arg)
    pr = find_prompts(text)
    if pr:
        if not ep: sys.exit("  Which video are these prompts for? Run SAVE again and type the number.")
        n = len(flowprompts.HEAD.findall(pr))
        if n == 0: sys.exit("  The prompt headers are not in the right form:  === 07 | IMAGE | scene 5 | sentence 4 | ...")
        out = paths.FLOW / ep; out.mkdir(parents=True, exist_ok=True)
        (out / "PROMPTS.txt").write_text(pr, encoding="utf-8")
        jf = EPIS / f"{ep}.json"
        if jf.exists():
            data = json.loads(jf.read_text(encoding="utf-8"))
            k = flowprompts.add_flow_shots(ep, data, force=True)
            jf.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            done.append(f"{n} Flow prompts saved in {paths.FLOW.name}/{ep}/PROMPTS.txt  ({k} shots placed in the video)")
        else:
            done.append(f"{n} Flow prompts saved (but episodes/{ep}.json is missing!)")
    # 3. corrected subtitles
    sp = find_json(text, "spoken")
    if sp and ep:
        jf = EPIS / f"{ep}.json"; tf = paths.FLOW / ep / "transcript.json"
        data = json.loads(jf.read_text(encoding="utf-8"))
        t = json.loads(tf.read_text(encoding="utf-8")) if tf.exists() else {}
        count = {}
        for x in t.get("sentences", []): count[x["scene"]] = max(count.get(x["scene"], 0), x["sentence"])
        k = 0
        for key, val in sp["spoken"].items():
            try: s, j = (int(p) for p in str(key).split("."))
            except ValueError: continue
            if not (1 <= s <= len(data["scenes"])) or not isinstance(val, list) or len(val) < 2: continue
            sc = data["scenes"][s - 1]; n = count.get(s) or n_sentences(sc.get("narration_ur"))
            for f in ("spoken_ur", "spoken_en"):
                lst = list(sc.get(f) or []); lst += [""] * (n - len(lst)); sc[f] = lst
            if 1 <= j <= n:
                sc["spoken_ur"][j - 1], sc["spoken_en"][j - 1] = val[0], val[1]; k += 1
                st = t.get("stamps", {}).get(str(s))
                if st: sc["spoken_for"] = st
        jf.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
        done.append(f"{k} corrected subtitle sentences saved")
    if not done:
        sys.exit("  Nothing found in the copied answer. Copy the WHOLE answer (the AI's copy button) and try again.")
    print("\n  DONE:"); [print("   - " + x) for x in done]
    if ep and (EPIS / f"{ep}.json").exists():                 # check the result at once (a weak AI makes many mistakes)
        import validate_episodes
        errors, warns = validate_episodes.validate_episode(EPIS / f"{ep}.json", online=True)
        print(f"\n  CHECK of {ep}: {len(errors)} error(s), {len(warns)} warning(s)")
        for e in errors: print("    ERROR  ", e)
        for w in warns[:15]: print("    warning", w)
        if errors: print("\n  Paste these ERROR lines back to the AI and ask it to fix them, then COPY + SAVE again.")


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")] or [""]
    mode = a[0].lower(); num = a[1] if len(a) > 1 else ""
    if mode == "script":
        to_clipboard(req_script()); print("  COPIED. Open ChatGPT / Gemini / Claude, press Ctrl+V and send.")
    elif mode == "prompts":
        ep = ep_name(num) or sys.exit("  Type the video number.")
        to_clipboard(req_prompts(ep)); print(f"  COPIED ({ep}). Open ChatGPT / Gemini / Claude, press Ctrl+V and send.")
    elif mode == "save":
        save(num)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
