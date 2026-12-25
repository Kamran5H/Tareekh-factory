"""CHECK a script before recording (and again before rendering).

    python factory/validate_episodes.py 1            check ev001 (number or name)
    python factory/validate_episodes.py 1 --online   also ask Wikipedia whether every exact Commons file really exists
    python factory/validate_episodes.py              check every episode

ERRORS stop the work (fix them first); WARNINGS are worth a look. Exit code 1 when there is any ERROR.
Catches the mistakes a weak AI makes: Urdu/English sentence counts that differ, Arabic letters instead of Urdu ones,
digits and Latin words in the spoken Urdu, a wrong sound guide, duplicated scenes, shots on sentences that do not
exist, a real picture before the first Google Flow shot, Shorts that point at missing pictures, invented Commons
files, too short or too long scripts, and an upload file that 4 DETAILS cannot read.
Story rules (25 Dec 2026): 7-8 minutes, 7-9 scenes, no stage words (music, pause) in the narration, no "today we will
see" opener, short hook, short title. Episodes finished before that day (pace.is_finished) skip these new rules.
After TRANSCRIBE it also prints the lines to RECORD AGAIN at the top (rerecord.py).
"""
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
import pace  # noqa: E402
from transcribe import norm, split_sentences  # noqa: E402

ROOT = HERE.parent
EPIS = ROOT / "episodes"
MOODS = {"calm", "tense", "epic"}
SHOT_KEYS = {"search", "commons", "url", "flow", "map", "card", "img", "at", "w", "secs", "skip", "kind", "ur", "en", "stem", "pan", "skip_why", "why", "note"}
PICTURE_KINDS = ("commons", "search", "url")
ARABIC_ONLY = re.compile(r"[يكةى]")          # ي ك ة ى  (Urdu uses ی ک ہ)
DIGITS = re.compile(r"[0-9٠-٩۰-۹]")
LATIN = re.compile(r"[A-Za-z]{2,}")
UPLOAD_HEADS = ["TITLE (best, already used as the file name)", "DESCRIPTION", "TAGS (15)", "PINNED COMMENT"]
UA = re.sub(r"\W", "", channel.NAME) + "/1.0 (educational documentary videos)"


STAGE_WORDS = {norm(w) for w in ("موسیقی", "میوزک", "وقفہ", "music", "pause")}
AGENDA = re.compile(re.sub(r"[\u0600-\u06FF]+", lambda m: norm(m.group()),             # "today we will see ...", "in this video we ..."
    "آج ہم (?:آپ کو )?(?:دیکھیں|جانیں|سمجھیں|سیکھیں|بات|بتائیں)|اس ویڈیو میں (?:ہم|میں|آپ)|آج کی (?:اس )?ویڈیو میں"))
SCRIPTS = {"English": re.compile(r"[A-Za-z]"), "Urdu": re.compile(r"[\u0600-\u06FF]"), "Hindi": re.compile(r"[\u0900-\u097F]")}


def stage_words(text):
    """Stage words (music, pause ...) as whole words, as they are written in the text."""
    return [w for w in re.split(r"[\s{}()\[\]]+", text or "") if norm(w).lower() in STAGE_WORDS]


def is_agenda(text):
    return bool(AGENDA.search(" ".join(norm(w) for w in (text or "").split())))


