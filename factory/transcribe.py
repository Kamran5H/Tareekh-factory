"""Listen to YOUR recorded voice (faster-whisper, on this computer) so the subtitles show what you REALLY said.

For every scene recorded in your own voice:
  1. Whisper writes down the Urdu words it hears, with the time of every word.
  2. These words are matched with the script:
       - words you read from the script      -> the script's spelling is used (names stay correct)
       - words you ADDED yourself             -> Whisper's words are added to the subtitle
       - script words you did NOT say         -> left out of the subtitle
  3. Every sentence gets its real start time, so the pictures change exactly when you start that sentence.
  4. English: the script's English line; where you added a lot (4 or more words) in a sentence,
     Whisper translates that part of your voice into English.
The result is saved next to your recordings (recordings\\tkNNN\\_text\\NN.json), so a second render is quick.
Settings:  TK_TRANSCRIBE=0 (off, old way)   TK_WHISPER=large-v3-turbo (default) / medium / small
"""
import difflib
import json
import os
import re
import zlib
from pathlib import Path

import numpy as np

MODEL_NAME = os.environ.get("TK_WHISPER", "large-v3-turbo")
TRANSLATE_MODEL = os.environ.get("TK_WHISPER_EN", "medium")   # turbo cannot translate; medium is used only where you added a lot
ON = os.environ.get("TK_TRANSCRIBE", "1") != "0"
VERSION = 2
_M = {}
_CPU_ONLY = [os.environ.get("TK_WHISPER_CPU") == "1"]   # set to True after the GPU failed once


def _model(name):
    if name in _M: return _M[name]
    import v2
    if v2._need("faster_whisper", "faster-whisper") is None:
        raise RuntimeError("faster-whisper could not be installed")
    from faster_whisper import WhisperModel
    print(f"  loading the speech model '{name}' (first time: downloads about 1.5 GB, please wait) ...", flush=True)
    dev, ct = "cpu", "int8"
    try:
        import ctranslate2
        if not _CPU_ONLY[0] and ctranslate2.get_cuda_device_count() > 0: dev, ct = "cuda", "float16"   # Colab GPU: about 10x faster
    except Exception: pass
    print(f"    (speech model on {dev.upper()})", flush=True)
    try:
        m = WhisperModel(name, device=dev, compute_type=ct)
    except Exception as e:                                       # Hugging Face blocked or slow: try the mirror
        print(f"    (download failed: {e}; trying the mirror ...)", flush=True)
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
        m = WhisperModel(name, device=dev, compute_type=ct)
    _M[name] = m
    return m


_PUNCT = re.compile(r"[،؛؟۔.,!?:;\"'()\[\]{}«»\-–—…]")
_MAP = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "ه": "ہ", "ة": "ہ", "ۀ": "ہ", "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا",
                      "ً": None, "ٌ": None, "ٍ": None, "َ": None, "ُ": None, "ِ": None,
                      "ّ": None, "ْ": None, "ٰ": None, "ٔ": None, "‌": None, "‍": None})


def norm(w):
    return _PUNCT.sub("", w).translate(_MAP).strip()


def split_sentences(text):
    return [s.strip() for s in re.findall(r"[^۔؟!?]+[۔؟!?]?", text or "") if s.strip()]


def _to16k(a48):
    a = np.asarray(a48, np.float32)
    try:
        from scipy.signal import resample_poly
        return resample_poly(a, 1, 3).astype(np.float32)
    except Exception:
        n = len(a) // 3
        return a[:n * 3].reshape(n, 3).mean(axis=1).astype(np.float32)


def hear(a48, prompt=""):
    """[(word, start, end)] from 48 kHz mono audio."""
    for attempt in (1, 2):
        m = _model(MODEL_NAME)
        try:
            segs, _info = m.transcribe(_to16k(a48), language="ur", task="transcribe", word_timestamps=True, beam_size=5,
                                       vad_filter=False, condition_on_previous_text=False,
                                       initial_prompt=(prompt or "")[:500] or None)
            out = []
            for s in segs:
                for w in (s.words or []):
                    t = (w.word or "").strip()
                    if t: out.append((t, float(w.start), float(w.end)))
            return out
        except Exception as e:
            if attempt == 1 and not _CPU_ONLY[0]:     # GPU library problem (cuDNN / cuBLAS on Colab): carry on with the processor
                print(f"    (GPU speech model failed: {str(e)[:160]} - switching to the processor, slower but it works)", flush=True)
                _CPU_ONLY[0] = True; _M.clear(); continue
            raise


