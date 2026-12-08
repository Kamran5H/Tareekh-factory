"""Video factory - PUBLISH (5 PUBLISH.bat).
Does by itself what Claude did by hand for ev001 in YouTube Studio:
  upload the video, title, description (chapters, sources, picture credits), tags, not made for kids,
  altered content (yes when Google Flow shots are used), Education category, Urdu language, thumbnail,
  Public / Schedule / Private, Urdu + English subtitles, and the pinned comment.
It drives a separate Chrome window (its own profile, you sign in to Google there once).
It asks its questions first and uploads only after you type YES. A video that is already on YouTube is
remembered in 'Ready to Upload\\evNNN\\published.json' and is never uploaded twice."""
import datetime as dt
import json
import os
import re
import socket
import subprocess
import sys
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel
import yt_upload as Y          # Studio helpers (tested on live Studio): set_box, attach_file, wait_dialog_ready, pick_date ...
import yt_details as D         # uses_ai_visuals (Flow shots -> altered content Yes)

READY, ROOT = Y.READY, Y.ROOT
PORT = 9222
PROFILE = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ExplanationVideos" / "yt_chrome"   # not in Drive
PREFS = HERE / "publish_settings.json"          # remembers the answers you gave last time (not secret)
URL_RE = re.compile(r":?\s*\(?https?://\S+\)?")


def say(m=""): print("  " + m, flush=True)


def ask(q, default=""):
    a = input(f"\n  {q} " + (f"[{default}] " if default else "")).strip()
    return a or default


def yes(q, default="y"):
    return ask(q + " (y/n)", default).lower().startswith("y")


# ----------------------------------------------------------------------------- what to upload
def episode_files(ep):
    d = READY / ep
    vids = sorted(d.glob("*.mp4"))
    thumbs = sorted(d.glob(f"{ep}_thumbnail*.jpg"), key=lambda p: p.stat().st_mtime)
    return dict(dir=d, video=vids[0] if vids else None, thumb=thumbs[-1] if thumbs else None,
                ur=d / f"{ep}_subtitles_Urdu.srt", en=d / f"{ep}_subtitles_English.srt", upload=d / "upload.txt")


def unpublished():
    out = []
    for d in sorted(READY.glob(channel.GLOB)):
        if any(d.glob("*.mp4")) and (d / "upload.txt").exists() and not (d / "published.json").exists():
            out.append(d.name)
    return out


def skipped_pictures(ep):
    try:
        data = json.loads((ROOT / "episodes" / f"{ep}.json").read_text(encoding="utf-8"))
    except Exception:
        return set()
    out = set()
    for sc in data.get("scenes", []):
        for sh in sc.get("shots") or []:
            if isinstance(sh, dict) and sh.get("skip") and sh.get("img"): out.add(str(sh["img"]))
    return out


def build_description(ep, d, links_ok):
    """upload.txt description + chapters + sources; picture credits of the pictures really used; Flow note.
    links_ok=False (no 'advanced features' yet): YouTube refuses web links, so they are taken out."""
    meta = Y.parse_upload(d, ep)
    desc = meta["desc"]
    desc = re.sub(r"\nPictures: [^\n]*", "", desc)
    lines = []
    cred = d / f"{ep}_picture_credits.txt"
    if cred.exists():
        skip = skipped_pictures(ep)
        for ln in cred.read_text(encoding="utf-8", errors="replace").splitlines():
            p = [x.strip() for x in ln.split("|")]
            if len(p) >= 5 and p[0] not in skip:
                what = re.sub(r"^Commons:\s*File:", "", p[1]).rsplit(".", 1)[0]
                lines.append(f"- {what}: {p[2]} ({p[3]})" + ("" if not links_ok else f" {p[4]}"))
    block = ""
    if lines: block += "PICTURE CREDITS (Wikimedia Commons)\n" + "\n".join(lines) + "\n"
    if D.uses_ai_visuals(ep): block += "AI-generated scenes made with Google Flow.\n"
    if block:
        m = re.search(r"\n(#\w[^\n]*)\s*$", desc)                     # put the credits before the hashtag line
        desc = (desc[:m.start()] + "\n\n" + block + "\n" + m.group(1)) if m else (desc + "\n\n" + block)
    if not links_ok:
        desc = "\n".join(URL_RE.sub("", ln).rstrip() for ln in desc.split("\n"))
    desc = re.sub(r"\n{3,}", "\n\n", desc)
    meta["desc"] = D.fit_bytes(desc.strip())
    return meta


