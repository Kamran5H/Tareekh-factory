# Explanation Videos Factory — Architecture & Onboarding Guide

## Overview

This is a complete automated pipeline for producing Urdu explainer documentaries for the YouTube channel **"Explanation Videos"**. The system transforms a topic idea into a finished 15-20 minute documentary with:

- Researched Urdu script with English subtitles
- Professional voice recording workflow
- AI transcription with exact subtitle generation
- Google Flow AI-generated visuals (12-16 images + 8-10 videos per episode)
- Wikimedia Commons/NASA real proof pictures
- 2.5D parallax animation render
- Custom background music with LUFS normalization
- YouTube-ready outputs (video, 3 Shorts, thumbnail, SRT subtitles, chapters)

---

## Directory Structure

```
G:\My Drive\Explanation Videos\          # Root (Google Drive synced)
├── START HERE.txt                       # Quick reference guide
├── 1 RECORD - laptop.bat                # Record on laptop (browser)
├── 1 RECORD - phone.bat                 # Record on phone
├── 2 and 3 - COLAB transcribe and render.ipynb  # Colab notebook
├── 4 DETAILS - after uploading.bat      # Post-upload metadata
├── AI HELP - script and Flow prompts (any AI).bat  # Universal AI helper
├── Flow pictures and videos\            # Google Flow outputs (manual)
│   └── evNNN\
│       ├── 01.jpg ... NN.mp4           # Flow outputs (16:9)
│       ├── PROMPTS.txt                 # 20-24 Flow prompts
│       ├── TRANSCRIPT.txt              # Human-readable transcript
│       └── transcript.json             # Structured transcript for Claude
├── Ready to Upload\                     # Rendered outputs
│   └── evNNN\
│       ├── evNNN.mp4                   # Main video (~8 Mbit/s)
│       ├── CHECK - preview.jpg         # 1 frame/10s contact sheet
│       ├── CHECK - report.txt          # QA report
│       ├── evNNN_subtitles_Urdu.srt
│       ├── evNNN_subtitles_English.srt
│       ├── evNNN_chapters.txt
│       ├── thumbnail.jpg
│       └── Shorts\                     # 3 vertical Shorts
├── Phone recordings\                    # Imported phone recordings
├── _factory\                            # Code & data (NOT synced to Drive as git)
│   ├── factory/                         # Core Python modules
│   │   ├── settings.py                 # Central configuration
│   │   ├── paths.py                    # Path resolution (Drive vs classic)
│   │   ├── v2.py                       # Main render engine (2200+ lines)
│   │   ├── render.py                   # Laptop render entry point
│   │   ├── listen.py                   # Transcription entry point
│   │   ├── transcribe.py               # Whisper transcription logic
│   │   ├── qa_report.py                # Visual QA reports
│   │   ├── font_validator.py           # Urdu glyph coverage check
│   │   ├── transcribe_quality.py       # WER/CER transcription metrics
│   │   ├── parallel_render.py          # Parallel scene rendering
│   │   ├── flow_validator.py           # Flow prompt validation
│   │   ├── loudness.py                 # LUFS loudness normalization
│   │   ├── validate_episodes.py        # Episode JSON schema validation
│   │   ├── validate_channel.py         # CHANNEL.txt validation
│   │   ├── paths.py                    # Path resolution
│   │   ├── channel.py                  # Channel config
│   │   ├── overlays.py                 # Title cards, maps, lower thirds
│   │   ├── music_synth.py              # Procedural music (experimental)
│   │   ├── music_pro.py                # Pro music tools
│   │   ├── mapanim.py                  # Animated maps
│   │   ├── parallax.py                 # 2.5D parallax effects
│   │   ├── covers.py                   # Thumbnail generation
│   │   ├── enhance.py                  # AI super-resolution
│   │   ├── ai_help.py                  # Universal AI helper
│   │   ├── flowprompts.py              # Flow prompt placement
│   │   ├── pics_only.py                # Picture check without render
│   │   ├── phone_pack.py               # Phone recording import
│   │   ├── record.py                   # Recording utilities
│   │   ├── record_web.py               # Web-based recording
│   │   ├── listen.py                   # Transcription
│   │   └── transcribe.py               # Whisper logic
│   ├── episodes\                        # Episode JSON files
│   │   ├── ev001.json
│   │   └── ev001_upload.txt
│   ├── images\                          # Downloaded/processed pictures
│   │   └── evNNN\
│   │       ├── 01a.jpg
│   │       ├── PICTURES_CHECK.jpg      # Visual QA contact sheet
│   │       └── SHOTLIST_evNNN.txt
│   ├── recordings\                      # Voice recordings
│   │   └── evNNN\
│   │       ├── 01.wav ... NN.wav
│   │       └── _text\                  # Whisper cache
│   ├── music\                           # Background music WAVs
│   │   ├── bed_calm.wav
│   │   ├── bed_epic.wav
│   │   ├── bed_tense.wav
│   │   ├── hit.wav
│   │   ├── riser.wav
│   │   ├── fill_a.wav
│   │   └── ...
│   ├── colab\                           # Colab notebook source
│   │   ├── Explanation_Videos_Colab.ipynb
│   │   └── make_notebook.py
│   ├── laptop tools\                    # Laptop-only TRANSCRIBE/RENDER
│   │   ├── 2 TRANSCRIBE on the laptop (slow).bat
│   │   └── 3 RENDER on the laptop (slow).bat
│   ├── skill\                           # Kilo/Cline skill definition
│   │   └── SKILL.md
│   ├── _old Tareekh Ki Kahani\          # Archived old channel work
│   ├── TOPICS_DONE.txt                  # Topic queue & history
│   ├── VIDEO_STATUS.txt                 # Video production status
│   ├── CHANNEL.txt                      # Channel identity
│   ├── PROMPT - Explanation Videos.txt  # Master prompt (writing rules)
│   ├── .env.example                     # Environment variables template
│   ├── pyproject.toml                   # Python project config
│   ├── .pre-commit-config.yaml          # Pre-commit hooks
│   ├── ARCHITECTURE.md                  # This file
│   └── tests\                           # Unit tests
│       ├── test_transcribe.py
│       ├── test_paths.py
│       ├── test_qa_report.py
│       ├── test_font_validator.py
│       └── test_v2_shots.py
```

