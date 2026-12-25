"""No still / map / card longer than 8 s; timeline.json and the retention helper; the covers."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "factory"))

import covers
import mapanim
import pacing
import qa_report
import retention
import v2
import yt_upload

FPS, XF = 30, 15


def log_of(shots, vis, clips):
    out, t = [], 0.0
    for s, v in zip(shots, vis):
        d = v / FPS; m = "map" if s.get("map") else "card_anim" if s.get("card") else "flow_video" if clips.get(s["stem"]) else "zoom"
        e = dict(scene=1, stem=s["stem"], start_s=t, dur_s=d, motion=m, hold=s.get("_hold") or s["stem"])
        if m == "flow_video": e["still_s"] = pacing.frozen_s(d, clips[s["stem"]])
        out.append(e); t += d
    return out


def split(shots, secs, spare=(), clips=None, **kw):
    clips = clips or {}; vis = [int(x * FPS) for x in secs]
    s, v = pacing.split_holds(shots, vis, spare, FPS, XF, clips.get, mapanim.step_spec, **kw)
    assert sum(v) == sum(vis) and len(s) == len(v) and min(v) > 0     # the voice stays in step
    return s, v, pacing.long_holds(log_of(s, v, clips))


MAP = {"stem": "01a", "map": {"places": [["A", 30, 70], ["B", 40, 80]]}}
PIC, PIC2, SPARE = {"stem": "01b", "search": "x"}, {"stem": "01c", "search": "y"}, {"stem": "02a", "search": "z"}


@pytest.mark.parametrize("secs", [8.2, 13, 21, 40])
def test_long_still_gets_a_second_picture(secs):
    s, v, held = split([PIC], [secs], [SPARE])
    assert held == [] and s[0] is PIC and s[1]["stem"] == "02a"
    assert max(v) <= pacing.HOLD_MAX_S * FPS - XF


@pytest.mark.parametrize("secs", [9, 20, 35])
def test_long_map_moves_in_then_shows_pictures(secs):
    s, v, held = split([MAP, PIC], [secs, 5], [SPARE])
    assert held == [] and s[1]["map"]["places"] == [["B", 40, 80]]


def test_long_card_gets_a_picture():
    s, _, held = split([{"stem": "01a", "card": {"en": "x"}}, PIC], [12, 5], [SPARE])
    assert held == [] and not s[1].get("card")


def test_flow_video_only_its_frozen_end_is_cut():
    clips = {"01f01": 8.0}; f = {"stem": "01f01", "flow": 1}
    assert len(split([f], [13], [SPARE], clips)[0]) == 1               # 8 s slowed 1.6x = 12.8 s of movement
    s, _, held = split([f], [25], [SPARE, PIC2], clips)
    assert held == [] and s[1]["stem"] == "02a"


def test_short_shots_are_left_alone():
    s, v, _ = split([MAP, PIC, PIC2], [7, 7.5, 3])
    assert s == [MAP, PIC, PIC2] and v == [210, 225, 90]


def test_same_picture_twice_in_a_row_is_one_hold():
    assert split([PIC, dict(PIC)], [6, 6], [SPARE])[2] == []


def test_real_photo_of_another_scene_is_the_last_choice():
    flow = {"stem": "03f05", "flow": 5}
    s, _, held = split([PIC], [30], [dict(SPARE, _proof=True), flow])
    assert held == [] and {x["stem"] for x in s} == {"01b", "03f05"}


def test_portraits_are_never_spare_pictures(tmp_path, monkeypatch):
    monkeypatch.setattr(v2, "IMGS", tmp_path); (tmp_path / "ev777").mkdir()
    for name, size in (("01a", (600, 900)), ("01b", (1600, 900)), ("01c", (1600, 900))): Image.new("RGB", size).save(tmp_path / "ev777" / f"{name}.jpg")
    scenes = [{"shots": [{"search": "Some Man"}, {"search": "Some Place"}, {"flow": 2}]}, {"shots": []}]
    got = v2._spare_pictures("ev777", scenes, 2)
    assert [(x["stem"], bool(x.get("_proof"))) for x in got] == [("01c", False), ("01b", True)]


def test_missing_picture_file_is_not_used_and_is_reported():
    s, _, held = split([PIC], [20], [SPARE], ready=lambda stem: stem != "02a")
    assert len(s) == 1 and held[0]["level"] == "ERROR"


def test_report_error_in_first_minute_warning_later(tmp_path):
    shot_log = [dict(scene=1, stem="01a", start_s=10, dur_s=9, motion="map"), dict(scene=1, stem="01b", start_s=19, dur_s=50, motion="zoom", hold="01b"),
                dict(scene=2, stem="02a", start_s=69, dur_s=5, motion="card_anim"), dict(scene=2, stem="02b", start_s=74, dur_s=9.5, motion="zoom")]
    assert [(h["stem"], h["level"]) for h in pacing.long_holds(shot_log)] == [("01a", "ERROR"), ("01b", "ERROR"), ("02b", "WARNING")]
    rep = tmp_path / "r.txt"
    qa_report.write_check_report(rep, dict(ep="ev777", title="t", seconds=90, size_mb=1, bitrate_mbps=1, encoder="x", parallax_on=False, cold_open=None,
                                 first_shot_desc="", warnings=[], flow_used=[], flow_expected=[], flow_missing=[], real_used=[], real_skipped=[], shot_log=shot_log, timings={}))
    t = rep.read_text(encoding="utf-8")
    assert "longer than 8 s (3)" in t and t.count("ERROR") >= 2 and "WARNING" in t


# ------------------------------------------------------------------ retention
def test_parse_times():
    assert retention.parse_times("1:12, 3:40") == [72, 220]
    assert retention.parse_times("0:05 1:02:03") == [5, 3723]
    assert retention.parse_times("") == []


def test_timeline_saved_and_read_back(tmp_path, monkeypatch):
    monkeypatch.setattr(retention.paths, "READY", tmp_path); (tmp_path / "ev777").mkdir()
    sc = {"narration_ur": "یہ پہلا جملہ ہے۔ یہ دوسرا جملہ ہے۔", "subtitle_en": ["First.", "Second."]}
    rows = retention.scene_rows(1, sc, None, [0.0, 4.0], 60.0, 8.0)
    retention.save(tmp_path / "ev777", "ev777", 75, rows, [dict(scene=1, stem="01a", start_s=60, dur_s=8, motion="zoom")])
    assert (tmp_path / "ev777" / "timeline.json").exists()
    x = retention.at(retention.load("ev777"), 65)
    assert x["kind"] == "words" and x["row"]["sentence"] == 2 and x["shot"]["picture"] == "01a" and x["prev"]["sentence"] == 1
    text = "\n".join(retention.report("ev777", [65, 20, 300]))
    assert "Scene 1, sentence 2" in text and "Second." in text and "Nobody speaks" in text and "after the end" in text


def test_timeline_uses_the_words_he_really_said():
    heard = {"tokens": [["یہ", 0.5, 0.8, 0, True], ["سگنل", 0.9, 1.4, 0, True]]}
    r = retention.scene_rows(2, {"narration_ur": "یہ اشارہ۔", "subtitle_en": ["A sign."]}, heard, [0.5], 10.0, 2.0)
    assert r[0]["text"] == "یہ سگنل" and r[0]["words"][1][1:] == [10.9, 11.4]


# ------------------------------------------------------------------ covers + upload file
def test_cover_words_and_colours(tmp_path, monkeypatch):
    monkeypatch.setattr(v2, "IMGS", tmp_path); (tmp_path / "ev777").mkdir()
    assert covers.big_words("ONE TWO THREE FOUR") == ["ONE", "TWO", "THREE"]
    blue = np.zeros((720, 1280, 3), np.uint8); blue[..., 2] = np.linspace(80, 240, 1280); blue[..., 1] = 90; blue[..., 0] = 40
    Image.fromarray(blue).save(tmp_path / "ev777" / "01a.jpg", quality=95)
    assert covers.blue_share(Image.fromarray(blue)) > 0.5 and covers.blue_share(covers.grade(Image.fromarray(blue))) <= 0.05
    d = {"thumb_text": "IT CALLED ONCE", "scenes": [{"narration_ur": "x", "shots": [{"search": "x", "at": 1}]}]}
    drawn = []
    real = v2.draw_c
    monkeypatch.setattr(v2, "draw_c", lambda im, text, *a, **k: (drawn.append(text), real(im, text, *a, **k)))
    covers.thumbnail(dict(d, thumb_sub="OLD LINE"), "ev777", tmp_path / "t.jpg")
    assert drawn == ["IT", "CALLED", "ONCE"] and Image.open(tmp_path / "t.jpg").size == (1280, 720)
    covers.short_cover("ev777", d, {"scenes": [{"image": "01a"}]}, 1, tmp_path / "s.jpg")
    assert Image.open(tmp_path / "s.jpg").size == (1080, 1920)


OLD = ("TITLE (best, already used as the file name)\nAliens – एलियन – ایلین\nOTHER TITLE OPTIONS\n- b\n\nDESCRIPTION (paste)\n-----------\nText.\n"
       "\nTAGS (15)\na,b\n\nPINNED COMMENT\nHello\n")


@pytest.mark.parametrize("text, title", [(OLD, "Aliens – एलियन – ایلین"),
                         ((ROOT / "examples" / "example_upload.txt").read_text(encoding="utf-8"), None)], ids=["old", "new"])
def test_old_and_new_upload_files_are_readable(tmp_path, text, title):
    (tmp_path / "upload.txt").write_text(text, encoding="utf-8")
    u = yt_upload.parse_upload(tmp_path, "ev777")
    assert u["title"] and u["desc"] and u["tags"] and u["pinned"]
    if title: assert u["title"] == title
    else: assert len(u["title"]) <= 60 and "\u0600" > max(u["title"])


def test_example_episode_follows_the_new_title_and_opener_rules():
    import validate_episodes as ve
    d = json.loads((ROOT / "examples" / "example_episode.json").read_text(encoding="utf-8"))
    errors, warns = [], []; ve.story_checks(d, d["scenes"], errors, warns)
    assert not [x for x in errors + warns if "title" in x or "thumb" in x or "opener" in x or "stage word" in x]
    assert "thumb_sub" not in d
