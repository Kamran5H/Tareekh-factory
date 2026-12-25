"""RE-RECORD THESE LINES: finds the lines Kamran should read again, by comparing what he SAID with the script.

    python factory/rerecord.py 2        (after TRANSCRIBE; reads transcript.json)

Three kinds of slip (all seen in ev001):
  * a stage word he read aloud (music, pause)
  * an extra "یعنی / یعنی کہ ..." explanation he added
  * stray added words that break the sentence: a repeated word, words after the end of the sentence, a full stop in the
    middle, or a foreign word dropped into the middle
Small natural words he adds (زیادہ، بھی، ضرور ...) are fine and are not listed.
"""
import difflib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import channel  # noqa: E402
import paths  # noqa: E402
from transcribe import norm  # noqa: E402

HEAD = "RE-RECORD THESE LINES"
END = re.compile(r"[۔؟!?.]$")
YANI = norm("یعنی")
SMALL = {norm(w) for w in """زیادہ بہت بھی تو ہی اور آگے ضرور پھر اب یہ وہ ایک ہے ہیں تھا تھی تھے کہ کا کی کے کو سے نے میں پر تک جو
    اس ان ہم اپنے اپنی اپنا کوئی کچھ سب بالکل صرف مگر لیکن یا نہ نہیں ہو گیا گئی گئے رہا رہی رہے والا والی والے جی دو""".split()}


def _added_runs(said, script):
    """[(words he added, the word before, is it after the script's last word, the word after)]"""
    a = [w for w in script.split() if norm(w)]; b = [w for w in said.split() if norm(w)]
    out = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [norm(w) for w in a], [norm(w) for w in b], autojunk=False).get_opcodes():
        if op in ("insert", "replace") and j2 - j1 > i2 - i1:
            out.append((b[j1:j2], b[j1 - 1] if j1 else "", i2 == len(a), b[j2] if j2 < len(b) else ""))
    return out


def problems(said, script):
    """The reasons (plain English) why this line should be read again; [] = fine."""
    from validate_episodes import stage_words
    why = []
    extra = stage_words(said)
    for w in stage_words(script):
        if w in extra: extra.remove(w)                       # the script itself has this word (it belongs to the story)
    if extra: why.append("you read a stage word aloud: " + "، ".join(w.strip("۔،") for w in extra))
    n_said, n_script = ([norm(w) for w in t.split()].count(YANI) for t in (said, script))
    if n_said > n_script: why.append("you added a \"یعنی\" explanation - say only one of the two words")
    if why: return why
    if sorted(norm(w) for w in said.split()) == sorted(norm(w) for w in script.split()): return []     # only the word order changed
    for run, before, at_end, after in _added_runs(said, script):
        words = [norm(w) for w in run]; text = " ".join(run)
        if all(w in SMALL for w in words) and not any(END.search(w) for w in run[:-1]) and not (at_end and END.search(before) and len(run) > 1):
            continue
        if words[0] == norm(before) or words[-1] == norm(after):
            why.append(f"a word is said twice: {text}")
        elif at_end and END.search(before): why.append(f"extra words after the end of the sentence: {text}")
        elif not at_end and END.search(run[-1]): why.append(f"stray words cut the sentence in two: {text}")
        elif len(run) <= 3 and not at_end: why.append(f"a stray word in the middle of the sentence: {text}")
    return why


def find(items):
    """items = the "sentences" of transcript.json -> [(scene, sentence, start, said, script, [reasons])]"""
    out = []
    for x in items:
        if not x.get("said") or not x.get("script"): continue
        why = problems(x["said"], x["script"])
        if why: out.append((x["scene"], x["sentence"], x.get("start", 0), x["said"], x["script"], why))
    return out


def lines(items):
    """The list as text lines, to put at the top of TRANSCRIPT.txt / the AI HELP check."""
    bad = find(items)
    if not bad: return [f"{HEAD}: none - good reading.", ""]
    out = [f"{HEAD}  ({len(bad)} lines, in scene " + ", ".join(str(s) for s in sorted({b[0] for b in bad})) + ")", "-" * 60]
    for s, j, t, said, script, why in bad:
        out += [f"{s:02d}.{j} [{int(round(t)) // 60}:{int(round(t)) % 60:02d}]  " + "; ".join(why),
                f"      you said : {said}", f"      read this: {script}"]
    out += ["How: open 1 RECORD.bat, record these scenes again, then run TRANSCRIBE again.",
            "(The computer can mishear a word: listen to the line first if you are not sure.)", ""]
    return out


def print_for(ep):
    f = paths.FLOW / ep / "transcript.json"
    if not f.exists(): return
    print("\n" + "\n".join("  " + x for x in lines(json.loads(f.read_text(encoding="utf-8"))["sentences"])))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ep = channel.ep(next((a for a in sys.argv[1:] if re.search(r"\d", a)), "1"))
    if not (paths.FLOW / ep / "transcript.json").exists(): sys.exit(f"  {ep}: run TRANSCRIBE first.")
    print_for(ep)
