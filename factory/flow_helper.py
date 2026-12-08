"""FLOW HELPER - paste the Flow prompts with one key and file the downloads by themselves.

    python factory\\flow_helper.py 1        (or ev001)

While this window is open (Windows only):
  F9  = paste the NEXT prompt into the box you clicked in Google Flow (all pictures first, then all videos)
  F8  = paste the same prompt again          F7 = go back one prompt
Every picture / video you download from Flow (into your Downloads folder) is moved by itself into
  Flow pictures and videos\\evNNN\\  as  01.jpg, 02.mp4 ...  (pictures fill the IMAGE numbers, videos the VIDEO numbers,
  in prompt order; if Flow puts the prompt words in the file name, the matching number is used).
Keys in THIS window:  U = undo the last saved file (back to Downloads)   Q = quit
It stops by itself when every number has its file.
"""
import ctypes
import ctypes.wintypes as wt
import json
import msvcrt
import os
import re
import shutil
import sys
import threading
import time
import winsound
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel
import paths

VID_EXT = (".mp4", ".mov", ".webm", ".mkv")
IMG_EXT = (".jpg", ".jpeg", ".png", ".webp")
HEAD = re.compile(r"^===\s*(\d+)\s*\|\s*(IMAGE|VIDEO)\s*\|[^\n]*$", re.I | re.M)

user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
for f, res, args in [
        (kernel32.GlobalAlloc, wt.HGLOBAL, [wt.UINT, ctypes.c_size_t]),
        (kernel32.GlobalLock, wt.LPVOID, [wt.HGLOBAL]),
        (kernel32.GlobalUnlock, wt.BOOL, [wt.HGLOBAL]),
        (user32.OpenClipboard, wt.BOOL, [wt.HWND]),
        (user32.SetClipboardData, wt.HANDLE, [wt.UINT, wt.HANDLE]),
        (user32.RegisterHotKey, wt.BOOL, [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]),
        (user32.GetMessageW, wt.BOOL, [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]),
        (user32.PostThreadMessageW, wt.BOOL, [wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM])]:
    f.restype, f.argtypes = res, args
LOCK = threading.Lock()


def say(msg):
    with LOCK: print(msg, flush=True)


def read_prompts(ep):
    f = paths.FLOW / ep / "PROMPTS.txt"
    if not f.exists(): return []
    txt = f.read_text(encoding="utf-8"); hs = list(HEAD.finditer(txt)); out = []
    for k, m in enumerate(hs):
        body = txt[m.end():hs[k + 1].start() if k + 1 < len(hs) else len(txt)].strip()
        out.append({"n": int(m.group(1)), "kind": m.group(2).upper(), "text": " ".join(body.split())})
    return sorted(out, key=lambda p: p["n"])


def downloads_dir():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
            v = winreg.QueryValueEx(k, "{374DE290-123F-4565-9164-39C4925E467B}")[0]
            p = Path(os.path.expandvars(v))
            if p.is_dir(): return p
    except Exception: pass
    return Path.home() / "Downloads"


def set_clipboard(text):
    data = (text + "\0").encode("utf-16-le")
    for _ in range(10):
        if user32.OpenClipboard(None): break
        time.sleep(0.05)
    else: return False
    try:
        user32.EmptyClipboard()
        h = kernel32.GlobalAlloc(0x0042, len(data))               # GMEM_MOVEABLE | GMEM_ZEROINIT
        p = kernel32.GlobalLock(h); ctypes.memmove(p, data, len(data)); kernel32.GlobalUnlock(h)
        user32.SetClipboardData(13, h)                            # CF_UNICODETEXT
        return True
    finally: user32.CloseClipboard()


def press_ctrl_v():
    VK_CONTROL, VK_V, UP = 0x11, 0x56, 0x0002
    for vk in (0x75, 0x76, 0x77, 0x78):                          # make sure F6-F9 are released first
        user32.keybd_event(vk, 0, UP, 0)
    time.sleep(0.05)
    user32.keybd_event(VK_CONTROL, 0, 0, 0); user32.keybd_event(VK_V, 0, 0, 0)
    user32.keybd_event(VK_V, 0, UP, 0); user32.keybd_event(VK_CONTROL, 0, UP, 0)