def translate(a48, t0, t1):
    m = _model(TRANSLATE_MODEL)
    a = _to16k(a48)[int(max(t0, 0) * 16000):int(t1 * 16000)]
    if len(a) < 8000: return ""
    segs, _ = m.transcribe(a, language="ur", task="translate", beam_size=5, vad_filter=False)
    return " ".join((s.text or "").strip() for s in segs).strip()


def align(sc, heard):
    """Match the words heard with the script. Returns tokens [(text, t0, t1, sentence_no, added)]."""
    sents = split_sentences(sc.get("narration_ur", ""))
    stoks = [(w, j) for j, s in enumerate(sents) for w in s.split()]
    sn = [norm(w) for w, _ in stoks]; hn = [norm(w) for w, _, _ in heard]
    sm = difflib.SequenceMatcher(None, sn, hn, autojunk=False)
    toks = []; last_j = 0
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                w, j = stoks[i1 + k]; _, a, b = heard[j1 + k]; toks.append([w, a, b, j, False]); last_j = j
        elif op == "replace":
            if (j2 - j1) > (i2 - i1) + 2:                          # you said a longer phrase of your own here
                jj = stoks[i1][1]
                for k in range(j1, j2): w, a, b = heard[k]; toks.append([w, a, b, jj, True])
                last_j = jj
            else:                                                  # Whisper misheard a script word: keep the script spelling
                a0, b0 = heard[j1][1], heard[j2 - 1][2]; n = i2 - i1
                for k in range(n):
                    w, j = stoks[i1 + k]
                    toks.append([w, a0 + (b0 - a0) * k / n, a0 + (b0 - a0) * (k + 1) / n, j, False]); last_j = j
        elif op == "insert":                                       # words you added
            nxt = stoks[i1][1] if i1 < len(stoks) else last_j
            jj = last_j if toks and toks[-1][3] == last_j and heard[j1][1] - toks[-1][2] < 0.6 else nxt
            for k in range(j1, j2): w, a, b = heard[k]; toks.append([w, a, b, jj, True])
        # "delete": script words you did not say -> left out
    toks.sort(key=lambda t: t[1])
    return toks, len(sents)


def scene_text(ep, i, sc, a48, rec_file, cache_dir):
    """Cached result for one scene: {"tokens": [...], "n": sentences, "en": {sentence: english}} or None."""
    if not ON or not rec_file or not Path(rec_file).exists(): return None
    cache_dir = Path(cache_dir); cache_dir.mkdir(parents=True, exist_ok=True)
    cf = cache_dir / f"{i:02d}.json"
    st = Path(rec_file).stat(); stamp = f"{VERSION}|{st.st_size}|{int(st.st_mtime)}|{len(a48)}|{zlib.crc32(sc.get('narration_ur', '').encode('utf-8'))}"
    if cf.exists() and os.environ.get("TK_RELISTEN") != "1":      # TK_RELISTEN=1: listen again even if a result is saved
        try:
            d = json.loads(cf.read_text(encoding="utf-8"))
            if d.get("stamp") == stamp: return d
        except Exception: pass
    print(f"    listening to scene {i} ...", flush=True)
    heard = hear(a48, sc.get("narration_ur", ""))
    if not heard: return None
    toks, n = align(sc, heard)
    en_list = sc.get("subtitle_en") or []
    en = {}
    for j in range(n):
        mine = [t for t in toks if t[3] == j]
        added = sum(1 for t in mine if t[4])
        if mine and added >= 4 and not sc.get("spoken_en"):        # Claude's exact English (spoken_en) makes this unnecessary
            try:
                tr = translate(a48, mine[0][1] - 0.1, mine[-1][2] + 0.1)
                if tr: en[str(j)] = tr
            except Exception as e: print(f"    (translation skipped: {e})")
    d = {"stamp": stamp, "tokens": toks, "n": n, "en": en, "heard": " ".join(w for w, _, _ in heard)}
    cf.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return d


def sentence_starts(d, total):
    """Real start time of every script sentence (a sentence you skipped gets the time where it would have been)."""
    n = d["n"]; starts = [None] * n
    for w, a, b, j, _ in d["tokens"]:
        if 0 <= j < n and (starts[j] is None or a < starts[j]): starts[j] = a
    prev = 0.0
    for j in range(n):
        if starts[j] is None: starts[j] = prev
        prev = starts[j]
    return [max(0.0, min(s, total)) for s in starts]


