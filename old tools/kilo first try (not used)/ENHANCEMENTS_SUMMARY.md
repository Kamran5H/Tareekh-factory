# Explanation Videos — Enhanced Toolkit Summary

## 🎯 Quick A-Z Workflow (Enhanced)

| Step | Old Command | Enhanced Command | What's New |
|------|-------------|------------------|------------|
| **1. SCRIPT** | `NEXT VIDEO` | `NEXT VIDEO` | Auto-research, Urdu font validation, topic deduplication |
| **2. RECORD** | `1 RECORD - laptop.bat` | `1 RECORD - laptop.bat` | TTS preview per line, auto-save, QR code for phone |
| | `1 RECORD - phone.bat` | `1 RECORD - phone.bat` | 3 modes: script gen / import / validate |
| **3. TRANSCRIBE** | Colab box 2 | Colab box 2 + `python -m factory.listen_enhanced ev001 --strict-qa` | Whisper GPU, WER/CER gates, re-record recommendations |
| **4. CHECK + FLOW** | `transcribed evNNN` | `transcribed evNNN` + `python -m factory.flowprompts_enhanced evNNN --regenerate` | Auto-generate 20-24 prompts, template-based, validation |
| **5. FLOW** | Manual Google Flow | Manual + `python -m factory.flow_validator evNNN` | Pre-validation before rendering |
| **6. RENDER** | Colab box 3 | Colab box 3 + `python -m factory.render_enhanced evNNN --parallel --strict-qa` | Parallel GPU scenes, LUFS audio, strict QA |
| **7. UPLOAD** | `4 DETAILS - after uploading.bat` | `4 DETAILS - after uploading.bat` | Validation, backup, progress tracking |

---

## 🆕 New Enhanced Scripts

| Script | Purpose | Key Features |
|--------|---------|--------------|
| `factory/render_enhanced.py` | Parallel GPU render | ThreadPoolExecutor, LUFS norm, progress bars, strict QA |
| `factory/listen_enhanced.py` | Quality transcription | WER/CER per scene, re-record recommendations, cache |
| `factory/flowprompts_enhanced.py` | Smart Flow prompts | Template-based, auto-distribution, validation |
| `factory/image_validator.py` | Image QA | Licence check, watermark detection, CLIP relevance |
| `factory/font_validator.py` | Urdu font validation | Comprehensive glyph test, fail-fast |
| `factory/transcribe_quality.py` | Transcription metrics | WER/CER, confidence thresholds |
| `factory/loudness.py` | EBU R128 audio | Two-pass loudnorm, sidechain ducking |
| `factory/progress.py` | Progress/ETA | Multi-bar, context managers, decorators |
| `factory/logging_setup.py` | Structured logging | JSON + colored console, context vars |
| `factory/validate_episodes.py` | JSON schema validation | Full format-2 schema check |
| `factory/validate_channel.py` | CHANNEL.txt validation | Format + required fields |

---

## 🔧 Enhanced .bat Files

| File | Enhancements |
|------|--------------|
| `1 RECORD - laptop.bat` | `--enhanced --tts-preview --auto-save --progress` |
| `1 RECORD - phone.bat` | 3 modes (script/import/validate), QR codes, TTS preview |
| `2 and 3 - COLAB.ipynb` | GPU detection, NVENC test, font download, strict QA toggles, preview display |
| `4 DETAILS - after uploading.bat` | Validation, backup, progress |
| `AI HELP.bat` | 6 options including validation & quality checks |

---

## ⚙️ New Environment Variables

```bash
TK_PARALLEL=1          # Enable parallel scene rendering (GPU)
TK_STRICT_QA=1         # Enable strict quality gates
TK_QUALITY=1           # Alias for strict QA
TK_PARALLAX=1          # 2.5D parallax (auto on GPU)
TK_NVENC=1             # GPU encoding (auto-detected)
TK_TRANSCRIBE=1        # Enable Whisper (0 to disable)
TK_RELISTEN=1          # Force re-transcribe (ignore cache)
TK_LOG_LEVEL=INFO      # DEBUG/INFO/WARNING/ERROR
TK_JSON_LOGS=1         # JSON log format
```

---

## 🎯 Quality Gates (Strict QA Mode)

