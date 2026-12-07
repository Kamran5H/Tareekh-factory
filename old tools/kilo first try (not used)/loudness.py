"""LUFS loudness normalization for music and voice.
Uses FFmpeg's loudnorm filter (EBU R128 compliant) for consistent audio levels.
"""
import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from settings import get_settings


@dataclass
class LoudnessMetrics:
    """Measured loudness metrics from FFmpeg loudnorm."""
    input_i: float      # Integrated loudness (LUFS)
    input_tp: float     # True peak (dBTP)
    input_lra: float    # Loudness range (LU)
    input_thresh: float # Threshold (LUFS)
    target_offset: float # Offset needed to reach target (LU)

    @classmethod
    def from_ffmpeg_output(cls, output: str) -> "LoudnessMetrics":
        """Parse FFmpeg loudnorm output (second pass JSON)."""
        # Find JSON block in output
        start = output.find("{")
        end = output.rfind("}") + 1
        if start >= 0 and end > start:
            data = json.loads(output[start:end])
            return cls(
                input_i=data.get("input_i", -70.0),
                input_tp=data.get("input_tp", -99.0),
                input_lra=data.get("input_lra", 0.0),
                input_thresh=data.get("input_thresh", -70.0),
                target_offset=data.get("target_offset", 0.0),
            )
        return cls(-70.0, -99.0, 0.0, -70.0, 0.0)


# Target loudness standards
TARGET_LUFS = -16.0      # Integrated loudness target (YouTube recommends -14 to -16 LUFS)
TARGET_TP = -1.5         # True peak target (dBTP)
TARGET_LRA = 9.0         # Loudness range target (LU)


def measure_loudness(input_path: Path) -> LoudnessMetrics:
    """Run first pass of loudnorm to measure loudness without modifying audio."""
    settings = get_settings()
    ffmpeg = settings.ffmpeg_exe()

    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-i", str(input_path),
        "-af", f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA}:print_format=json",
        "-f", "null", "-"
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg loudnorm measurement failed: {result.stderr}")

    # Output contains JSON on stderr
    return LoudnessMetrics.from_ffmpeg_output(result.stderr)


def normalize_loudness(
    input_path: Path,
    output_path: Path,
    measured: LoudnessMetrics | None = None,
) -> Path:
    """Apply loudnorm normalization using measured values (two-pass)."""
    settings = get_settings()
    ffmpeg = settings.ffmpeg_exe()

    if measured is None:
        measured = measure_loudness(input_path)

    # Build filter with measured values for accurate second pass
    filter_str = (
        f"loudnorm=I={TARGET_LUFS}:TP={TARGET_TP}:LRA={TARGET_LRA}"
        f":measured_I={measured.input_i:.2f}"
        f":measured_TP={measured.input_tp:.2f}"
        f":measured_LRA={measured.input_lra:.2f}"
        f":measured_thresh={measured.input_thresh:.2f}"
        f":offset={measured.target_offset:.2f}"
        f":linear=true:print_format=summary"
    )

    cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
        "-i", str(input_path),
        "-af", filter_str,
        "-c:a", "pcm_s24le",  # High quality intermediate
        str(output_path)
    ]

    result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

    if result.returncode != 0:
        raise RuntimeError(f"FFmpeg loudnorm normalization failed: {result.stderr}")

    return output_path


def normalize_audio_file(
    input_path: Path,
    output_path: Path | None = None,
    target_lufs: float = TARGET_LUFS,
) -> Path:
    """Convenience function: measure and normalize in one call."""
    if output_path is None:
        output_path = input_path.with_stem(input_path.stem + "_norm")

    measured = measure_loudness(input_path)
    print(f"  Loudness: {measured.input_i:.1f} LUFS, TP: {measured.input_tp:.1f} dBTP, LRA: {measured.input_lra:.1f} LU")

    if abs(measured.input_i - target_lufs) < 0.5 and measured.input_tp <= TARGET_TP:
        print("  Already at target loudness, copying")
        import shutil
        shutil.copy2(input_path, output_path)
        return output_path

    return normalize_loudness(input_path, output_path, measured)


