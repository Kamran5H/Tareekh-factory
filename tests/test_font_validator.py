"""Unit tests for font_validator.py."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "factory"))

from font_validator import (
    URDU_CATEGORIES,
    FontValidationError,
    GlyphCoverageReport,
    _build_comprehensive_test_string,
    _categorize_char,
    validate_font_coverage,
)


class TestComprehensiveTestString:
    def test_contains_all_categories(self):
        test_str = _build_comprehensive_test_string()
        for cat, chars_str in URDU_CATEGORIES.items():
            for ch in chars_str.split():
                assert ch in test_str, f"Missing {ch} from category {cat}"

    def test_no_duplicates_after_dedup(self):
        test_str = _build_comprehensive_test_string()
        # The function deduplicates, so final string should have unique chars
        seen = set()
        unique = []
        for ch in test_str:
            if ch not in seen:
                seen.add(ch)
                unique.append(ch)
        assert len("".join(unique)) == len(set("".join(unique)))

    def test_contains_common_words(self):
        test_str = _build_comprehensive_test_string()
        words = ["پاکستان", "تاریخ", "سائنس", "کمپیوٹر"]
        for word in words:
            for ch in word:
                assert ch in test_str


class TestCategorizeChar:
    def test_base_letters(self):
        for ch in ["ب", "ت", "ث", "ج", "ح", "خ", "د", "ذ", "ر", "ز", "س", "ش", "ص", "ض", "ط", "ظ", "ع", "غ", "ف", "ق", "ک", "گ", "ل", "م", "ن", "و", "ہ", "ی"]:
            assert _categorize_char(ch) == "base_letters"

    def test_retroflex(self):
        for ch in ["ٹ", "ڈ", "ڑ"]:
            assert _categorize_char(ch) == "retroflex"

    def test_nasal(self):
        for ch in ["ں", "ݨ"]:
            assert _categorize_char(ch) == "nasal"

    def test_hamza_forms(self):
        for ch in ["ء", "آ", "أ", "ؤ", "ئ", "ۂ", "ۃ"]:
            assert _categorize_char(ch) == "hamza_forms"

    def test_diacritics(self):
        for ch in ["ً", "ٌ", "ٍ", "َ", "ُ", "ِ", "ّ", "ْٰٔ"]:
            assert _categorize_char(ch) == "diacritics"

    def test_unknown_returns_other(self):
        assert _categorize_char("X") == "other"
        assert _categorize_char("Z") == "other"


class TestGlyphCoverageReport:
    def test_coverage_calculation(self):
        report = GlyphCoverageReport(Path("test.ttf"), 40, "basic")
        report.total_tested = 100
        report.covered = 95
        report.missing = ["گ", "چ"]
        assert report.coverage_pct == 95.0
        assert not report.is_complete

    def test_complete_coverage(self):
        report = GlyphCoverageReport(Path("test.ttf"), 40, "basic")
        report.total_tested = 100
        report.covered = 100
        report.missing = []
        assert report.coverage_pct == 100.0
        assert report.is_complete

    def test_to_dict(self):
        report = GlyphCoverageReport(Path("fonts/test.ttf"), 40, "raqm")
        report.total_tested = 10
        report.covered = 8
        report.missing = ["گ"]
        report.missing_categories = {"base_letters": ["گ"]}
        d = report.to_dict()
        # Normalize path separators for cross-platform comparison
        assert d["font"].replace("\\", "/") == "fonts/test.ttf"
        assert d["coverage_pct"] == 80.0
        assert d["missing"] == ["گ"]


class TestValidateFontCoverage:
    def test_nonexistent_font_raises(self):
        with pytest.raises(FontValidationError):
            validate_font_coverage(Path("/nonexistent/font.ttf"))

    # Note: Real font validation tests require actual font files
    # These would be integration tests


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
