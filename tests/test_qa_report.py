"""Unit tests for qa_report.py functions."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "factory"))

from qa_report import _mmss, _sentence_en, _wrap_chars


class TestMmss:
    def test_basic_formatting(self):
        assert _mmss(0) == "0:00"
        assert _mmss(59) == "0:59"
        assert _mmss(60) == "1:00"
        assert _mmss(61) == "1:01"
        assert _mmss(3600) == "60:00"
        assert _mmss(3661) == "61:01"

    def test_negative_handling(self):
        assert _mmss(-10) == "0:00"
        assert _mmss(-3600) == "0:00"


class TestWrapChars:
    def test_basic_wrapping(self):
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGB", (100, 100))
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default()

        result = _wrap_chars(draw, "Short text", font, 1000)
        assert result == ["Short text"]

    def test_long_text_wrapping(self):
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGB", (100, 100))
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default()

        long_text = "This is a very long text that should wrap across multiple lines because it exceeds the maximum width"
        result = _wrap_chars(draw, long_text, font, 100, max_lines=3)
        assert len(result) <= 3
        assert all(len(line) > 0 for line in result)

    def test_max_lines_limit(self):
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGB", (100, 100))
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default()

        result = _wrap_chars(draw, "Line one. Line two. Line three. Line four.", font, 50, max_lines=2)
        assert len(result) == 2

    def test_empty_text(self):
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGB", (100, 100))
        draw = ImageDraw.Draw(img)
        font = ImageFont.load_default()

        assert _wrap_chars(draw, "", font, 100) == []
        assert _wrap_chars(draw, None, font, 100) == []


class TestSentenceEn:
    def test_spoken_en_priority(self):
        sc = {
            "spoken_en": ["First sentence.", "Second sentence."],
            "subtitle_en": ["Subtitle 1", "Subtitle 2"],
        }
        assert _sentence_en(sc, 1) == "First sentence."
        assert _sentence_en(sc, 2) == "Second sentence."

    def test_fallback_to_subtitle_en(self):
        sc = {
            "spoken_en": ["", "Second."],
            "subtitle_en": ["Subtitle 1", "Subtitle 2"],
        }
        assert _sentence_en(sc, 1) == "Subtitle 1"
        assert _sentence_en(sc, 2) == "Second."

    def test_out_of_bounds(self):
        sc = {"spoken_en": ["Only one"]}
        assert _sentence_en(sc, 2) == ""
        assert _sentence_en(sc, 0) == ""
        assert _sentence_en(sc, -1) == ""

    def test_none_values(self):
        sc = {"spoken_en": [None, "Valid"]}
        assert _sentence_en(sc, 1) == ""
        assert _sentence_en(sc, 2) == "Valid"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
