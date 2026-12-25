"""AI HELP must work without Claude: numbers move on, mistakes go back to the AI, wrong pictures can be dropped."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "factory"))
import ai_help
import pace
import steps


@pytest.fixture
def box(tmp_path, monkeypatch):
    (tmp_path / "episodes").mkdir()
    (tmp_path / "TOPICS_DONE.txt").write_text("TOPICS\n\nev001 | a | a | 2026-12-07\n\nNEXT: ev002 = (tell Claude)\n\nStyle.\n", encoding="utf-8")
    for m in (ai_help, pace, steps): monkeypatch.setattr(m, "ROOT", tmp_path)
    monkeypatch.setattr(ai_help, "EPIS", tmp_path / "episodes")
    monkeypatch.setattr(ai_help.paths, "FLOW", tmp_path / "flow");  monkeypatch.setattr(ai_help.paths, "READY", tmp_path / "ready")
    d = {"id": "ev002", "format": 2, "title": "T", "scenes": [{"narration_ur": "یہ ہے۔", "shots": [{"search": "a", "at": 1}, {"card": {"en": "x"}, "at": 1}, {"search": "b", "at": 1}]}],
         "shorts": [{"scenes": [{"image": "01c"}]}]}
    (tmp_path / "episodes" / "ev002.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    return tmp_path


def test_topic_line_is_added_once_and_next_number_moves_on(box):
    ai_help.add_topic("ev002", "New"); ai_help.add_topic("ev002", "New")
    t = (box / "TOPICS_DONE.txt").read_text(encoding="utf-8")
    assert t.count("ev002 |") == 1 and "NEXT: ev003" in t and "Style." in t
    assert not pace.is_finished("ev002")


def test_drop_skips_only_real_pictures_no_short_uses(box):
    ai_help.drop("ev002", ["01a", "01b", "01c"])
    shots = json.loads((box / "episodes" / "ev002.json").read_text(encoding="utf-8"))["scenes"][0]["shots"]
    assert [bool(s.get("skip")) for s in shots] == [True, False, False]


def test_fix_copies_the_errors_and_the_script(box, monkeypatch):
    got = []; monkeypatch.setattr(ai_help, "to_clipboard", got.append)
    ai_help.fix("ev002", ["scene 1: wrong"])
    assert "scene 1: wrong" in got[0] and "یہ ہے۔" in got[0] and "CURRENT UPLOAD FILE" in got[0]


def rec(box):
    (box / "recordings" / "ev002").mkdir(parents=True); (box / "recordings" / "ev002" / "01.wav").write_bytes(b"x")


def test_next_step_needs_no_transcribe(box):
    assert "RECORD" in ai_help.next_step("ev002") and steps.pick_render()[0] is None
    rec(box)
    assert "AI HELP > 2" in ai_help.next_step("ev002")
    (box / "flow" / "ev002").mkdir(parents=True)
    (box / "flow" / "ev002" / "PROMPTS.txt").write_text("=== 01 | VIDEO | scene 1 | sentence 1 | x\np\n")
    assert "missing: 01" in ai_help.next_step("ev002")
    (box / "flow" / "ev002" / "01.mp4").write_bytes(b"x" * 2000)
    assert "RENDER" in ai_help.next_step("ev002")


def test_colab_picks_the_recorded_video_by_itself(box):
    rec(box); assert steps.pick_render()[0] == "ev002"
    (box / "ready" / "ev002").mkdir(parents=True); (box / "ready" / "ev002" / "a.mp4").write_bytes(b"x")
    ep, msg = steps.pick_render(); assert ep == "ev002" and "MAKE_AGAIN" in msg
    (box / "ready" / "ev002" / "published.json").write_text("{}")
    assert steps.pick_render()[0] is None


def test_one_answer_saves_script_upload_and_flow_prompts(box, monkeypatch):
    d = json.loads((box / "episodes" / "ev002.json").read_text(encoding="utf-8")); d["id"] = "ev003"; d["scenes"][0]["subtitle_en"] = ["It is."]
    answer = ("text\n```json\n" + json.dumps(d, ensure_ascii=False) + "\n```\n```text\nTITLE\nT\nDESCRIPTION\nd\n```\n"
              "```text\n=== 01 | VIDEO | scene 1 | sentence 1 | when you say: a\npump\n```\n")
    monkeypatch.setattr(ai_help, "from_clipboard", lambda: answer); monkeypatch.setattr(ai_help, "to_clipboard", lambda t: None)
    ai_help.save("")
    new = json.loads((box / "episodes" / "ev003.json").read_text(encoding="utf-8"))
    assert new["scenes"][0]["shots"][0]["flow"] == 1
    assert (box / "episodes" / "ev003_upload.txt").exists() and steps.status("ev003")["prompts"] == 1


def test_flow_prompt_request_works_without_a_transcript(box):
    d = json.loads((box / "episodes" / "ev002.json").read_text(encoding="utf-8")); assert d
    assert "1.1 |" in ai_help.req_prompts("ev002")


def test_notebook_boxes_are_valid_python():
    root = Path(__file__).resolve().parent.parent
    nb = json.loads((root / "colab" / "Explanation_Videos_Colab.ipynb").read_text(encoding="utf-8"))
    boxes = [c for c in nb["cells"] if c["cell_type"] == "code"]
    for c in boxes: compile(c["source"], "box", "exec")
    assert boxes[-1]["metadata"]["id"] == "render"
