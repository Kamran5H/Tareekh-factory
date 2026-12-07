"""Flow shots must not change the names (01a, 01b ...) of the other pictures; the script checker must catch bad drafts."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "factory"))

import flowprompts
import v2
import validate_episodes


def _names(data):
    out = {}
    for si, sc in enumerate(data["scenes"], 1):
        for s in v2.norm_shots(si, sc):
            out[s["stem"]] = "flow" if s.get("flow") is not None else (s.get("commons") or s.get("search") or "card")
    return out


def test_flow_insert_keeps_picture_names(monkeypatch):
    data = {"format": 2, "scenes": [
        {"shots": [{"card": {"ur": "a", "en": "a"}, "at": 2}, {"commons": "File:A.jpg", "at": 3}, {"search": "B", "at": 4}]},
        {"shots": [{"search": "C", "at": 1}, {"skip": True, "search": "D", "at": 2}, {"commons": "File:E.jpg", "at": 3}]}]}
    monkeypatch.setattr(flowprompts, "read_prompts", lambda ep: [(1, "VIDEO", 1, 1), (2, "IMAGE", 2, 2), (3, "IMAGE", 1, 3)])
    monkeypatch.setattr(flowprompts, "read_cold_open", lambda ep: None)
    before = _names(data)
    assert flowprompts.add_flow_shots("ev999", data) == 3
    after = _names(data)
    for stem, what in before.items():
        assert after[stem] == what                      # 01b is still File:A.jpg, 02c still File:E.jpg
    assert {"01f01", "02f02", "01f03"} <= set(after)
    assert data["scenes"][0]["shots"][0]["flow"] == 1  # the hook gets the Flow shot first


def _write(tmp_path, scenes, upload=True):
    d = {"id": "ev777", "format": 2, "title": "Test – टेस्ट – ٹیسٹ", "thumb_text": "T", "thumb_ur": "ٹ", "thumb_sub": "ٹ",
         "scenes": scenes, "shorts": []}
    p = tmp_path / "ev777.json"
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    if upload:
        (tmp_path / "ev777_upload.txt").write_text("TITLE (best, already used as the file name)\nTest – टेस्ट – ٹیسٹ\nDESCRIPTION\nx\nTAGS (15)\na\nPINNED COMMENT\nx\n", encoding="utf-8")
    return p


def test_checker_catches_weak_draft(tmp_path):
    bad = {"narration_ur": "1977 میں ایک سگنل آيا۔ يہ اچھا ہے۔", "subtitle_en": ["In 1977 a signal came."],
           "narration_say": "1977 {تیس ہزار} میں ایک سگنل آيا۔", "mood": "epic", "key": {"en": "k", "ur": "ک"},
           "shots": [{"commons": "File:X.jpg", "at": 1}, {"search": "Y", "at": 5}]}
    errors, warns = validate_episodes.validate_episode(_write(tmp_path, [bad, dict(bad)], upload=False))
    text = "\n".join(errors)
    assert "far too short" in text
    assert "English subtitle lines" in text
    assert "Arabic letters" in text
    assert "copied scene" in text
    assert "\"at\": 5" in text
    assert "hook sentence" in text
    assert "narration_say without" in text
    assert "_upload.txt is missing" in text
    assert any("digits" in w for w in warns)


def test_checker_passes_real_episode():
    ep = Path(__file__).resolve().parent.parent / "episodes" / "ev001.json"
    if not ep.exists():
        return
    errors, _ = validate_episodes.validate_episode(ep)
    assert errors == []


def test_checker_rejects_too_long_script(tmp_path):
    long = {"narration_ur": "یہ ایک لمبا جملہ ہے۔ " * 700, "subtitle_en": ["This is a long sentence."] * 700,
            "mood": "calm", "key": {"en": "k", "ur": "ک"}, "shots": []}
    errors, _ = validate_episodes.validate_episode(_write(tmp_path, [long], upload=False))
    assert any("too long" in e for e in errors)