def story_checks(data, scenes, errors, warns):
    """The rules of 25 Dec 2026: one story in 7-8 minutes (not used for episodes finished before that day)."""
    words = sum(pace.n_words(sc.get("narration_ur")) for sc in scenes if isinstance(sc.get("narration_ur"), str))
    long = pace.mmss(words / pace.VIDEO_WPM * 60)
    if words < pace.MIN_WORDS:
        errors.append(f"only {words} Urdu words = about {long} - too short (minimum {pace.MIN_WORDS:,}, aim {pace.AIM_WORDS} = 7-8 minutes)")
    elif words > pace.MAX_WORDS:
        errors.append(f"{words} Urdu words = about {long} - too long: cut a stop, keep one story (maximum {pace.MAX_WORDS:,}, aim {pace.AIM_WORDS} = 7-8 minutes)")
    if not pace.MIN_SCENES <= len(scenes) <= pace.MAX_SCENES:
        warns.append(f"{len(scenes)} scenes (aim for {pace.MIN_SCENES}-{pace.MAX_SCENES})")
    parts = [(f"scene {i}", sc) for i, sc in enumerate(scenes, 1)]
    parts += [(f"Short {n} scene {j}", x) for n, sh in enumerate(data.get("shorts") or [], 1) for j, x in enumerate(sh.get("scenes") or [], 1)]
    for w, sc in parts:
        for f in ("narration_ur", "narration_say"):
            bad = stage_words(sc.get(f)) if isinstance(sc.get(f), str) else []
            if bad: errors.append(f"{w}: stage word in {f} ({', '.join(dict.fromkeys(bad))}) - he would read it aloud. Remove it"
                                  " (if the story is really about music, write دھن or گانے)")
    if scenes and isinstance(scenes[0].get("narration_ur"), str) and is_agenda(scenes[0]["narration_ur"]):
        errors.append("scene 1: \"today we will see\" / \"in this video\" opener - leave the question open instead")
    for i, sc in enumerate(scenes, 1):
        if not isinstance(sc.get("narration_ur"), str): continue
        secs = pace.spoken_seconds(sc["narration_ur"])
        n = len(split_sentences(sc["narration_ur"]))
        if i == 1 and secs > pace.HOOK_SECONDS: warns.append(f"scene 1: about {secs:.0f} s spoken - the hook should be under {pace.HOOK_SECONDS} s")
        elif secs > pace.SCENE_SECONDS: warns.append(f"scene {i}: about {secs:.0f} s spoken - keep a scene under {pace.SCENE_SECONDS} s")
        if not pace.MIN_SENTENCES <= n <= pace.MAX_SENTENCES:
            warns.append(f"scene {i}: {n} sentences (aim for {pace.MIN_SENTENCES}-{pace.MAX_SENTENCES} short ones)")
    ch = sum(1 for sc in scenes if sc.get("chapter"))
    if ch > pace.MAX_CHAPTERS: warns.append(f"{ch} chapters (maximum {pace.MAX_CHAPTERS}: one story with 3-5 stops, not a tour)")
    title = data.get("title", "")
    if len(title) > pace.TITLE_CHARS: warns.append(f"title is {len(title)} characters (aim for {pace.TITLE_CHARS} or fewer)")
    used = [k for k, rx in SCRIPTS.items() if rx.search(title)]
    if len(used) > 2: warns.append(f"title is in {len(used)} scripts ({', '.join(used)}) - one line; Urdu and Hindi lines go in the description")
    for f in ("thumb_text", "thumb_ur"):
        n = pace.n_words(data.get(f))
        if n > pace.THUMB_WORDS: warns.append(f"{f} has {n} words (maximum {pace.THUMB_WORDS} on the thumbnail)")


def picture_names(si, shots):
    """Picture names exactly as v2.norm_shots gives them (a skipped shot keeps its letter, so it is just absent)."""
    names = {}
    for k, s in enumerate(shots):
        if isinstance(s, str): s = {"search": s}
        if s.get("skip"): continue
        names[s.get("img") or f"{si:02d}{chr(97 + k)}"] = s
    return names


def commons_exists(titles):
    """{title: width (0 = missing)} via en.wikipedia (works where commons.wikimedia.org is blocked)."""
    res, titles = {}, list(titles)
    for i in range(0, len(titles), 40):
        q = urllib.parse.urlencode({"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "size",
                                    "titles": "|".join(titles[i:i + 40])})
        req = urllib.request.Request("https://en.wikipedia.org/w/api.php?" + q, headers={"User-Agent": UA})
        for attempt in range(3):
            try:
                d = json.load(urllib.request.urlopen(req, timeout=40)); break
            except Exception:
                if attempt == 2: raise
                time.sleep(5)
        norm = {n["to"]: n["from"] for n in d["query"].get("normalized", [])}
        for p in d["query"]["pages"].values():
            ii = (p.get("imageinfo") or [{}])[0]
            res[norm.get(p["title"], p["title"])] = ii.get("width", 0) if p.get("imageinfo") else 0
        time.sleep(1)
    return res


def check_text(where, ur, errors, warns):
    bad = sorted(set(ARABIC_ONLY.findall(ur)))
    if bad: errors.append(f"{where}: Arabic letters {' '.join(bad)} - use the Urdu letters ی ک ہ")
    if "{" in ur or "}" in ur: errors.append(f"{where}: braces belong only in narration_say, not in narration_ur")
    if DIGITS.search(ur): warns.append(f"{where}: digits in the spoken Urdu - write numbers and years as words")
    lat = LATIN.findall(ur)
    if lat: warns.append(f"{where}: English letters in the spoken Urdu ({', '.join(lat[:4])}) - write them in Urdu script")