def normalize_master_audio(
    voice_path: Path,
    music_path: Path,
    output_path: Path,
    voice_target_lufs: float = -16.0,
    music_target_lufs: float = -22.0,  # Music quieter than voice
    music_gain_db: float = 0.0,
) -> Path:
    """Normalize and mix voice + music with proper loudness balance.
    
    Voice is normalized to voice_target_lufs.
    Music is normalized to music_target_lufs + music_gain_db.
    Then mixed with voice as priority (ducking music under voice).
    """
    settings = get_settings()
    ffmpeg = settings.ffmpeg_exe()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)

        # Normalize voice
        voice_norm = tmp / "voice_norm.wav"
        normalize_audio_file(voice_path, voice_norm, voice_target_lufs)

        # Normalize music
        music_norm = tmp / "music_norm.wav"
        normalize_audio_file(music_path, music_norm, music_target_lufs + music_gain_db)

        # Mix with sidechain compression (duck music under voice)
        # Using FFmpeg's sidechaincompress filter
        filter_complex = (
            f"[1:a]volume={10**(music_gain_db/20):.3f}[music_adj];"
            f"[0:a][music_adj]sidechaincompress=threshold=0.003:ratio=20:attack=5:release=100:makeup=1[out]"
        )

        cmd = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-i", str(voice_norm),
            "-i", str(music_norm),
            "-filter_complex", filter_complex,
            "-map", "[out]",
            "-c:a", "pcm_s24le",
            str(output_path)
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)

        if result.returncode != 0:
            # Fallback: simple mix without sidechain
            print(f"  Sidechain failed, using simple mix: {result.stderr[:200]}")
            cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(voice_norm),
                "-i", str(music_norm),
                "-filter_complex",
                "[0:a][1:a]amix=inputs=2:duration=first:dropout_transition=0,volume=1.0",
                "-c:a", "pcm_s24le",
                str(output_path)
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
            if result.returncode != 0:
                raise RuntimeError(f"Audio mixing failed: {result.stderr}")

    # Final loudnorm pass on mixed audio
    final_output = output_path.with_stem(output_path.stem + "_final")
    normalize_audio_file(output_path, final_output, voice_target_lufs)
    final_output.replace(output_path)

    return output_path


def get_audio_duration(path: Path) -> float:
    """Get audio duration in seconds using ffprobe."""
    settings = get_settings()
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        # Try alongside ffmpeg
        ffmpeg = settings.ffmpeg_exe()
        ffprobe = str(Path(ffmpeg).parent / "ffprobe")
        if not Path(ffprobe).exists():
            ffprobe = "ffprobe"

    cmd = [
        ffprobe, "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", str(path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return float(result.stdout.strip())
    return 0.0


def loudnorm_filter_string(
    target_lufs: float = TARGET_LUFS,
    target_tp: float = TARGET_TP,
    target_lra: float = TARGET_LRA,
    measured: LoudnessMetrics | None = None,
) -> str:
    """Generate loudnorm filter string for use in complex filter graphs."""
    if measured:
        return (
            f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}"
            f":measured_I={measured.input_i:.2f}"
            f":measured_TP={measured.input_tp:.2f}"
            f":measured_LRA={measured.input_lra:.2f}"
            f":measured_thresh={measured.input_thresh:.2f}"
            f":offset={measured.target_offset:.2f}"
            f":linear=true"
        )
    else:
        return f"loudnorm=I={target_lufs}:TP={target_tp}:LRA={target_lra}:linear=true"


import shutil

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python loudness.py <input.wav> [output.wav]")
        sys.exit(1)

    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None

    if not input_path.exists():
        print(f"File not found: {input_path}")
        sys.exit(1)

    result = normalize_audio_file(input_path, output_path)
    print(f"Normalized: {result}")