---

## Data Flow

```
┌─────────────────┐
│  TOPIC IDEA     │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     episodes/evNNN.json + _upload.txt
│  SCRIPT (Claude) │ ──────────────────────────────────►
│  - Research     │
│  - Write script │
│  - 20-24 Flow   │
│    prompt plan  │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     recordings/evNNN/NN.wav
│  RECORD (Human)  │ ────────────────────────────►
│  - Laptop or    │
│    Phone        │
└────────┬────────┘
         │
         ▼
┌─────────────────────┐     Flow/evNNN/transcript.json + TRANSCRIPT.txt
│  TRANSCRIBE (Colab) │ ─────────────────────────────────────────────►
│  - Whisper v3-turbo │
│  - Word timestamps  │
│  - Added/skipped    │
└────────┬────────────┘
         │
         ▼
┌──────────────────────┐     Flow/evNNN/PROMPTS.txt + episode JSON updates
│  CHECK + SUBTITLES   │ ──────────────────────────────────────────────►
│  (Claude)            │
│  - Fact check       │
│  - Exact Urdu/En    │
│    subtitles        │
│  - 20-24 Flow       │
│    prompts          │
│  - Picture QA       │
└────────┬─────────────┘
         │
         ▼
┌─────────────────┐     Flow/evNNN/01.jpg ... NN.mp4
│  FLOW (Human)   │ ─────────────────────────────────►
│  - Google Flow  │
│  - Save outputs │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     Ready to Upload/evNNN/*.mp4, .srt, .jpg, .txt
│  RENDER (Colab) │ ─────────────────────────────────────────────►
│  - 2.5D parallax│
│  - Voice clean  │
│  - Music mix    │
│  - Subtitles    │
│  - Shorts       │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  UPLOAD (Human) │
│  - YouTube      │
│  - 4 DETAILS.bat│
└─────────────────┘
```

---

## Core Modules

### `settings.py` — Central Configuration
Single source of truth for all `TK_*` environment variables. Provides `Settings` dataclass with:
- Path resolution (Drive vs classic layout)
- Video/audio encoding parameters
- Font paths and Urdu test strings
- Whisper model selection
- NVENC GPU detection
- Methods: `font_dirs()`, `encoder_name()`, `gpu_args()`, `ffmpeg_exe()`, `user_agent()`

### `v2.py` — Main Render Engine (2200+ lines)
Orchestrates the entire render pipeline:
1. **Voice cleaning** — noise removal, EQ, compression, level matching
2. **Picture preparation** — 2x overscan, AI upscaling, cover2x
3. **Shot rendering** — zoom/pan animations via FFmpeg `zoompan`
4. **Overlay generation** — title cards, maps, lower thirds, watermarks
5. **Scene composition** — crossfades, overlays burned in
6. **Audio mixing** — voice + music + drums + risers + hits
7. **Final assembly** — concat scenes, mix master audio, loudnorm
8. **QA artifacts** — preview.jpg, report.txt, SRT subtitles, chapters