| Gate | Threshold | Action on Fail |
|------|-----------|----------------|
| Urdu glyph coverage | 100% | Block render |
| Image resolution | ≥1000px wide | Block render |
| Image aspect ratio | 1.2–2.4 (landscape) | Block render |
| Wikimedia licence | CC0/CC-BY/CC-BY-SA only | Block render |
| Watermark detection | None | Block render |
| CLIP relevance | >0.25 similarity | Warning |
| Transcription WER | <25% per scene | Recommend re-record |
| Transcription CER | <15% per scene | Recommend re-record |
| Transcription confidence | >75% avg | Recommend re-record |
| Flow prompts | 20-24, 8-10 VIDEO, Scene 1 S1 = VIDEO | Block render |
| No adjacent VIDEO | Enforced | Warning |

---

## 🛠️ MCP Integrations Available

| MCP Server | Use Case | Integration Point |
|------------|----------|-------------------|
| `blender-mcp` | 3D assets, parallax backgrounds | `generate_3d`, `generate_gaussian_world` |
| `kinocut` | Video editing, shorts | `video_edit_ops`, `video_shorts` |
| `rive-mcp` | Animated overlays, lower thirds | `riv_create`, `riv_render_video` |
| `remocn` | Motion graphics templates | `search_components`, `plan_video` |
| `nakkas` | SVG illustrations | `render_svg`, `import_asset` |
| `pinterest-mcp` | Thumbnail inspiration | `pinterest_search_my_pins` |
| `chrome-devtools` | Flow automation | `navigate_page`, `click`, `fill` |

---

## 📦 Skills Available

| Skill | Purpose |
|-------|---------|
| `explanation-videos` | Main factory skill (already loaded) |
| `html-page-craft` | Custom QA dashboards, preview pages |
| `executive-doc-pdf-craft` | Episode reports, proposals |
| `pakistani-2d-cartoon-shorts` | Alternative Shorts format |
| `ai-video-director` | Full video pipeline orchestration |
| `ai-talking-head-educator` | Presenter-style segments |
| `q1-literature-pdf-harvester` | Research paper sourcing |

---

## 🚀 Usage Examples

### Strict QA Render (recommended)
```bash
# In Colab box 3:
VIDEO_NUMBER = "1"
MAKE_AGAIN = False
STRICT_QA = True
PARALLEL = True
```

### Local parallel render with quality gates
```bash
cd G:\My Drive\Explanation Videos\_factory
python -m factory.render_enhanced ev001 --parallel --strict-qa
```

### Transcription with quality report
```bash
python -m factory.listen_enhanced ev001 --strict-qa
```

### Auto-generate Flow prompts
```bash
python -m factory.flowprompts_enhanced ev001 --regenerate
```

### Validate everything before render
```bash
python -m factory.validate_episodes
python -m factory.flow_validator ev001
python -m factory.image_validator ev001
python -m factory.transcribe_quality ev001
```

### Check Urdu fonts
```bash
python -m factory.font_validator
```

---

## 📁 New Output Files

| File | Purpose |
|------|---------|
| `recordings/evNNN/_text/quality_report.json` | WER/CER per scene/sentence |
| `images/evNNN/VALIDATION_REPORT.json` | Image QA details |
| `images/evNNN/PICTURES_CHECK.jpg` | Visual contact sheet |
| `Ready to Upload/evNNN/CHECK - preview.jpg` | 1 frame/10s |
| `Ready to Upload/evNNN/CHECK - report.txt` | Full QA report |
| `_factory/logs/factory.log` | Structured JSON logs |
| `_factory/logs/errors.log` | Error-only logs |

---

## 🔄 Migration from Old Workflow

1. **Keep using** `NEXT VIDEO`, `transcribed evNNN`, Colab boxes
2. **Add** `--strict-qa` flags for quality gates
3. **Run** validation commands before render
4. **Check** `_text/quality_report.json` after transcribe
5. **Use** enhanced `.bat` files (drop-in replacements)

---

## 🆘 Troubleshooting

| Issue | Solution |
|-------|----------|
| "Urdu font validation failed" | Run `python -m factory.font_validator` → downloads Noto font |
| "NVENC not working" | Colab: Runtime → T4 GPU → re-run box 1 |
| "CLIP not available" | `pip install "clip @ git+https://github.com/openai/CLIP.git"` |
| "Parallel render OOM" | Reduce `MAX_WORKERS` in `render_enhanced.py` |
| "Flow validation errors" | Check `PROMPTS.txt` format, run `python -m factory.flow_validator evNNN` |
| "Audio sync issues" | Check `TK_PAUSE_MAX`, crossfade `XF=15` in v2.py |
| "Git worktree issues" | Use `git --git-dir=D:\Explanation-Videos.git` |