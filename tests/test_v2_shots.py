"""Unit tests for v2.py shot normalization and placement logic."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "factory"))

import v2


class TestNormShots:
    def test_basic_shot_creation(self):
        """Test that shots are created with proper defaults."""
        scene = {"shots": [{"search": "mountain landscape"}]}
        shots = v2.norm_shots(1, scene)
        assert len(shots) == 1
        assert shots[0]["search"] == "mountain landscape"
        assert shots[0]["stem"] == "01a"
        assert shots[0]["w"] == 1.0

    def test_multiple_shots_per_scene(self):
        """Test multiple shots get sequential letters."""
        scene = {"shots": [
            {"search": "first shot"},
            {"commons": "File:Second.jpg"},
            {"img": "custom_stem"}
        ]}
        shots = v2.norm_shots(1, scene)
        assert len(shots) == 3
        assert shots[0]["stem"] == "01a"
        assert shots[1]["stem"] == "01b"
        assert shots[2]["stem"] == "custom_stem"

    def test_skip_flag_excludes_shot(self):
        """Test that skip: true excludes the shot."""
        scene = {"shots": [
            {"search": "keep this"},
            {"search": "skip this", "skip": True},
            {"search": "also keep"}
        ]}
        shots = v2.norm_shots(1, scene)
        assert len(shots) == 2
        assert shots[0]["stem"] == "01a"
        # Skip consumes a letter in current implementation
        assert shots[1]["stem"] == "01c"

    def test_string_shot_conversion(self):
        """Test that string shots are converted to dict."""
        scene = {"shots": ["simple search term"]}
        shots = v2.norm_shots(1, scene)
        assert len(shots) == 1
        assert shots[0]["search"] == "simple search term"
        assert shots[0]["stem"] == "01a"

    def test_empty_shots_fallback(self):
        """Test fallback to old-style single image."""
        scene = {"image": 5}
        shots = v2.norm_shots(3, scene)
        assert len(shots) == 1
        # Fallback uses the image value directly as stem
        assert shots[0]["stem"] == "05"
        assert shots[0]["img"] == "05"

    def test_shot_weight_default(self):
        """Test default weight is 1.0."""
        scene = {"shots": [{"search": "test"}]}
        shots = v2.norm_shots(1, scene)
        assert shots[0]["w"] == 1.0

    def test_shot_weight_custom(self):
        """Test custom weight is preserved."""
        scene = {"shots": [{"search": "test", "w": 2.5}]}
        shots = v2.norm_shots(1, scene)
        assert shots[0]["w"] == 2.5


class TestShotPlacement:
    def test_at_field_preserved(self):
        """Test that 'at' field (sentence number) is preserved."""
        scene = {"shots": [{"search": "test", "at": 3}]}
        shots = v2.norm_shots(1, scene)
        assert shots[0].get("at") == 3

    def test_flow_shot_preserved(self):
        """Test that flow shot numbers are preserved."""
        scene = {"shots": [{"flow": 5, "at": 2}]}
        shots = v2.norm_shots(1, scene)
        assert shots[0].get("flow") == 5
        assert shots[0].get("at") == 2

    def test_map_shot_preserved(self):
        """Test that map shots are preserved."""
        scene = {"shots": [{"map": {"places": [["Test", 0, 0, "Country"]]}, "at": 1}]}
        shots = v2.norm_shots(1, scene)
        assert "map" in shots[0]
        assert shots[0].get("at") == 1

    def test_card_shot_preserved(self):
        """Test that card shots are preserved."""
        scene = {"shots": [{"card": {"ur": "عنوان", "en": "Title"}, "at": 1}]}
        shots = v2.norm_shots(1, scene)
        assert "card" in shots[0]
        assert shots[0].get("at") == 1


class TestSceneIndexFormatting:
    def test_two_digit_scene_number(self):
        """Test scene numbers are zero-padded to 2 digits."""
        scene = {"shots": [{"search": "test"}]}
        shots = v2.norm_shots(1, scene)
        assert shots[0]["stem"].startswith("01")

        shots = v2.norm_shots(12, scene)
        assert shots[0]["stem"].startswith("12")

    def test_shot_letter_sequence(self):
        """Test shot letters sequence correctly: a, b, c..."""
        scene = {"shots": [{"search": f"shot {i}"} for i in range(5)]}
        shots = v2.norm_shots(1, scene)
        for i, shot in enumerate(shots):
            expected_letter = chr(97 + i)  # a, b, c, d, e
            assert shot["stem"] == f"01{expected_letter}"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
