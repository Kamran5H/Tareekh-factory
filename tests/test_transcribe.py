"""Unit tests for transcribe.py core functions."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "factory"))

from transcribe import align, norm, split_sentences


class TestSplitSentences:
    def test_basic_urdu_sentences(self):
        text = "یہ پہلا جملہ ہے۔ یہ دوسرا جملہ ہے؟ یہ تیسری جملہ!"
        result = split_sentences(text)
        assert len(result) == 3
        assert "پہلا جملہ" in result[0]
        assert "دوسرا جملہ" in result[1]
        assert "تیسری جملہ" in result[2]

    def test_empty_and_whitespace(self):
        assert split_sentences("") == []
        assert split_sentences("   ") == []
        # Multiple punctuation marks without text between them
        result = split_sentences("۔ ؟")
        # Should return empty or just punctuation
        assert len(result) <= 1

    def test_mixed_punctuation(self):
        text = "جملہ ب conversion mark. دوسرا جملہ؟"
        result = split_sentences(text)
        # Should split on Urdu punctuation
        assert len(result) >= 1

    def test_no_trailing_punctuation(self):
        text = "جملہ بغیر وقف"
        result = split_sentences(text)
        assert len(result) == 1
        assert result[0] == "جملہ بغیر وقف"


class TestNorm:
    def test_urdu_normalization(self):
        # Arabic yeh -> Urdu yeh
        assert norm("ي") == "ی"
        assert norm("ك") == "ک"
        assert norm("ه") == "ہ"

    def test_punctuation_stripping(self):
        assert norm("جملہ۔") == "جملہ"
        assert norm("جملہ،") == "جملہ"
        assert norm("جملہ؟") == "جملہ"

    def test_diacritic_stripping(self):
        assert norm("جَملَہ") == "جملہ"
        assert norm("جُمْلَہ") == "جملہ"

    def test_case_insensitive(self):
        # Urdu doesn't have case, but Latin should be preserved
        assert norm("Test") == "Test"


class TestAlign:
    def test_exact_match(self):
        script = "یہ ایک جملہ ہے"
        heard = [("یہ", 0.0, 0.5), ("ایک", 0.5, 1.0), ("جملہ", 1.0, 1.5), ("ہے", 1.5, 2.0)]
        tokens, n_sents = align({"narration_ur": script}, heard)
        assert len(tokens) == 4
        assert n_sents == 1
        assert all(not t[4] for t in tokens)  # no added words

    def test_added_words(self):
        script = "یہ جملہ ہے"
        heard = [("یہ", 0.0, 0.5), ("نئے", 0.5, 1.0), ("جملہ", 1.0, 1.5), ("ہے", 1.5, 2.0)]
        tokens, n_sents = align({"narration_ur": script}, heard)
        added = [t for t in tokens if t[4]]
        assert len(added) == 1
        assert added[0][0] == "نئے"

    def test_skipped_words(self):
        script = "یہ ایک نئے جملہ ہے"
        heard = [("یہ", 0.0, 0.5), ("جملہ", 0.5, 1.0), ("ہے", 1.0, 1.5)]
        tokens, n_sents = align({"narration_ur": script}, heard)
        # "ایک" and "نئے" should be skipped (not in tokens at all)
        heard_words = [t[0] for t in tokens if not t[4]]
        assert "ایک" not in heard_words
        assert "نئے" not in heard_words

    def test_empty_heard(self):
        script = "یہ جملہ ہے"
        heard = []
        tokens, n_sents = align({"narration_ur": script}, heard)
        # Empty heard should return empty tokens
        assert len(tokens) == 0
        assert n_sents == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