def validate_episode(path, online=False):
    """Returns (errors, warnings) for one episode file."""
    errors, warns = [], []
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        return [f"not valid JSON: {e}"], []
    if data.get("format") != 2: errors.append("\"format\" must be 2")
    if data.get("id") != path.stem: errors.append(f"\"id\" is {data.get('id')!r} but the file is {path.stem}")
    if not channel.is_ep(path.stem): warns.append(f"file name {path.stem} is not like {channel.ep(1)}")
    title = data.get("title", "")
    if not title: errors.append("no \"title\"")
    elif len(title) > 100: errors.append(f"title is {len(title)} characters (max 100)")
    if not data.get("thumb_text"): warns.append("no \"thumb_text\" (thumbnail text)")

    scenes = data.get("scenes") or []
    if not scenes: return errors + ["no scenes"], warns
    finished = pace.is_finished(path.stem)
    if not finished: story_checks(data, scenes, errors, warns)
    seen, chapters, flows, commons = {}, 0, [], {}
    for si, sc in enumerate(scenes, 1):
        w = f"scene {si}"
        ur = sc.get("narration_ur") or ""
        if not isinstance(ur, str): errors.append(f"{w}: narration_ur must be one text"); continue
        en = sc.get("subtitle_en")
        if isinstance(en, str): en = [en]
        sents = split_sentences(ur)
        if not ur.strip(): errors.append(f"{w}: empty narration_ur")
        if not isinstance(en, list) or len(en) != len(sents):
            errors.append(f"{w}: {len(sents)} Urdu sentences but {len(en or [])} English subtitle lines (must be equal, same order)")
        key = re.sub(r"\W", "", ur)
        if key in seen: errors.append(f"{w}: same narration as scene {seen[key]} (copied scene)")
        seen[key] = si
        check_text(w, ur, errors, warns)
        say = sc.get("narration_say") or ""
        if say:
            if say.count("{") != say.count("}"): errors.append(f"{w}: narration_say has unbalanced braces")
            plain = re.sub(r"\s*\{[^}]*\}", "", say)
            if re.sub(r"\s+", " ", plain).strip() != re.sub(r"\s+", " ", ur).strip():
                errors.append(f"{w}: narration_say without the {{sounds}} is not the same text as narration_ur")
            for snd in re.findall(r"\{([^}]*)\}", say):
                if DIGITS.search(snd) or LATIN.search(snd): errors.append(f"{w}: sound guide {{{snd}}} must be Urdu letters only")
        if sc.get("mood") not in MOODS: errors.append(f"{w}: mood must be calm, tense or epic")
        if not isinstance(sc.get("key"), dict) or not sc["key"].get("en") or not sc["key"].get("ur"):
            warns.append(f"{w}: \"key\" needs en + ur")
        if sc.get("chapter"): chapters += 1
        for name in ("spoken_ur", "spoken_en"):
            if name in sc and len(sc[name]) != len(sents):
                errors.append(f"{w}: {name} has {len(sc[name])} lines but narration_ur has {len(sents)} sentences")
        shots = sc.get("shots") or []
        if not shots: warns.append(f"{w}: no shots (pictures)")
        for k, s in enumerate(shots):
            if isinstance(s, str): continue
            bad = set(s) - SHOT_KEYS
            if bad: errors.append(f"{w} shot {k + 1}: unknown keys {sorted(bad)}")
            at = s.get("at")
            if at is not None and not (isinstance(at, int) and 1 <= at <= max(1, len(sents))):
                errors.append(f"{w} shot {k + 1}: \"at\": {at} but the scene has {len(sents)} sentences")
            if s.get("flow") is not None: flows.append((s["flow"], si))
            if s.get("commons") and not s.get("skip"):
                c = s["commons"]
                if not c.startswith("File:"): errors.append(f"{w}: commons name must start with File: ({c})")
                commons.setdefault(c, []).append(si)
            if s.get("card") and not (isinstance(s["card"], dict) and (s["card"].get("ur") or s["card"].get("en"))):
                errors.append(f"{w} shot {k + 1}: card needs ur and en")
        if si == 1:
            first = next((s for s in shots if isinstance(s, dict) and not s.get("skip")), None)
            if first and (first.get("at") or 1) <= 1 and any(first.get(x) for x in PICTURE_KINDS + ("map",)):
                errors.append("scene 1: the hook sentence must not start with a real photo or map (the first Flow VIDEO goes there)")
    if chapters < 3: warns.append(f"only {chapters} chapters (\"chapter\" on the first scene of 3-5 chapters)")
    nums = [n for n, _ in flows]
    dup = sorted({n for n in nums if nums.count(n) > 1})
    if dup: errors.append(f"Flow numbers used twice: {dup}")

    # Shorts
    shorts = data.get("shorts") or []
    if len(shorts) != 3: warns.append(f"{len(shorts)} Shorts (the channel makes 3)")
    names = {}
    for si, sc in enumerate(scenes, 1): names.update(picture_names(si, sc.get("shots") or []))
    for n, sh in enumerate(shorts, 1):
        if "#Shorts" not in sh.get("title", ""): warns.append(f"Short {n}: title should end with #Shorts")
        ss = sh.get("scenes") or []
        if not 3 <= len(ss) <= 7: warns.append(f"Short {n}: {len(ss)} scenes (aim 4-6)")
        sw = sum(len((x.get("narration_ur") or "").split()) for x in ss)
        if not 70 <= sw <= 190: warns.append(f"Short {n}: {sw} words (45-60 s is about 110-160)")
        for j, x in enumerate(ss, 1):
            im = str(x.get("image", ""))
            shot = names.get(im)
            if not shot: errors.append(f"Short {n} scene {j}: picture \"{im}\" does not exist in the long video")
            elif not any(shot.get(k) for k in PICTURE_KINDS) and shot.get("flow") is None:
                warns.append(f"Short {n} scene {j}: \"{im}\" is a card/map, not a picture")
            check_text(f"Short {n} scene {j}", x.get("narration_ur") or "", errors, warns)

    if online and commons:
        try:
            got = commons_exists(commons)
            for c, sis in commons.items():
                wdt = got.get(c, 0)
                if not wdt: errors.append(f"Commons file does not exist (invented?): {c}  (scene {', '.join(map(str, sis))})")
                elif wdt < 700 and not c.lower().endswith(".svg"): warns.append(f"Commons file is small ({wdt}px wide): {c}")
        except Exception as e:
            warns.append(f"could not check Commons online ({e.__class__.__name__}) - run pics_only.py and look at PICTURES_CHECK.jpg")

    # Upload file (read by 4 DETAILS)
    up = path.with_name(f"{path.stem}_upload.txt")
    if not up.exists(): errors.append(f"{up.name} is missing")
    else:
        t = up.read_text(encoding="utf-8", errors="replace")
        for h in UPLOAD_HEADS:
            if h not in t: errors.append(f"{up.name}: heading \"{h}\" missing - 4 DETAILS cannot read it (copy examples/example_upload.txt)")
        m = re.search(r"TAGS \(15\)\s*\n(.+)", t)
        if m and len([x for x in m.group(1).split(",") if x.strip()]) != 15:
            warns.append(f"{up.name}: the TAGS line should have 15 tags")
        m = re.search(r"TITLE \(best, already used as the file name\)\s*\n(.+)", t)
        if m and title and m.group(1).strip() != title:
            warns.append(f"{up.name}: TITLE differs from the JSON title")
        if ARABIC_ONLY.search(t): warns.append(f"{up.name}: Arabic letters ي ك ة ى in the Urdu text")
    return errors, warns


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    online = "--online" in sys.argv
    files = [Path(a) if a.endswith(".json") else EPIS / f"{channel.ep(a)}.json" for a in args] \
        or sorted(EPIS.glob(channel.GLOB + ".json"))
    total = 0
    for f in files:
        if not f.exists(): print(f"  {f.name}: not found in episodes"); total += 1; continue
        if not pace.is_finished(f.stem):                       # what he must record again comes first
            import rerecord
            rerecord.print_for(f.stem)
        errors, warns = validate_episode(f, online)
        scenes = json.loads(f.read_text(encoding="utf-8")).get("scenes", [])
        words = sum(len(s.get("narration_ur").split()) for s in scenes if isinstance(s.get("narration_ur"), str))
        print(f"\n  {f.stem}: {len(errors)} error(s), {len(warns)} warning(s)   ({words} Urdu words, about {pace.mmss(words / pace.VIDEO_WPM * 60)} minutes)")
        for e in errors: print("    ERROR  ", e)
        for w in warns: print("    warning", w)
        if not errors: print("    OK - ready for the next step.")
        total += len(errors)
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
