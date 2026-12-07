"""Central configuration for Explanation Videos factory.
All runtime settings in one place. Environment variables override defaults.
"""
import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Settings:
    # --- Paths ---
    root: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent)
    simple_layout: bool = field(default=False, init=False)
    top: Path = field(default=None, init=False)  # set in __post_init__
    episodes_dir: Path = field(default=None, init=False)
    images_dir: Path = field(default=None, init=False)
    recordings_dir: Path = field(default=None, init=False)
    music_dir: Path = field(default=None, init=False)
    flow_dir: Path = field(default=None, init=False)
    ready_dir: Path = field(default=None, init=False)
    phone_dir: Path = field(default=None, init=False)
    work_dir: Path = field(default=None, init=False)
    factory_fonts_dir: Path = field(default=None, init=False)

    # --- Video ---
    width: int = 1920
    height: int = 1080
    fps: int = 30
    shorts_width: int = 1080
    shorts_height: int = 1920

    # --- Audio ---
    sample_rate: int = 48000
    crossfade_frames: int = 15  # 0.5s at 30fps
    scene_gap_sec: float = 0.45
    chapter_card_sec: float = 3.0

    # --- Encoding ---
    preset: str = "veryfast"
    crf: str = "19"
    final_crf: str = "23"
    final_bitrate: str = "7.5M"
    final_maxrate: str = "9.5M"
    nvenc_enabled: bool = False
    nvenc_checked: bool | None = None

    # --- Subtitles ---
    burn_subtitles: list[str] = field(default_factory=list)  # ["ur"], ["ur","en"], or []
    test_mode: bool = False

    # --- Voice ---
    voice_hi: str = "hi-IN-MadhurNeural"
    voice_ur: str = "ur-PK-AsadNeural"

    # --- Music ---
    music_gain: float = 0.55

    # --- Whisper ---
    whisper_model: str = "large-v3-turbo"
    whisper_translate_model: str = "medium"
    transcribe_enabled: bool = True

    # --- Parallax ---
    parallax_enabled: bool = True

    # --- Contact/Channel ---
    contact_link: str = ""

    # --- Advanced ---
    allow_missing_flow: bool = True
    zoom_enabled: bool = True
    split_enabled: bool = True
    pause_max_sec: float = 0.0

    # --- Fonts ---
    latin_bold_fonts: list[str] = field(default_factory=lambda: ["segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"])
    latin_regular_fonts: list[str] = field(default_factory=lambda: ["segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"])
    urdu_fonts: list[str] = field(default_factory=lambda: [
        "NotoNaskhArabic-Bold.ttf", "NotoNaskhArabic-Regular.ttf", "NotoNaskhArabic[wght].ttf",
        "segoeuib.ttf", "tahomabd.ttf", "arialbd.ttf", "segoeui.ttf", "tahoma.ttf",
        "arial.ttf", "times.ttf", "DejaVuSans-Bold.ttf", "DejaVuSans.ttf"
    ])
    noto_font_url: str = "https://github.com/google/fonts/raw/main/ofl/notonaskharabic/NotoNaskhArabic%5Bwght%5D.ttf"

    # --- Urdu test string for glyph coverage ---
    urdu_test_string: str = "ٹ ڈ ڑ ں ے ہ ھ گ چ پ ژ ک ی ء آ أ ؤ ئ ۔ ؟ ب ت ث ج ح خ د ذ ر ز س ش ص ض ط ظ ع غ ف ق ل م ن و"

    def __post_init__(self):
        self._detect_layout()
        self._resolve_paths()
        self._load_env_overrides()

    def _detect_layout(self):
        """Detect simple (Drive) vs classic layout."""
        self.simple_layout = (self.root.name == "_factory" and (self.root.parent / "START HERE.txt").exists())
        self.top = self.root.parent if self.simple_layout else self.root

    def _resolve_paths(self):
        """Resolve all folder paths based on layout."""
        if self.simple_layout:
            self.flow_dir = self.top / "Flow pictures and videos"
            self.ready_dir = self.top / "Ready to Upload"
            self.phone_dir = self.top / "Phone recordings"
        else:
            self.flow_dir = self.top / "Flow"
            self.ready_dir = self.top / "Ready to Upload"
            self.phone_dir = self.top / "Phone recordings"

        self.episodes_dir = self.root / "episodes"
        self.images_dir = self.root / "images"
        self.recordings_dir = self.root / "recordings"
        self.music_dir = self.root / "music"
        self.factory_fonts_dir = self.root / "factory" / "fonts"
        self.work_dir = Path(os.environ.get("TK_WORK", self.root / "factory" / "_work"))

    def _load_env_overrides(self):
        """Load all TK_* environment variables."""
        # Video encoding
        self.preset = os.environ.get("TK_PRESET", self.preset)
        self.crf = os.environ.get("TK_CRF", self.crf)
        self.final_crf = os.environ.get("TK_FINAL_CRF", self.final_crf)
        self.final_bitrate = os.environ.get("TK_FINAL_BITRATE", self.final_bitrate)
        self.final_maxrate = os.environ.get("TK_FINAL_MAXRATE", self.final_maxrate)

        # NVENC
        self.nvenc_enabled = os.environ.get("TK_NVENC") == "1"

        # Subtitles
        burn = os.environ.get("TK_BURN", "")
        self.burn_subtitles = [x.strip() for x in burn.split(",") if x.strip()]

        # Test mode
        self.test_mode = os.environ.get("TK_TEST") == "1"

        # Voice
        self.voice_hi = os.environ.get("TK_VOICE", self.voice_hi)
        self.voice_ur = os.environ.get("TK_VOICE_UR", self.voice_ur)

        # Music
        self.music_gain = float(os.environ.get("TK_MUSIC", str(self.music_gain)))

        # Whisper
        self.whisper_model = os.environ.get("TK_WHISPER", self.whisper_model)
        self.whisper_translate_model = os.environ.get("TK_WHISPER_EN", self.whisper_translate_model)
        self.transcribe_enabled = os.environ.get("TK_TRANSCRIBE", "1") != "0"

        # Parallax
        self.parallax_enabled = os.environ.get("TK_PARALLAX", "1") == "1"

        # Channel contact
        self.contact_link = os.environ.get("TK_CONTACT", "")

        # Advanced
        self.allow_missing_flow = os.environ.get("TK_ALLOW_MISSING_FLOW", "1") == "1"
        self.zoom_enabled = os.environ.get("TK_ZOOM", "1") == "1"
        self.split_enabled = os.environ.get("TK_SPLIT", "1") == "1"
        self.pause_max_sec = float(os.environ.get("TK_PAUSE_MAX", str(self.pause_max_sec)))

    def font_dirs(self) -> list[Path]:
        """Font search directories in priority order."""
        return [
            self.factory_fonts_dir,
            Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
            Path("/usr/share/fonts/truetype/dejavu"),
            Path("/usr/share/fonts/truetype/noto"),
        ]

    def encoder_name(self) -> str:
        return "h264_nvenc (GPU)" if self._nvenc_active() else "libx264 (CPU)"

    def _nvenc_active(self) -> bool:
        if not self.nvenc_enabled:
            return False
        if self.nvenc_checked is None:
            import shutil
            import subprocess
            ffmpeg_exe = shutil.which("ffmpeg")
            if not ffmpeg_exe:
                try:
                    import imageio_ffmpeg
                    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
                except Exception:
                    return False
            r = subprocess.run([ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                                "-i", "color=size=256x256:duration=0.2", "-c:v", "h264_nvenc", "-f", "null", "-"],
                               capture_output=True)
            self.nvenc_checked = (r.returncode == 0)
            if not self.nvenc_checked:
                print("  WARNING: TK_NVENC=1 set but h264_nvenc self-test failed — falling back to libx264 (CPU).")
        return self.nvenc_checked

    def gpu_args(self, args: list[str], final: bool = False) -> list[str]:
        """Translate libx264 args to h264_nvenc when GPU encoding is active."""
        if "libx264" not in args:
            return [str(x) for x in args]
        if not self._nvenc_active():
            if final and "-maxrate" not in args:
                idx = args.index("libx264")
                return args[:idx + 1] + ["-maxrate", self.final_maxrate, "-bufsize", "15M"] + args[idx + 1:]
            return [str(x) for x in args]

        out, i = [], 0
        while i < len(args):
            if args[i] == "libx264":
                out.append("h264_nvenc")
            elif args[i] == "-preset" and i + 1 < len(args):
                out += ["-preset", "p4" if final else "p2"]
                i += 1
            elif args[i] == "-crf" and i + 1 < len(args):
                if final:
                    out += ["-rc", "vbr", "-cq", "25", "-b:v", self.final_bitrate, "-maxrate", self.final_maxrate, "-bufsize", "15M"]
                else:
                    out += ["-rc", "vbr", "-cq", "20", "-b:v", "0"]
                i += 1
            else:
                out.append(args[i])
            i += 1
        return out

    def ffmpeg_exe(self) -> str:
        import shutil
        exe = shutil.which("ffmpeg")
        if exe:
            return exe
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()

    def user_agent(self) -> str:
        import channel
        ua = re.sub(r"\W", "", channel.NAME) + "/1.0 (educational documentary videos"
        if self.contact_link:
            ua += f"; {self.contact_link}"
        ua += ")"
        return ua


