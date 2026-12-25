"""The rules of 25 Dec 2026: 7-8 minutes, one story, short title, no stage words, re-record list."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))

import flowprompts
import pace
import rerecord
import validate_episodes as ve

S = "یہ سگنل صرف ایک بار آیا اور پھر کبھی نہیں آیا دوستو۔"          # 12 words


def scene(k, sentences=8, first=None, **more):
    ur = " ".join([first or f"یہ منظر نمبر {'ا' * k} ہے۔"] + [S] * (sentences - 1))
    n = len(ve.split_sentences(ur))
    return dict({"narration_ur": ur, "subtitle_en": ["It came once."] * n, "mood": "calm", "key": {"en": "k", "ur": "ک"},
                 "shots": [{"flow": k, "at": 1}]}, **more)


def good():
    sc = [scene(k, sentences=8 if k > 1 else 7) for k in range(1, 10)]
    for k in (2, 4, 6): sc[k]["chapter"] = {"n": k, "en": "c", "ur": "ب"}
    # 9 scenes of 8 sentences are a little short: longer sentences bring the script to 7-8 minutes
    for x in sc[1:]: x["narration_ur"] = x["narration_ur"].replace("صرف ایک بار", "اس رات صرف ایک ہی بار بہت صاف")
    return {"id": "ev777", "format": 2, "title": "The Signal That Came Once: 72 Seconds in 1977", "thumb_text": "IT CALLED ONCE",
            "scenes": sc, "shorts": []}


def check(tmp_path, d):
    p = tmp_path / "ev777.json"; p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return ve.validate_episode(p)


def has(items, text): return any(text in x for x in items)


NEW = ("stage word", "opener", "s spoken", "maximum", "scripts (", "characters (aim", "too short", "too long", "(aim for")


def test_good_script_has_none_of_the_new_messages(tmp_path):
    errors, warns = check(tmp_path, good())
    assert [x for x in errors + warns if any(n in x for n in NEW)] == []


@pytest.mark.parametrize("word", ["موسیقی", "میوزک", "وقفہ", "music", "pause", "(Pause)", "موسیقی،"])
@pytest.mark.parametrize("field", ["narration_ur", "narration_say"])
def test_stage_word_is_an_error(tmp_path, word, field):
    d = good(); sc = d["scenes"][2]
    sc[field] = sc["narration_ur"].replace("سگنل", f"{word} سگنل", 1)
    errors, _ = check(tmp_path, d)
    assert has(errors, f"scene 3: stage word in {field}")


def test_stage_word_in_a_short_is_an_error(tmp_path):
    d = good(); d["shorts"] = [{"title": "x #Shorts", "scenes": [{"narration_ur": "وقفہ یہ سگنل", "image": "01a"}]}]
    assert has(check(tmp_path, d)[0], "Short 1 scene 1: stage word")


@pytest.mark.parametrize("line", ["آج ہم دیکھیں گے کہ وہ سگنل کیا تھا۔", "آج ہم آپ کو بتائیں گے کہ وہ کیا تھا۔", "آج کی اس ویڈیو میں ایک سگنل ہے۔", "اس ویڈیو میں ہم ایک سگنل کی بات کریں گے۔"])
def test_agenda_opener_is_an_error_in_scene_1_only(tmp_path, line):
    d = good(); d["scenes"][0] = scene(1, 7, first=line)
    assert has(check(tmp_path, d)[0], "opener")
    d = good(); d["scenes"][3] = scene(4, 8, first=line)
    assert not has(check(tmp_path, d)[0], "opener")


def test_long_hook_and_long_scene_are_warnings(tmp_path):
    d = good(); d["scenes"][0] = scene(1, 11)                          # about 125 words = 52 s
    d["scenes"][4] = scene(5, 17)                                      # about 197 words = 82 s
    errors, warns = check(tmp_path, d)
    assert has(warns, "scene 1: about") and has(warns, "scene 5: about")
    assert not has(errors, "s spoken") and not has(warns, "scene 2: about")


def test_more_than_five_chapters_is_a_warning(tmp_path):
    d = good(); d["scenes"][6].pop("chapter")
    for k, x in enumerate(d["scenes"][:6]): x["chapter"] = {"n": k, "en": "c", "ur": "ب"}
    assert has(check(tmp_path, d)[1], "6 chapters")
    d["scenes"][0].pop("chapter")
    assert not has(check(tmp_path, d)[1], "chapters (maximum")


def test_title_length_and_scripts_are_warnings(tmp_path):
    d = good(); d["title"] = "A" * 60
    assert not has(check(tmp_path, d)[1], "title is")
    d["title"] = "A" * 61
    assert has(check(tmp_path, d)[1], "title is 61 characters")
    d["title"] = "Signal – سگنل"
    assert not has(check(tmp_path, d)[1], "scripts (")
    d["title"] = "Signal – सिग्नल – سگنل"
    assert has(check(tmp_path, d)[1], "title is in 3 scripts")


def test_thumb_text_over_three_words_is_a_warning(tmp_path):
    d = good(); d["thumb_text"] = "IT ONLY CALLED ONCE"
    assert has(check(tmp_path, d)[1], "thumb_text has 4 words")


def test_length_limits(tmp_path):
    assert (pace.MIN_WORDS, pace.MAX_WORDS) == (884, 1156)             # 6:30 and 8:30 at his measured speed
    d = good(); d["scenes"] = d["scenes"][:4]
    assert has(check(tmp_path, d)[0], "too short")
    d = good(); d["scenes"] += [scene(k, 8) for k in range(10, 14)]
    errors, warns = check(tmp_path, d)
    assert has(errors, "too long") and has(warns, "13 scenes")


def test_finished_episode_skips_the_new_rules_but_a_new_one_does_not(tmp_path, monkeypatch):
    monkeypatch.setattr(pace, "ROOT", tmp_path)
    d = good(); d["scenes"] = d["scenes"][:2]; d["title"] = "A" * 70
    f = tmp_path / "TOPICS_DONE.txt"
    f.write_text("ev777 | Aliens | 2026-12-07\n", encoding="utf-8")
    errors, warns = check(tmp_path, d)
    assert not has(errors, "too short") and not has(warns, "title is")
    f.write_text("ev777 | Aliens | 2026-12-26\n", encoding="utf-8")    # SAVE writes the line before the check: still checked
    assert has(check(tmp_path, d)[0], "too short")
    f.write_text("ev7 | Aliens | 2026-12-07\n", encoding="utf-8")
    assert has(check(tmp_path, d)[0], "too short")


# ------------------------------------------------------------------ RE-RECORD THESE LINES
SCRIPT = "یہ سگنل خلا سے آیا تھا۔"


@pytest.mark.parametrize("said, why", [
    ("موسیقی یہ سگنل خلا سے آیا تھا۔", "stage word"),
    ("یہ سگنل یعنی کہ اشارہ خلا سے آیا تھا۔", "یعنی"),
    ("یہ سگنل سگنل خلا سے آیا تھا۔", "said twice"),
    ("یہ سگنل ریزن خلا سے آیا تھا۔", "stray word"),
    ("یہ سگنل خلا سے آیا تھا۔ چلتے ہیں آگے گھر۔", "after the end")])
def test_rerecord_finds_the_slip(said, why):
    assert why in " ".join(rerecord.problems(said, SCRIPT))


@pytest.mark.parametrize("said", [SCRIPT, "یہ سگنل بھی خلا سے آیا تھا۔", "خلا سے یہ سگنل آیا تھا۔"])
def test_rerecord_leaves_good_lines_alone(said):
    assert rerecord.problems(said, SCRIPT) == []


def test_rerecord_accepts_words_that_are_in_the_script():
    assert rerecord.problems("وہ موسیقی یعنی دھن سن رہا تھا۔", "وہ موسیقی یعنی دھن سن رہا تھا۔") == []


def test_rerecord_list_text():
    items = [{"scene": 2, "sentence": 3, "start": 75.0, "said": "موسیقی " + SCRIPT, "script": SCRIPT}]
    out = rerecord.lines(items)
    assert out[0].startswith("RE-RECORD THESE LINES") and "02.3 [1:15]" in out[2] and SCRIPT in out[4]
    assert "none" in rerecord.lines([dict(items[0], said=SCRIPT)])[0]


# ------------------------------------------------------------------ Flow prompts: any count
@pytest.mark.parametrize("count", [1, 10, 14, 30])
def test_flowprompts_accepts_any_count(tmp_path, monkeypatch, count):
    monkeypatch.setattr(flowprompts.paths, "FLOW", tmp_path); (tmp_path / "ev777").mkdir()
    (tmp_path / "ev777" / "PROMPTS.txt").write_text("\n".join(
        f"=== {n:02d} | {'VIDEO' if n % 3 == 1 else 'IMAGE'} | scene {n % 9 + 1} | sentence 2 | when you say: x\nprompt\n" for n in range(1, count + 1)), encoding="utf-8")
    d = good()
    for x in d["scenes"]: x["shots"] = []
    assert flowprompts.add_flow_shots("ev777", d) == count
    assert sorted(s["flow"] for x in d["scenes"] for s in x["shots"]) == list(range(1, count + 1))