# ----------------------------------------------------------------------------- Chrome
def port_open():
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def find_chrome():
    for base in (os.environ.get("PROGRAMFILES"), os.environ.get("PROGRAMFILES(X86)"), os.environ.get("LOCALAPPDATA")):
        if base and (Path(base) / "Google/Chrome/Application/chrome.exe").exists():
            return str(Path(base) / "Google/Chrome/Application/chrome.exe")
    return None


def start_chrome():
    if port_open(): return
    exe = find_chrome()
    if not exe: sys.exit("  Google Chrome was not found on this laptop.")
    PROFILE.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([exe, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}", "--no-first-run",
                      "https://studio.youtube.com/"])
    for _ in range(60):
        if port_open(): return
        time.sleep(0.5)
    sys.exit("  The Chrome window did not start. Close all 'YouTube Publisher' Chrome windows and try again.")


# ----------------------------------------------------------------------------- Studio steps
def click_text(page, text, timeout=8000):
    page.get_by_text(text, exact=True).first.click(timeout=timeout)


def pick_option(page, trigger_css, label):
    page.locator(trigger_css).first.click(timeout=8000); time.sleep(0.8)
    page.locator("tp-yt-paper-item, ytcp-ve, [role=option]").filter(has_text=re.compile(rf"^\s*{re.escape(label)}\s*$")).first.click(timeout=8000)
    time.sleep(0.5)


def fill_details(page, meta, f, ep, verified, warn):
    Y.set_box(page, 0, meta["title"]); time.sleep(0.5)
    Y.set_box(page, 1, meta["desc"]); time.sleep(0.5)
    if verified and f["thumb"]:
        try: Y.attach_file(page, "#file-loader", f["thumb"]); time.sleep(3); say("thumbnail set: " + f["thumb"].name)
        except Exception as e: warn(f"thumbnail: {e}")
    try: page.locator('tp-yt-paper-radio-button[name="VIDEO_MADE_FOR_KIDS_NOT_MFK"]').click(timeout=8000); say("not made for kids")
    except Exception as e: warn(f"'not made for kids': {e}")
    try:
        page.locator("#toggle-button").filter(has_text="Show more").first.click(timeout=5000)
    except Exception:
        try: click_text(page, "Show more", 5000)
        except Exception: pass
    time.sleep(1)
    ai = D.uses_ai_visuals(ep)
    try:
        page.locator('tp-yt-paper-radio-button[name="VIDEO_HAS_ALTERED_CONTENT_%s"]' % ("YES" if ai else "NO")).click(timeout=8000)
        say("altered content: " + ("Yes (Google Flow shots)" if ai else "No"))
    except Exception as e: warn(f"altered content ({'Yes' if ai else 'No'}): {e}")
    try:
        page.locator("#tags-container input, ytcp-chip-bar input").first.click(timeout=8000)
        page.keyboard.type(", ".join(meta["tags"]) + ",", delay=2); page.keyboard.press("Enter"); time.sleep(0.5)
        say(f"{len(meta['tags'])} tags")
    except Exception as e: warn(f"tags: {e}")
    try:
        pick_option(page, "ytcp-form-language-input #trigger, #language-input #trigger", "Urdu"); say("language: Urdu")
    except Exception as e: warn(f"video language Urdu: {e}")
    try:
        pick_option(page, "ytcp-form-select#category #trigger, #category #trigger", "Education"); say("category: Education")
    except Exception as e: warn(f"category Education: {e}")


def set_visibility(page, mode, when, warn):
    for _ in range(3):                                       # Details -> Video elements -> Checks -> Visibility
        page.locator("#next-button").click(); time.sleep(1.5)
    if mode == "schedule":
        return _schedule(page, when, warn)
    name = {"public": "PUBLIC", "private": "PRIVATE", "unlisted": "UNLISTED"}[mode]
    page.locator(f'tp-yt-paper-radio-button[name="{name}"]').first.click(timeout=8000); time.sleep(1)
    page.locator("#done-button").click(); time.sleep(5)


def _schedule(page, when, warn):
    page.evaluate("(document.querySelector('#second-container-expand-button') || document.querySelector('#visibility-title')).click()")
    time.sleep(1.5)
    if not Y.pick_date(page, when): warn(f"schedule date {when:%Y-%m-%d} (set it in Studio)")
    if not Y.pick_time(page, when.strftime("%H:%M")): warn(f"schedule time {when:%H:%M} (set it in Studio)")
    page.locator("#done-button").click(); time.sleep(5)


