"""Urdu font glyph coverage validation.
Ensures the selected Urdu font can render all required characters before render starts.
Fail-fast if coverage is incomplete.
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from settings import get_settings


class FontValidationError(Exception):
    """Raised when Urdu font fails glyph coverage check."""
    pass


class GlyphCoverageReport:
    def __init__(self, font_path: Path, font_size: int, mode: str):
        self.font_path = font_path
        self.font_size = font_size
        self.mode = mode  # "raqm" or "basic"
        self.total_tested = 0
        self.covered = 0
        self.missing: list[str] = []
        self.missing_categories: dict[str, list[str]] = {}

    @property
    def coverage_pct(self) -> float:
        if self.total_tested == 0:
            return 0.0
        return (self.covered / self.total_tested) * 100

    @property
    def is_complete(self) -> bool:
        return self.covered == self.total_tested

    def to_dict(self) -> dict:
        return {
            "font": str(self.font_path),
            "size": self.font_size,
            "mode": self.mode,
            "total_tested": self.total_tested,
            "covered": self.covered,
            "missing_count": len(self.missing),
            "coverage_pct": round(self.coverage_pct, 2),
            "missing": self.missing,
            "missing_by_category": self.missing_categories,
        }

    def __str__(self) -> str:
        status = "✓ COMPLETE" if self.is_complete else f"✗ INCOMPLETE ({self.coverage_pct:.1f}%)"
        return f"Font: {self.font_path.name} ({self.mode}, {self.font_size}pt) — {status}"


# Unicode categories for Urdu characters
URDU_CATEGORIES = {
    "base_letters": "ب ت ث ج ح خ د ذ ر ز س ش ص ض ط ظ ع غ ف ق ک گ ل م ن و ہ ی",
    "aspirated": "بھ تھ تھ جھ چھ دھ ڈھ رھ بھ کھ گھ پھ",
    "retroflex": "ٹ ڈ ڑ",
    "nasal": "ں ݨ",
    "hamza_forms": "ء آ أ ؤ ئ ۂ ۃ",
    "diacritics": "ً ٌ ٍ َ ُ ِ ّ ْٰٔ",
    "punctuation": "، ؛ ؟ ۔ ! ؟ : ;",
    "digits": "۰ ۱ ۲ ۳ ۴ ۵ ۶ ۷ ۸ ۹",
    "special": "ٹ ڈ ڑ ں ے ہ ھ گ چ پ ژ ک ی ء آ أ ؤ ئ ۔ ؟",
}


def _build_comprehensive_test_string() -> str:
    """Build a comprehensive test string covering all Urdu character categories."""
    chars = []
    for cat, chars_str in URDU_CATEGORIES.items():
        for ch in chars_str.split():
            chars.append(ch)
    # Add some common words to test ligatures
    words = [
        "پاکستان", "ہندوستان", "تاریخ", "سائنس", "طبیعت", "انسان", "محتاط",
        "اخبار", "کتاب", "قلم", "دفاتر", "مدرسه", "جامعہ", "طالب علم",
        "شاہراہ", "پہاڑ", "دریا", "سمندر", "جنگل", "صحرا", "جزیرہ",
        "شہید", "مجاهد", "قائد", "فریدم", "آزادی", "انقلاب", "تھریا",
        "ڈاکٹر", "ایمرجنسی", "امبولینس", "ہسپتال", "مریض", "دوا",
        "کمپیوٹر", "انٹرنیٹ", "سافٹ ویئر", "ہارڈ ویئر", "پروگرام",
    ]
    for w in words:
        for ch in w:
            chars.append(ch)
    # Deduplicate preserving order
    seen = set()
    unique = []
    for ch in chars:
        if ch not in seen:
            seen.add(ch)
            unique.append(ch)
    return "".join(unique)


_COMPREHENSIVE_TEST_STRING = _build_comprehensive_test_string()


def _get_blank_glyph(font: ImageFont.FreeTypeFont, mode: str) -> bytes:
    """Get the rendered bytes of a known-missing glyph (Private Use Area)."""
    im = Image.new("L", (90, 90), 0)
    d = ImageDraw.Draw(im)
    if mode == "raqm":
        d.text((10, 5), "\ue0ff", font=font, fill=255, direction="rtl", language="ur")
    else:
        d.text((10, 5), "\ue0ff", font=font, fill=255)
    return im.tobytes()


def _render_glyph(font: ImageFont.FreeTypeFont, ch: str, mode: str) -> bytes:
    """Render a single character and return its bitmap bytes."""
    im = Image.new("L", (90, 90), 0)
    d = ImageDraw.Draw(im)
    if mode == "raqm":
        d.text((10, 5), ch, font=font, fill=255, direction="rtl", language="ur")
    else:
        d.text((10, 5), ch, font=font, fill=255)
    return im.tobytes()


def _check_glyph(font: ImageFont.FreeTypeFont, ch: str, mode: str, blank: bytes) -> bool:
    """Check if a character renders as something other than the blank glyph."""
    if ch == " ":
        return True
    try:
        glyph_bytes = _render_glyph(font, ch, mode)
        return glyph_bytes != blank
    except Exception:
        return False


def _categorize_char(ch: str) -> str:
    """Return the category name for a character."""
    for cat, chars_str in URDU_CATEGORIES.items():
        if ch in chars_str.split():
            return cat
    return "other"


def validate_font_coverage(font_path: Path, font_size: int = 40, mode: str = "raqm") -> GlyphCoverageReport:
    """Validate that a font covers all required Urdu characters.
    
    Args:
        font_path: Path to the .ttf font file
        font_size: Font size to test at
        mode: "raqm" (complex shaping) or "basic" (simple layout)
    
    Returns:
        GlyphCoverageReport with detailed results
    
    Raises:
        FontValidationError: If font file doesn't exist or can't be loaded
    """
    if not font_path.exists():
        raise FontValidationError(f"Font file not found: {font_path}")

    try:
        if mode == "raqm":
            font = ImageFont.truetype(str(font_path), font_size, layout_engine=ImageFont.Layout.RAQM)
        else:
            font = ImageFont.truetype(str(font_path), font_size, layout_engine=ImageFont.Layout.BASIC)
    except Exception as e:
        raise FontValidationError(f"Failed to load font {font_path}: {e}")

    blank = _get_blank_glyph(font, mode)
    report = GlyphCoverageReport(font_path, font_size, mode)

    for ch in _COMPREHENSIVE_TEST_STRING:
        report.total_tested += 1
        if _check_glyph(font, ch, mode, blank):
            report.covered += 1
        else:
            report.missing.append(ch)
            cat = _categorize_char(ch)
            report.missing_categories.setdefault(cat, []).append(ch)

    return report


def find_best_urdu_font(font_size: int = 40, require_raqm: bool = True) -> tuple[Path, str, GlyphCoverageReport]:
    """Find the best available Urdu font with complete glyph coverage.
    
    Searches in priority order (factory/fonts first, then system dirs).
    Tries RAQM mode first, falls back to BASIC if RAQM unavailable.
    
    Returns:
        (font_path, mode, report) for the best font
    
    Raises:
        FontValidationError: If no font passes coverage check
    """
    settings = get_settings()
    font_dirs = settings.font_dirs()
    urdu_fonts = settings.urdu_fonts

    # Try RAQM first if available
    modes = ["raqm", "basic"] if require_raqm else ["basic"]
    if require_raqm:
        # Check if RAQM is actually available
        try:
            from PIL import features
            if not features.check("raqm"):
                modes = ["basic"]
        except Exception:
            modes = ["basic"]

    last_error = None
    for mode in modes:
        for font_name in urdu_fonts:
            for font_dir in font_dirs:
                font_path = font_dir / font_name
                if not font_path.exists():
                    continue
                try:
                    report = validate_font_coverage(font_path, font_size, mode)
                    if report.is_complete:
                        return font_path, mode, report
                    else:
                        last_error = FontValidationError(
                            f"Font {font_path.name} ({mode}) incomplete: {report.coverage_pct:.1f}% coverage, "
                            f"missing {len(report.missing)} glyphs"
                        )
                except FontValidationError as e:
                    last_error = e
                    continue

    raise FontValidationError(
        f"No Urdu font with complete glyph coverage found. "
        f"Last error: {last_error}. "
        f"Ensure NotoNaskhArabic[wght].ttf is in factory/fonts or system fonts."
    )


def validate_episode_urdu_coverage(episode_data: dict, font_size: int = 40) -> GlyphCoverageReport:
    """Validate that the episode's Urdu text can be rendered with available fonts.
    
    Extracts all Urdu text from narration_ur, spoken_ur, text_on_screen fields
    and checks coverage against the best available font.
    """
    # Collect all Urdu text from episode
    urdu_text = set()
    for scene in episode_data.get("scenes", []):
        for field in ("narration_ur", "narration_say", "text_on_screen"):
            val = scene.get(field, "")
            if isinstance(val, str):
                for ch in val:
                    urdu_text.add(ch)
        for field in ("spoken_ur", "subtitle_en"):
            arr = scene.get(field, [])
            if isinstance(arr, list):
                for s in arr:
                    if isinstance(s, str):
                        for ch in s:
                            urdu_text.add(ch)
        for shot in scene.get("shots", []):
            if shot.get("card"):
                for lang in ("ur", "en"):
                    val = shot["card"].get(lang, "")
                    if isinstance(val, str):
                        for ch in val:
                            urdu_text.add(ch)

    # Add comprehensive test string
    all_chars = set(_COMPREHENSIVE_TEST_STRING) | urdu_text

    # Find best font
    font_path, mode, report = find_best_urdu_font(font_size, require_raqm=True)

    # Check coverage against actual episode characters
    blank = _get_blank_glyph(ImageFont.truetype(str(font_path), font_size, layout_engine=ImageFont.Layout.RAQM if mode == "raqm" else ImageFont.Layout.BASIC), mode)
    font = ImageFont.truetype(str(font_path), font_size, layout_engine=ImageFont.Layout.RAQM if mode == "raqm" else ImageFont.Layout.BASIC)

    episode_report = GlyphCoverageReport(font_path, font_size, mode)
    episode_report.total_tested = len(all_chars)
    episode_report.covered = 0
    episode_report.missing = []
    episode_report.missing_categories = {}

    for ch in all_chars:
        if _check_glyph(font, ch, mode, blank):
            episode_report.covered += 1
        else:
            episode_report.missing.append(ch)
            cat = _categorize_char(ch)
            episode_report.missing_categories.setdefault(cat, []).append(ch)

    return episode_report


def auto_download_noto_font() -> Path:
    """Download NotoNaskhArabic variable font if not present."""
    import urllib.request
    settings = get_settings()
    target = settings.factory_fonts_dir / "NotoNaskhArabic[wght].ttf"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        return target
    print(f"  Downloading Noto Naskh Arabic font to {target} ...")
    urllib.request.urlretrieve(settings.noto_font_url, target)
    print("  Done.")
    return target


if __name__ == "__main__":
    # Quick test
    try:
        font_path, mode, report = find_best_urdu_font()
        print(f"Best font: {font_path} ({mode})")
        print(report)
        if not report.is_complete:
            print("Missing glyphs by category:")
            for cat, glyphs in report.missing_categories.items():
                print(f"  {cat}: {' '.join(glyphs)}")
    except FontValidationError as e:
        print(f"Font validation failed: {e}")
        # Try auto-download
        auto_download_noto_font()
        font_path, mode, report = find_best_urdu_font()
        print(f"After download: {font_path} ({mode})")
        print(report)