def existing(folder, n):
    for ext in IMG_EXT + VID_EXT:
        if (folder / f"{n:02d}{ext}").exists(): return folder / f"{n:02d}{ext}"
    return None


def words(s):
    return [w for w in re.findall(r"[a-z]+", s.lower()) if len(w) > 2]


class Helper:
    def __init__(self, ep, prompts):
        self.ep, self.prompts = ep, prompts
        self.folder = paths.FLOW / ep; self.folder.mkdir(parents=True, exist_ok=True)
        todo = [p for p in prompts if not existing(self.folder, p["n"])]
        self.queue = [p for p in todo if p["kind"] == "IMAGE"] + [p for p in todo if p["kind"] == "VIDEO"]
        self.pos = -1; self.switch_told = False
        self.undo = []; self.done = threading.Event()
        self.dl = downloads_dir()
        self.seen = {f.name for f in self.dl.iterdir()} if self.dl.is_dir() else set()

    # ---------- pasting ----------
    def paste(self, step):
        if not self.queue: say("  Nothing left to paste - every prompt already has its file."); return
        new = max(0, min(len(self.queue) - 1, self.pos + step)) if self.pos >= 0 or step > 0 else 0
        if step > 0 and self.pos == len(self.queue) - 1:
            say("  That was the LAST prompt. Now download the results from Flow (they are filed by themselves).")
            winsound.Beep(660, 150); return
        p = self.queue[new]
        if p["kind"] == "VIDEO" and not self.switch_told and (new == 0 or self.queue[new - 1]["kind"] == "IMAGE") and step > 0:
            self.switch_told = True
            say("\n  >>> All PICTURE prompts are pasted. In Google Flow switch to VIDEO now, click the prompt box, then press F9 again.")
            winsound.Beep(880, 200); winsound.Beep(880, 200); return
        self.pos = new
        if not set_clipboard(p["text"]): say("  (could not use the clipboard - press F8 to try again)"); return
        press_ctrl_v(); winsound.Beep(1000, 80)
        say(f"  pasted {p['n']:02d} {p['kind']:5s} ({self.pos + 1} of {len(self.queue)}): {p['text'][:70]}...  -> now press Generate")

    def hotkeys(self):
        self.tid = kernel32.GetCurrentThreadId()
        keys = {1: 0x78, 2: 0x77, 3: 0x76}                          # F9 next, F8 again, F7 back
        for i, vk in keys.items():
            if not user32.RegisterHotKey(None, i, 0x4000, vk):      # MOD_NOREPEAT
                say(f"  (key F{ {1: 9, 2: 8, 3: 7}[i] } is used by another program - close it and start again)")
        msg = wt.MSG()
        while not self.done.is_set() and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            if msg.message == 0x0312:                                # WM_HOTKEY
                self.paste({1: 1, 2: 0, 3: -1}[msg.wParam])

    # ---------- filing the downloads ----------
    def missing(self, kind):
        return [p for p in self.prompts if p["kind"] == kind and not existing(self.folder, p["n"])]

    def pick(self, f, kind):
        cand = self.missing(kind)
        if not cand: return None
        fw = set(words(f.stem))
        best = max(cand, key=lambda p: len(fw & set(words(p["text"])[:14])))
        if len(fw & set(words(best["text"])[:14])) >= 3: return best
        return cand[0]

    def file_one(self, f):
        ext = f.suffix.lower()
        kind = "VIDEO" if ext in VID_EXT else "IMAGE"
        p = self.pick(f, kind)
        if not p:
            say(f"  {f.name}: every {kind.lower()} number already has a file - left in Downloads"); return
        dst = self.folder / f"{p['n']:02d}{'.jpg' if ext == '.jpeg' else ext}"
        shutil.move(str(f), str(dst)); self.undo.append((dst, f))
        left = len(self.missing("IMAGE")) + len(self.missing("VIDEO"))
        say(f"  SAVED {dst.name}  <- {f.name}   ({p['text'][:50]}...)   still to download: {left}")
        winsound.Beep(1300, 60)
        if left == 0:
            say(f"\n  ✅ ALL {len(self.prompts)} FLOW FILES ARE SAVED in  Flow pictures and videos\\{self.ep}")
            say(f"  Now in Colab press  ▶ 3. RENDER  (number {int(self.ep[len(channel.PREFIX):])}).")
            winsound.Beep(880, 150); winsound.Beep(1100, 150); winsound.Beep(1320, 250)
            self.stop()

    def watch(self):
        sizes = {}
        while not self.done.is_set():
            try: names = list(self.dl.iterdir())
            except Exception: time.sleep(1); continue
            for f in names:
                if f.name in self.seen or not f.is_file() or f.suffix.lower() not in IMG_EXT + VID_EXT: continue
                try: s = f.stat().st_size
                except OSError: continue
                if s > 0 and sizes.get(f.name) == s:                  # finished: size did not change for one round
                    self.seen.add(f.name); sizes.pop(f.name, None)
                    try: self.file_one(f)
                    except Exception as ex: say(f"  {f.name}: could not move it ({ex}) - is it still open?"); self.seen.discard(f.name)
                else: sizes[f.name] = s
            time.sleep(1.5)

    def stop(self):
        self.done.set()
        try: user32.PostThreadMessageW(self.tid, 0x0012, 0, 0)   # WM_QUIT wakes the key listener
        except Exception: pass

    def keys(self):
        while not self.done.is_set():
            if msvcrt.kbhit():
                c = msvcrt.getwch().lower()
                if c == "q": self.stop()
                elif c == "u":
                    if not self.undo: say("  nothing to undo"); continue
                    dst, src = self.undo.pop(); shutil.move(str(dst), str(src)); self.seen.add(src.name)
                    say(f"  UNDONE: {dst.name} moved back to Downloads as {src.name} (download it again or drag it yourself)")
            time.sleep(0.1)