def close_popups(page):
    for name in ("Got it", "Close"):
        try:
            b = page.get_by_role("button", name=name)
            if b.count(): b.first.click(timeout=3000); time.sleep(1)
        except Exception: pass


def add_subtitles(page, vid, label, path, warn):
    """Studio > Subtitles: the language row -> Add -> Upload file -> With timing -> Continue -> file -> Publish."""
    page.goto(f"https://studio.youtube.com/video/{vid}/translations", wait_until="domcontentloaded"); time.sleep(6)
    rows = page.locator("ytgn-video-translation-row")
    row = rows.filter(has=page.locator(".language-text", has_text=re.compile(rf"^\s*{label}\b")))
    if not row.count():
        page.locator("#add-translations-button").click(); time.sleep(1.2)
        page.locator("tp-yt-paper-item").filter(has_text=re.compile(rf"^\s*{label}\s*$")).first.click(); time.sleep(3)
        row = page.locator("ytgn-video-translation-row").filter(has=page.locator(".language-text", has_text=re.compile(rf"^\s*{label}\b")))
    cell = row.first.locator("td.tablecell-captions")
    if "Published" in (cell.inner_text() or ""):
        say(f"{label} subtitles were already there"); return
    cell.hover(); time.sleep(0.8)
    cell.locator("ytcp-icon-button, ytcp-button").first.click(); time.sleep(4)
    click_text(page, "Upload file"); time.sleep(1.5)
    with page.expect_file_chooser(timeout=15000) as fc:
        page.get_by_role("button", name="Continue").last.click()
    fc.value.set_files(str(path)); time.sleep(6)
    page.get_by_role("button", name="Publish").last.click(); time.sleep(5)
    say(f"{label} subtitles published")


def post_comment(page, vid, text, can_pin, warn):
    page.goto(f"https://www.youtube.com/watch?v={vid}", wait_until="domcontentloaded"); time.sleep(6)
    page.evaluate("document.querySelector('video') && document.querySelector('video').pause()")
    for _ in range(12):
        page.mouse.wheel(0, 600); time.sleep(0.8)
        if page.locator("ytd-comment-simplebox-renderer #placeholder-area").count(): break
    page.locator("ytd-comment-simplebox-renderer #placeholder-area").first.click(); time.sleep(1)
    box = page.locator("ytd-commentbox #contenteditable-root").first
    box.click(); page.keyboard.insert_text(text); time.sleep(0.8)
    page.locator("ytd-commentbox #submit-button").first.click(); time.sleep(4)
    say("comment posted")
    if not can_pin: return
    try:
        page.locator("ytd-comment-thread-renderer #action-menu button").first.click(timeout=8000); time.sleep(1)
        page.locator("ytd-menu-navigation-item-renderer, tp-yt-paper-item").filter(has_text="Pin").first.click(timeout=5000); time.sleep(1.5)
        page.locator("#confirm-button").first.click(timeout=5000); time.sleep(2)
        say("comment pinned")
    except Exception as e: warn(f"pin the comment: {e}")


