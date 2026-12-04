---
name: tareekh-ki-kahani
description: Make Urdu history/knowledge documentaries for the YouTube channel "Tareekh Ki Kahani" (Sibghat Ullah's channel; Kamran records/edits) - researched Urdu script with punch lines, own-voice recording, exact Urdu transcript + English subtitles, 20 Google Flow prompts (15 images + 5 videos), real Wikipedia/NASA/museum proof pictures, render on Google Colab with voice cleanup and music. Use when the user says NEXT VIDEO, VIDEO ON <topic>, "transcribed tkNNN", "flow done", "render", Colab, or asks about the Tareekh factory, its scripts, subtitles, Flow prompts or videos.
---

# Tareekh Ki Kahani - video factory

Everything lives in Google Drive: `G:\My Drive\Tareekh Ki Kahani\` on the laptop
(= `/content/drive/MyDrive/Tareekh Ki Kahani` on Colab). Shared with Sibghat / friends by sharing that Drive folder.
- Top level = only working things: `1 RECORD - laptop.bat`, `1 RECORD - phone.bat`,
  `2 and 3 - COLAB transcribe and render.ipynb`, `4 DETAILS - after uploading.bat`, `START HERE.txt`, and the folders
  `Flow pictures and videos\` (= FLOW FOLDER), `Phone recordings\`, `Ready to Upload\`.
- `_factory\` = code and data (no .git inside, Drive must not sync git): `factory\` code (`paths.py` decides the
  folders: Drive layout when `START HERE.txt` sits next to `_factory`, else plain repo layout `Flow\`, `factory\_work`),
  `episodes\`, `images\`, `recordings\`, `music\`, `TOPICS_DONE.txt`, `VIDEO_STATUS.txt`, `colab\` (notebook source),
  `laptop tools\` (same TRANSCRIBE/RENDER on the laptop, slow).
- Git: `git --git-dir=D:\Tareekh-factory.git` (core.worktree = the Drive `_factory`). Branch `flow-workflow`.
  Remotes: `origin` = sibghattranslator/Tareekh-factory (read-only for Kamran), `mine` = Kamran5H/Tareekh-factory.
  Never push without the user's yes.
- ALL writing rules (language, hook, research, safety, JSON format, Flow prompt format) are in
  `_factory\PROMPT - Tareekh Ki Kahani.txt`. Read it in full before any script, check or prompt work. It wins over memory.

Talk to the user in simple English or Urdu (never Hindi/Devanagari script), short, beginner friendly.
Claude cannot press Run in Colab: the user runs the boxes; Claude reads the results from Drive.

## Step 1 - "NEXT VIDEO" / "VIDEO ON <topic>": the script
1. Read `TOPICS_DONE.txt` (NEXT line = number). Topic must be new (history, surgery, heroes, soldiers, doctors,
   jungles, places, books, wonders of the universe ...).
2. Research on the web first (sources for every fact). Write parts A-L of the master prompt.
3. Save `episodes\tkNNN.json` (format 2, structure of `episodes\tk015.json`) and `episodes\tkNNN_upload.txt`.
   Check the JSON parses and every scene has len(subtitle_en) == number of Urdu sentences (split on ۔ ؟ ! ?).
4. Update `TOPICS_DONE.txt` and `VIDEO_STATUS.txt`. Commit (git-dir above; no push unless asked).
5. Tell him: record with `1 RECORD - laptop.bat` (or phone), then Colab box 1 START + box 2 TRANSCRIBE.

## Step 4 - "transcribed tkNNN": check, exact subtitles, Flow prompts
1. Read `Flow pictures and videos\tkNNN\transcript.json` (stamps, missing_scenes, sentences: scene, sentence, start,
   said, added, script, skipped) and the scene JSON.
2. FACT CHECK every sentence, hardest on `added` words. Report wrong lines (scene.sentence, what he said, correct
   wording, source) and which scenes to re-record. Missing scenes must be recorded first.
3. Write per scene `"spoken_ur"`, `"spoken_en"` (one string per script sentence, "" = automatic) and
   `"spoken_for"` = transcript.json stamps[scene] (recording size; a re-recorded scene then falls back to automatic).
   spoken_ur = his exact words, fixing only Whisper spelling. spoken_en = faithful English of exactly that Urdu.
   WRONG WORD OR FACT SPOKEN: subtitles (Urdu + English), prompts and visuals show the CORRECT version, never the
   spoken mistake (never leave it "" = automatic). Still list it so he can re-record. Do not change narration_ur.
4. Write `Flow pictures and videos\tkNNN\PROMPTS.txt`: 20 prompts (15 IMAGE + 5 VIDEO), master-prompt format,
   "when you say: <his first Urdu words>", spread evenly, videos never adjacent, videos on sentences of 5-10 s,
   prefer sentences with no shot yet. Details true to the sources. No gore, no injured children.
5. Add `{"flow": N, "at": S}` after the existing shots with at <= S. Keep maps, cards, real proof pictures. Commit.
6. Tell him: make the 20 in Google Flow, save as `01.jpg ... 20.mp4` in that folder, then Colab box 3 RENDER.

## QUALITY RULES (user feedback on tk015, Dec 2026 - always apply)
1. OPENING (first 30-60 s): attractive, shocking, full of suspense, perfect visuals. Put Flow videos/images there;
   no weak Wikipedia photos, magazine covers or maps as the first shots.
2. Whole video cohesive and organised: every picture, Flow shot and card matches its sentence and fits 16:9.
3. Real pictures: only where an exact, landscape, historical picture exists; prefer "url" to a specific Commons
   file over a loose "search" (lead images are often wrong: magazine covers, modern skylines, military photos,
   animals, graphic medical photos). Never a photo that contradicts the facts (e.g. coins for "shekel").
4. BEFORE telling him to render: run `TK_ALLOW_MISSING_FLOW=1 python factory/pics_only.py tkNNN` on the laptop,
   LOOK at every downloaded real picture in `images\tkNNN\` (and SHOTLIST), and add `"skip": true` or fix the
   url for every one that is wrong, odd, modern, graphic or portrait-shaped where it would look strange.

## Step 6 - after RENDER
- RENDER stops (renders nothing) if a Flow number is missing, and names the numbers.
- Check `Ready to Upload\tkNNN\`: video, `Shorts\`, thumbnail, Urdu + English .srt, chapters, what_you_said, and
  `_factory\images\tkNNN\SHOTLIST_tkNNN.txt` (wrong real picture: fix `search` or add `"skip": true`, then box 3 with
  MAKE_AGAIN ticked).
- Upload is by hand, then `4 DETAILS - after uploading.bat` (YouTube "altered content" is set automatically when Flow
  shots are used: `factory\upload_settings.txt ai_label=auto`).

## Factory facts (verified 4 Dec 2026)
- AI HELP (top-level bat -> `factory/ai_help.py`): lets him do steps 1 and 4 with any AI chat: copies a full request
  (master prompt + example JSON / transcript) to the clipboard, then SAVE reads the copied answer: episode JSON +
  upload file, PROMPTS.txt (headers `=== NN | IMAGE | scene S | sentence J | ...`) and {"spoken": {"S.J": [ur, en]}} fixes.
  `factory/flowprompts.py` places Flow shots from PROMPTS.txt headers (RENDER also does it if none are placed).
  Always write PROMPTS headers WITH "sentence J".
- Colab notebook (source `colab\Tareekh_Ki_Kahani_Colab.ipynb`, copy at the top level): box 1 mounts Drive, pip installs,
  tests NVENC (TK_NVENC=1 -> `v2.gpu_args` turns libx264 into h264_nvenc), work folder TK_WORK=/content/work.
  Box 2 = `factory/listen.py`, box 3 = `factory/render.py`. Whisper uses CUDA float16 when a GPU exists.
- `listen.py` cleans each recording exactly like render, faster-whisper large-v3-turbo, cache in
  `recordings\tkNNN\_text\NN.json` (render reuses it; TK_RELISTEN=1 ignores it).
- Flow outputs are copied to `images\tkNNN\<scene><letter>.*` at render time (`v2.take_flow`); a newer Flow file makes
  RENDER redo the video. Flow videos are slowed up to 1.6x, then the last frame is held. Two shots with the same "at":
  the first stays "secs" seconds (default 2).
- Real pictures: English Wikipedia lead image of the "search" article, free licences only. Never Shutterstock.
- Env settings: TK_MUSIC, TK_ZOOM, TK_SPLIT, TK_PAUSE_MAX, TK_BURN, TK_WHISPER, TK_ALLOW_MISSING_FLOW=1, TK_TEST=1.
- KeZee Fun Studio (2D animation) is stopped; only ideas were reused (Drive as shared store, Colab for heavy work).
  Its private files (channel IDs, publishing) never go into this repo. Blender 2.5D parallax = possible later phase.
- Never touch finished episodes; change only what is needed; test before saying it works.
