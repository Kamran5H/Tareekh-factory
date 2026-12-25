"""EXPLANATION STUDIO - one window for the whole job (opened by "0 START - Explanation Studio.bat").

Four big buttons: RECORD -> FLOW PICTURES -> MAKE VIDEO -> PUBLISH. The next one to press is yellow.
It only opens the tools that already exist (recorder, Flow helper, Colab, publish) and never publishes anything by itself.
"""
import subprocess
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, simpledialog, ttk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel
import paths
import steps

TOP = HERE.parent.parent
FLOW_URL = "https://labs.google/fx/tools/flow"
AI_URL = "https://chatgpt.com/"
BG, PANEL, GOLD, TEXT, DIM, GREEN = "#14110d", "#2c241a", "#e8c15a", "#f3e6c8", "#a8997a", "#6fbf73"
ORDER = ["record", "flow", "video", "publish"]


def bat(prefix, *args):
    """Starts a top-level bat ("1 RECORD") in its own black window."""
    f = next(TOP.glob(prefix + "*.bat"))
    subprocess.Popen(f'cmd /c ""{f}" {" ".join(args)}"', creationflags=subprocess.CREATE_NEW_CONSOLE)


def colab_url():
    """The notebook's own page (Google Drive for desktop keeps the file's id next to the file); else a Drive search."""
    f = next(TOP.glob("2 and 3 - COLAB*.ipynb"), None)
    try:
        with open(str(f) + ":user.drive.id", encoding="utf-8") as h: i = h.read().strip()
        if i and not i.startswith("local"): return f"https://colab.research.google.com/drive/{i}#scrollTo=render"
    except OSError: pass
    return "https://drive.google.com/drive/search?q=COLAB%20transcribe%20and%20render"


def lines(s):
    """The small text under each button."""
    left = s["to_record"]
    rec = ("Done" if not left else f"{s['scenes'] - len(left)} of {s['scenes']} scenes recorded. Read each scene exactly as it is written.")
    if s["shorts"]: rec += f"   Shorts: {s['shorts_done']} of {s['shorts']}"
    miss = s["flow_missing"]
    flow = ("No prompts for this video yet - press 'Ask AI for Flow prompts' below." if not s["prompts"] else "Done" if not miss
            else f"{s['prompts'] - len(miss)} of {s['prompts']} saved. In Flow: click the box, F9, Generate. Then download each one.")
    video = ("Done" if s["video"] else "Colab opens: press the ▶ of box 3. Nothing to type.")
    pub = ("Done - it is on YouTube" if s["published"] else "Look at the video first. It asks you to type YES before it uploads.")
    return {"record": rec, "flow": flow, "video": video, "publish": pub}