# ----------------------------------------------------------------------------- main
def main():
    print("\n  ==================  PUBLISH TO YOUTUBE  ==================")
    left = unpublished()
    if not left:
        say("Every finished video in 'Ready to Upload' is already published (published.json). Nothing to do.")
        return
    prefs = json.loads(PREFS.read_text(encoding="utf-8")) if PREFS.exists() else {}
    say("Not yet published: " + ", ".join(left))
    ep = ask("Which episode? (number like 2, or ev002)", left[0]).strip().lower()
    if ep.isdigit(): ep = f"{channel.PREFIX}{int(ep):03d}"
    if ep not in left:
        sys.exit(f"  {ep} is not in the list above (missing video/upload.txt, or already published).")
    f = episode_files(ep)
    verified = yes("Is the channel phone-verified (youtube.com/verify)?  If not: no custom thumbnail",
                   "y" if prefs.get("verified") else "n")
    advanced = yes("Does the channel have ADVANCED features (Studio > Settings > Channel > Feature eligibility)?"
                   "  If not: no web links in the description, no pinned comment", "y" if prefs.get("advanced") else "n")
    meta = build_description(ep, f["dir"], advanced)
    print(f"\n  TITLE : {meta['title']}\n  TAGS  : {', '.join(meta['tags'])}\n  ------ DESCRIPTION ({len(meta['desc'])} chars) ------")
    print("  " + meta["desc"].replace("\n", "\n  "))
    print("  ------------------------------------------")
    for name, p in (("video", f["video"]), ("thumbnail", f["thumb"]), ("Urdu subtitles", f["ur"]), ("English subtitles", f["en"])):
        print(f"  [{'OK' if p and Path(p).exists() else 'MISSING'}] {name}: {Path(p).name if p else '-'}")
    if not f["video"]: sys.exit("  No video file.")
    v = ask("Visibility:  1 = PUBLIC now   2 = SCHEDULE   3 = PRIVATE   4 = UNLISTED", prefs.get("vis", "1"))
    mode = {"1": "public", "2": "schedule", "3": "private", "4": "unlisted"}.get(v, "public")
    when = None
    if mode == "schedule":
        st = Y.load_settings()
        dflt = dt.datetime.combine(dt.date.today() + dt.timedelta(days=1), dt.datetime.strptime(st["long_time"], "%H:%M").time())
        when = Y.parse_when(ask("Date and time (YYYY-MM-DD HH:MM, minutes 00/15/30/45)", dflt.strftime("%Y-%m-%d %H:%M")))
    pinned = Y.parse_upload(f["dir"], ep)["pinned"]
    do_comment = bool(pinned) and mode != "private" and yes("Post the comment from upload.txt" + (" and pin it" if advanced else "") + "?")
    PREFS.write_text(json.dumps({"verified": verified, "advanced": advanced, "vis": v}), encoding="utf-8")
    print(f"\n  READY: {ep} -> {mode.upper()}{' ' + when.strftime('%Y-%m-%d %H:%M') if when else ''}")
    if ask("Type YES to upload and publish (anything else stops)", "").upper() != "YES":
        say("Stopped. Nothing was uploaded."); return

    problems = []
    def warn(m): problems.append(m); say("(!) could not set " + m.split(":")[0] + " - do it by hand in Studio")
    start_chrome()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        br = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        ctx = br.contexts[0]; page = ctx.new_page(); page.set_default_timeout(30000)
        page.on("dialog", lambda d: d.accept())
        page.goto("https://studio.youtube.com", wait_until="domcontentloaded"); time.sleep(5)
        while "accounts.google" in page.url or "ServiceLogin" in page.url or "studio.youtube.com" not in page.url:
            input("  Sign in to Google (Sensor-5 channel) in the new Chrome window, then press ENTER here ...")
            page.goto("https://studio.youtube.com", wait_until="domcontentloaded"); time.sleep(5)
        rec_f = f["dir"] / "published.json"
        say("uploading " + f["video"].name + " ...")
        page.goto(Y.UPLOAD_URL, wait_until="domcontentloaded"); time.sleep(5)
        Y.attach_file(page, "input[type=file]", f["video"])
        page.wait_for_selector("#textbox", timeout=180000); time.sleep(4)
        vid = None
        try: vid = Y.get_video_id(page)
        except Exception: pass
        rec = {"ep": ep, "video": vid, "status": "uploading (private draft)", "at": dt.datetime.now().isoformat(timespec="minutes")}
        rec_f.write_text(json.dumps(rec, indent=1), encoding="utf-8")        # from here on it is NEVER uploaded again
        try:
            fill_details(page, meta, f, ep, verified, warn)
            Y.wait_dialog_ready(page)
            vid = vid or Y.get_video_id(page)
            set_visibility(page, mode, when, warn)
            vid = vid or Y.get_video_id(page)
            close_popups(page)
            rec.update(video=vid, status=mode, when=when.isoformat() if when else None)
            rec_f.write_text(json.dumps(rec, indent=1), encoding="utf-8")
            say(f"VIDEO {mode.upper()}: https://youtu.be/{vid}")
        except Exception:
            traceback.print_exc(); warn("visibility: the video is a PRIVATE draft - open Studio > Content > Edit draft")
        if vid:
            for label, key in (("Urdu", "ur"), ("English", "en")):
                if f[key].exists():
                    try: add_subtitles(page, vid, label, f[key], warn)
                    except Exception as e: warn(f"{label} subtitles: {str(e)[:150]}")
            if do_comment:
                try: post_comment(page, vid, pinned, advanced, warn)
                except Exception as e: warn(f"comment: {str(e)[:150]}")
        page.close()
    print("\n  ==================  DONE  ==================")
    if vid: say(f"Video: https://youtu.be/{vid}")
    if problems:
        say("Please do these by hand in YouTube Studio:")
        for m in problems: say("  - " + m)
    else:
        say("Everything was set.")


if __name__ == "__main__":
    try: main()
    except KeyboardInterrupt: print("\n  Stopped.")