def _chunks(words, maxw=9):
    """Cut a sentence into subtitle pieces: after a comma when possible, else every ~maxw words."""
    out, cur = [], []
    for t in words:
        cur.append(t)
        if (len(cur) >= 4 and t[0].endswith("،")) or len(cur) >= maxw: out.append(cur); cur = []
    if cur:
        if out and len(cur) < 3 and len(out[-1]) + len(cur) <= maxw + 2: out[-1] += cur
        else: out.append(cur)
    return out


def _chunk_words_text(sent, maxw=9):
    """Cut an Urdu sentence (plain text) into subtitle pieces: after a comma when possible, else every ~maxw words."""
    words = sent.split(); out, cur = [], []
    for w in words:
        cur.append(w)
        if (len(cur) >= 4 and w.endswith("،")) or len(cur) >= maxw: out.append(" ".join(cur)); cur = []
    if cur:
        if out and len(cur) < 3 and len(out[-1].split()) + len(cur) <= maxw + 2: out[-1] += " " + " ".join(cur)
        else: out.append(" ".join(cur))
    return out


def sentence_text(d, j):
    """What was really said in sentence j (script spelling where it matched, heard words where added)."""
    return " ".join(t[0] for t in d["tokens"] if t[3] == j)


def _chunk_chars(sent, limit=84):
    out, cur = [], ""
    for w in sent.split():
        if cur and len(cur) + 1 + len(w) > limit: out.append(cur); cur = w
        else: cur = (cur + " " + w).strip()
    if cur: out.append(cur)
    return out


def cues(d, sc, total):
    """([(start, end, urdu, "")], [(start, end, "", english)]) timed on the words you really said."""
    toks = d["tokens"]; n = d["n"]
    if not toks: return [], []
    en_list = sc.get("subtitle_en") or []
    sp_ur = sc.get("spoken_ur") or []                              # checked by Claude after listening: exact Urdu per sentence
    sp_en = sc.get("spoken_en") or []                              # exact English of what was really said, per sentence
    rec_size = (str(d.get("stamp", "")).split("|") + ["", ""])[1]  # size of the .wav: changes when the scene is recorded again
    if sc.get("spoken_for") and str(sc["spoken_for"]) != rec_size:  # written for an older recording of this scene: ignore
        print("    (scene recorded again: Claude's exact subtitles are old - using the automatic ones. Tell Claude: transcribed)")
        sp_ur, sp_en = [], []
    ur_cues, en_cues = [], []
    for j in range(n):
        mine = [t for t in toks if t[3] == j]
        if not mine: continue
        fixed = sp_ur[j].strip() if j < len(sp_ur) and isinstance(sp_ur[j], str) else ""
        if fixed:                                                  # exact Urdu text, spread over the real time of that sentence
            a, b = mine[0][1], mine[-1][2] + 0.25
            parts = _chunk_words_text(fixed); tot = sum(len(p) for p in parts) or 1; t = a
            for p in parts:
                dd = (b - a) * len(p) / tot; ur_cues.append([t, t + dd, p, ""]); t += dd
        else:
            for ch in _chunks(mine):
                a = ch[0][1]; b = ch[-1][2] + 0.25
                ur_cues.append([a, b, " ".join(t[0] for t in ch), ""])
        e = (sp_en[j].strip() if j < len(sp_en) and isinstance(sp_en[j], str) else "")             or d.get("en", {}).get(str(j)) or (en_list[j] if j < len(en_list) else "")
        if e:
            a, b = mine[0][1], mine[-1][2] + 0.25
            parts = _chunk_chars(e); tot = sum(len(p) for p in parts) or 1; t = a
            for p in parts:
                dd = (b - a) * len(p) / tot; en_cues.append([t, t + dd, "", p]); t += dd
    for lst in (ur_cues, en_cues):                                 # no overlaps, never past the end of the voice
        lst.sort(key=lambda c: c[0])
        for k in range(len(lst)):
            nxt = lst[k + 1][0] if k + 1 < len(lst) else total
            lst[k][1] = max(lst[k][0] + 0.4, min(lst[k][1], nxt - 0.02, total))
    return [tuple(c) for c in ur_cues], [tuple(c) for c in en_cues]