class Studio(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{channel.NAME} - Studio"); self.configure(bg=BG); self.resizable(False, False)
        head = tk.Frame(self, bg=BG); head.pack(fill="x", padx=24, pady=(18, 4))
        tk.Label(head, text="Video", bg=BG, fg=DIM, font=("Segoe UI", 12)).pack(side="left")
        self.box = ttk.Combobox(head, state="readonly", font=("Segoe UI", 12), width=60); self.box.pack(side="left", padx=10, fill="x", expand=True)
        self.box.bind("<<ComboboxSelected>>", lambda e: self.choose())
        self.now = tk.Label(self, bg=BG, fg=GOLD, font=("Segoe UI", 14, "bold"), wraplength=700, justify="left"); self.now.pack(anchor="w", padx=24, pady=8)
        self.btn, self.info = {}, {}
        for key, name, cmd in (("record", "1   RECORD", self.record), ("flow", "2   FLOW PICTURES", self.flow),
                               ("video", "3   MAKE VIDEO", self.video), ("publish", "4   PUBLISH", self.publish)):
            self.btn[key] = tk.Button(self, text=name, command=cmd, font=("Segoe UI", 15, "bold"), bd=0, pady=4, anchor="w", padx=20, cursor="hand2")
            self.btn[key].pack(fill="x", padx=24, pady=(6, 0))
            self.info[key] = tk.Label(self, bg=BG, fg=DIM, font=("Segoe UI", 11), wraplength=690, justify="left"); self.info[key].pack(anchor="w", padx=28)
        for title, items in (("Next video (ChatGPT or Gemini writes it)", (("New script", self.new), ("Save AI answer", self.save), ("Ask AI for Flow prompts", self.ask_prompts))),
                             ("Extra", (("Open finished video", self.folder), ("Drop a wrong picture", self.drop), ("Check the script", self.check)))):
            tk.Label(self, text=title, bg=BG, fg=DIM, font=("Segoe UI", 11)).pack(anchor="w", padx=24, pady=(14, 2))
            row = tk.Frame(self, bg=BG); row.pack(fill="x", padx=20)
            for t, c in items:
                tk.Button(row, text=t, command=c, font=("Segoe UI", 11), bg=PANEL, fg=TEXT, bd=0, padx=14, pady=6, cursor="hand2").pack(side="left", padx=4)
        self.ep = None; self.s = None; self.eps = None; self.refresh(True)

    def report_callback_exception(self, kind, value, tb):
        messagebox.showerror("Studio", f"Something went wrong:\n{value}")

    def refresh(self, first=False):
        """Looks at the files every 4 seconds, so the buttons are always right."""
        try:
            eps = steps.episodes()
            if eps != self.eps:
                al = [steps.status(e) for e in eps]; self.eps = eps
                self.box["values"] = [f"{x['num']}  -  {x['title']}" for x in al]
                todo = [x["ep"] for x in al if not x["published"]]
                self.ep = (todo or eps or [None])[0]
                if self.ep: self.box.current(eps.index(self.ep))
            self.draw()
        except Exception as e: self.now.config(text=f"Could not read the files (is Google Drive running?): {e}")
        self.after(4000, self.refresh)

    def choose(self):
        self.ep = self.eps[self.box.current()]; self.draw()

    def draw(self):
        if not self.ep: self.now.config(text="No video yet. Press  New script."); return
        s = self.s = steps.status(self.ep); step = "flow" if s["step"] == "prompts" else s["step"]
        self.now.config(text="This video is finished. Press  New script  for the next one." if step == "done" else "Press the yellow button.")
        for k, t in lines(s).items():
            self.info[k].config(text=t, fg=GREEN if t.startswith("Done") else DIM)
            on = k == step
            self.btn[k].config(bg=GOLD if on else PANEL, fg="#1b150c" if on else TEXT, activebackground=GOLD)

    def need(self):
        if not self.s: messagebox.showinfo("Studio", "There is no video yet."); return False
        return True

    def record(self):
        if self.need(): bat("1 RECORD")

    def flow(self):
        if not self.need(): return
        if not self.s["prompts"]: messagebox.showinfo("Flow", "This video has no Flow prompts yet.\nPress  Ask AI for Flow prompts."); return
        webbrowser.open(FLOW_URL); bat("3 FLOW HELPER", str(self.s["num"]))

    def video(self):
        if not self.need(): return
        if self.s["to_record"]:
            messagebox.showinfo("Make video", "Record these scenes first: " + ", ".join(map(str, self.s["to_record"]))); return
        if self.s["flow_missing"] and not messagebox.askyesno("Make video", f"{len(self.s['flow_missing'])} Flow pictures are still missing.\n"
                                                              "The video can be made without them, but it will look weaker.\n\nMake it now?"): return
        messagebox.showinfo("Make video", "Is Google Drive finished uploading? (Drive icon near the clock)\n\n"
                            "Then in Colab press the ▶ of box 3 and wait until it says DONE.")
        webbrowser.open(colab_url())

    def publish(self):
        if not self.need(): return
        if not self.s["video"]: messagebox.showinfo("Publish", "The video is not made yet."); return
        bat("5 PUBLISH")

    def folder(self):
        if not self.need(): return
        d = paths.READY / self.ep
        subprocess.Popen(["explorer", str(d if d.exists() else paths.READY)])

    def tool(self, *args, then=None):
        """Runs ai_help / the checker in the background and shows its messages in a window."""
        self.config(cursor="watch")

        def work():
            r = subprocess.run([sys.executable.replace("pythonw", "python"), *args], cwd=HERE.parent, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", creationflags=subprocess.CREATE_NO_WINDOW, env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
            self.after(0, lambda: self.show((r.stdout + r.stderr).strip(), r.returncode, then))
        threading.Thread(target=work, daemon=True).start()

    def show(self, text, code, then):
        self.config(cursor=""); self.eps = None
        w = tk.Toplevel(self, bg=BG); w.title("Result"); w.geometry("760x360")
        b = tk.Text(w, bg=PANEL, fg=TEXT, font=("Segoe UI", 11), wrap="word", bd=0, padx=12, pady=12); b.pack(fill="both", expand=True); b.insert("1.0", text or "Done."); b.config(state="disabled")
        if code == 0 and then: then()

    def new(self):
        t = simpledialog.askstring("New script", "Topic of the next video?\n(leave empty: the AI chooses)", parent=self)
        if t is None: return
        self.tool("factory/ai_help.py", "script", t.strip(), then=lambda: webbrowser.open(AI_URL))

    def save(self):
        self.tool("factory/ai_help.py", "save", str(self.s["num"]) if self.s else "")

    def ask_prompts(self):
        if self.need(): self.tool("factory/ai_help.py", "prompts", str(self.s["num"]), then=lambda: webbrowser.open(AI_URL))

    def check(self):
        if self.need(): self.tool("factory/validate_episodes.py", str(self.s["num"]))

    def drop(self):
        if not self.need(): return
        f = HERE.parent / "images" / self.ep / "PICTURES_CHECK.jpg"
        if f.exists(): webbrowser.open(f.as_uri())
        t = simpledialog.askstring("Drop a wrong picture", "Name of the wrong picture (example 05b).\nMake the video again afterwards.", parent=self)
        if t: self.tool("factory/ai_help.py", "drop", str(self.s["num"]), t)


if __name__ == "__main__":
    Studio().mainloop()