# Global singleton
_SETTINGS: Settings | None = None


def get_settings() -> Settings:
    global _SETTINGS
    if _SETTINGS is None:
        _SETTINGS = Settings()
    return _SETTINGS


def reset_settings() -> Settings:
    """Force re-creation (useful for tests)."""
    global _SETTINGS
    _SETTINGS = Settings()
    return _SETTINGS


# Back-compat constants (deprecated - use get_settings())
import re

ROOT = get_settings().root
W, H, FPS = get_settings().width, get_settings().height, get_settings().fps
SW, SH = get_settings().shorts_width, get_settings().shorts_height
SR = get_settings().sample_rate
XF = get_settings().crossfade_frames
GAP = get_settings().scene_gap_sec
CARD = get_settings().chapter_card_sec
PRESET = get_settings().preset
CRF = get_settings().crf
FINAL_CRF = get_settings().final_crf
FINAL_BITRATE = get_settings().final_bitrate
FINAL_MAXRATE = get_settings().final_maxrate
BURN = get_settings().burn_subtitles
TEST = get_settings().test_mode
VOICE_HI = get_settings().voice_hi
VOICE_UR = get_settings().voice_ur
MUSIC_GAIN = get_settings().music_gain
AI_VOICE = VOICE_UR
UA = get_settings().user_agent()