def main():
    arg = next((a for a in sys.argv[1:] if re.search(r"\d", a)), "")
    if not arg:
        have = sorted(paths.FLOW.glob(f"{channel.PREFIX}*/PROMPTS.txt"))
        dflt = have[-1].parent.name if have else ""
        arg = input(f"Video number (example 1){' - just Enter for ' + dflt if dflt else ''}: ").strip() or dflt
    if not arg: return 1
    ep = channel.ep(arg)
    prompts = read_prompts(ep)
    if not prompts:
        print(f"  No PROMPTS.txt for {ep} yet (Flow pictures and videos\\{ep}). Ask Claude for the Flow prompts first."); return 1
    h = Helper(ep, prompts)
    n_img = sum(p["kind"] == "IMAGE" for p in prompts); n_vid = len(prompts) - n_img
    print(f"\n  FLOW HELPER - {ep}: {len(prompts)} prompts ({n_img} pictures, {n_vid} videos), {len(h.queue)} still to make")
    print(f"  Downloads folder watched: {h.dl}")
    print("  ------------------------------------------------------------------")
    print("  1. In Google Flow choose IMAGE (16:9) and click the prompt box.")
    print("  2. Press F9 -> the next prompt is pasted. Press Generate. Click the box, F9 again ... (no waiting needed)")
    print("     F8 = paste the same prompt again    F7 = go back one")
    print("  3. After the pictures, it tells you to switch Flow to VIDEO, then carry on with F9.")
    print("  4. When results are ready: Download each one (pictures in prompt order, videos in prompt order).")
    print("     They are renamed and saved by themselves.   U = undo last save   Q = quit")
    print("  ------------------------------------------------------------------\n")
    if not h.queue:
        print("  Every prompt already has its file. Delete a file in the folder to make it again.")
        return 0
    threading.Thread(target=h.watch, daemon=True).start()
    threading.Thread(target=h.keys, daemon=True).start()
    h.hotkeys()
    return 0


if __name__ == "__main__":
    sys.exit(main())