Key functions:
- `render_long(ep, data, out_video)` — Main entry point
- `norm_shots(si, sc)` — Normalize shot definitions
- `cover2x(src, dst)` — Prepare 2x overscan images
- `shot_clip(img2x, frames, motion, out)` — Render single zoom/pan clip
- `compose(clips, vis, overlays, out)` — Crossfade + overlay composition
- `build_master()` — Mix voice, music, drums, hits, risers
- `fetch_pictures()` — Download Wikimedia Commons images

### `transcribe.py` — Whisper Transcription
- Uses `faster-whisper` with `large-v3-turbo` (CUDA float16 on GPU)
- Caches results in `recordings/evNNN/_text/NN.json`
- Aligns heard words with script using `difflib.SequenceMatcher`
- Marks added words (speaker's own words) vs script words
- Outputs `transcript.json` with sentence-level timestamps

### `font_validator.py` — Urdu Glyph Coverage
- Comprehensive test string covering all Urdu character categories
- Validates font rendering via Pillow RAQM or HarfBuzz shaping
- Fail-fast before render if glyphs missing
- Auto-downloads Noto Naskh Arabic if needed

### `transcribe_quality.py` — WER/CER Metrics
- Word Error Rate and Character Error Rate per scene/sentence
- Confidence thresholds for quality gating
- Recommends re-record scenes exceeding thresholds
- JSON report saved to `_text/quality_report.json`

### `parallel_render.py` — Concurrent Scene Rendering
- `ThreadPoolExecutor` with configurable workers (default: min(CPU, 4))
- Renders independent scenes in parallel
- Progress callback for ETA display
- Composes final video from scene clips

### `flow_validator.py` — Flow Prompt Validation
- Parses `PROMPTS.txt` headers: `=== NN | TYPE | scene S | sentence J | when you say: ...`
- Validates scene/sentence exist in episode JSON
- Checks no duplicate flow numbers
- Enforces Scene 1 Sentence 1 = VIDEO
- Warns on adjacent VIDEO prompts, count limits

### `loudness.py` — LUFS Normalization (EBU R128)
- Two-pass FFmpeg `loudnorm` filter
- Targets: -16 LUFS integrated, -1.5 dBTP true peak, 9 LU LRA
- `normalize_master_audio()` — Ducks music under voice with sidechain compression
- Per-file and master bus normalization

### `qa_report.py` — Visual Quality Reports
- `PICTURES_CHECK.jpg` — Contact sheet of all real pictures with metadata
- `CHECK - preview.jpg` — 1 frame per 10 seconds with timestamps
- `CHECK - report.txt` — Length, bitrate, Flow usage, motion check, short shots

---

## Environment Variables

All configurable via `TK_*` environment variables (see `.env.example`):

| Variable | Default | Description |
|----------|---------|-------------|
| `TK_WORK` | `factory/_work` | Fast scratch directory (SSD) |
| `TK_NVENC` | `0` | Enable h264_nvenc GPU encoding |
| `TK_PRESET` | `veryfast` | FFmpeg preset |
| `TK_CRF` | `19` | Single-shot CRF |
| `TK_FINAL_CRF` | `23` | Final video CRF |
| `TK_FINAL_BITRATE` | `7.5M` | Target bitrate |
| `TK_BURN` | `` | Burn subtitles: `ur`, `ur,en` |
| `TK_TEST` | `0` | Silent test mode |
| `TK_VOICE` | `hi-IN-MadhurNeural` | Hindi TTS voice |
| `TK_VOICE_UR` | `ur-PK-AsadNeural` | Urdu TTS voice |
| `TK_MUSIC` | `0.55` | Music gain |
| `TK_WHISPER` | `large-v3-turbo` | Whisper model |
| `TK_TRANSCRIBE` | `1` | Enable transcription |
| `TK_PARALLAX` | `1` | Enable 2.5D parallax |
| `TK_ZOOM` | `0.34` | Zoom amount per shot |
| `TK_SPLIT` | `5.5` | Split long shots threshold (sec) |
| `TK_ALLOW_MISSING_FLOW` | `1` | Allow missing Flow outputs |

---

## Development Workflow

### Setup
```bash
cd G:\My Drive\Explanation Videos\_factory
python -m pip install -e ".[dev]"
pre-commit install
```

### Run Tests
```bash
pytest tests/ -v
```

### Lint & Format
```bash
ruff check factory/ tests/
ruff format factory/ tests/
```

### Type Check (optional)
```bash
pyright factory/
mypy factory/
```

### Validate Episodes
```bash
python -m factory.validate_episodes
python -m factory.validate_channel
```

### Add New Episode (Claude)
```
NEXT VIDEO
# or
VIDEO ON: <topic>
```

### Transcription Quality Check
```bash
python -m factory.transcribe_quality ev001
```

### Flow Prompt Validation
```bash
python -m factory.flow_validator ev001
```

### Picture Check Only (no render)
```bash
python factory/pics_only.py ev001
```

---

## Adding a New Topic

1. **Check `TOPICS_DONE.txt`** — Ensure topic not already used
2. **Say `NEXT VIDEO` or `VIDEO ON: <topic>`** to Claude
3. **Claude writes** `episodes/evNNN.json` + `episodes/evNNN_upload.txt`
4. **Record** — Double-click `1 RECORD - laptop.bat` (or phone)
5. **Transcribe** — Open Colab, run Box 1 START + Box 2 TRANSCRIBE
6. **Check** — Tell Claude `transcribed evNNN`
7. **Claude validates** transcription, writes exact subtitles + Flow prompts
8. **Flow** — Paste each prompt into Google Flow, save as `01.jpg`...`NN.mp4`
9. **Render** — Colab Box 3 RENDER (tick MAKE_AGAIN if re-rendering)
10. **QA** — Watch `Ready to Upload/evNNN/` locally, check `CHECK - preview.jpg`
11. **Upload** — Manual YouTube Studio upload, then `4 DETAILS - after uploading.bat`

---

## Safety & Quality Gates

### Hard Rules (Never Break)
- **Balochistan**: Neutral landscapes only — no BLA flags/militant imagery
- **Flow prompts**: No blood, wounds, injured children, flags, living politicians' faces
- **Islamic history**: No faces of Prophet ﷺ, family, companions
- **Sources**: Every fact must have a verifiable source
- **No Shutterstock**: Wikimedia Commons/NASA/museum open-access only

### Quality Gates (Dec 2026 Feedback)
1. **Opening (0:00-1:00)**: Attractive, shocking, suspenseful, visually perfect
2. **Scene 1 Sentence 1**: MUST have strongest Flow VIDEO (no photo/map first)
3. **Cohesion**: Every picture/shot matches its sentence exactly (16:9)
4. **Pre-render QA**: Run `pics_only.py` → inspect `PICTURES_CHECK.jpg` manually

---

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Urdu text shows boxes | Run `python -m factory.font_validator` — download Noto font |
| Whisper download fails | Set `HF_ENDPOINT=https://hf-mirror.com` |
| NVENC not working on Colab | Ensure T4 GPU selected, `TK_NVENC=1` |
| Render too slow on laptop | Use Colab; laptop tools are fallback only |
| Flow outputs missing | `TK_ALLOW_MISSING_FLOW=1` or re-run Flow |
| Audio sync issues | Check `TK_PAUSE_MAX` and crossfade frames `XF=15` |
| Git worktree issues | Use `git --git-dir=D:\Explanation-Videos.git` |

---

## Extending the System

### Add New Music Bed
1. Add `bed_<mood>.wav` to `music/`
2. Register in `v2.py` music loading logic

### Add New Overlay Type
1. Add function to `overlays.py`
2. Call from `render_long()` overlay preparation

### Add New Shot Type
1. Extend `norm_shots()` in `v2.py`
2. Handle in `render_long()` shot rendering loop

### Custom Whisper Model
Set `TK_WHISPER=medium` or `small` for faster CPU transcription

---

## License & Attribution

- **Code**: Internal use only (Kamran's channel)
- **Music**: Original compositions (in `music/`)
- **Images**: Wikimedia Commons (CC-BY/CC0/public domain) — credits in `evNNN_picture_credits.txt`
- **Fonts**: Noto Naskh Arabic (OFL), Jameel Noori Nastaleeq (free web font)
- **Whisper**: OpenAI (MIT license via faster-whisper)

---

## Contact

For questions about the pipeline, refer to:
- `START HERE.txt` — Quick reference
- `PROMPT - Explanation Videos.txt` — Writing rules
- `SKILL.md` — AI assistant skill definition
- This document — Architecture & onboarding