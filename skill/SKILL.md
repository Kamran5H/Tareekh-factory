---
name: tareekh-ki-kahani
description: Make Urdu history documentaries for the YouTube channel "Tareekh Ki Kahani" (Sibghat Ullah's channel; Kamran records/edits) - researched Urdu script with punch lines, own-voice recording, exact Urdu transcript + English subtitles, 20 Google Flow prompts (15 images + 5 videos), real Wikipedia/NASA/museum proof pictures, render with voice cleanup and music. Use when the user says NEXT VIDEO, VIDEO ON <topic>, "transcribed tkNNN", "flow done", "render", or asks about the Tareekh factory, its scripts, subtitles, Flow prompts or videos.
---

# Tareekh Ki Kahani - video factory

Factory folder (shared with Sibghat, Kamran and Claude): `D:\Shared_Folder\Tareekh Ki Kahani\`
- Top level = only working things: `1 RECORD - laptop.bat`, `1 RECORD - phone.bat`, `2 TRANSCRIBE.bat`, `3 RENDER.bat`,
  `4 DETAILS - after uploading.bat`, `UPDATE.bat`, `START HERE.txt`, and the folders `Flow`, `Phone recordings`,
  `Ready to Upload` (these three are junctions into `_factory`).
- `_factory\` = the git repo (github.com/sibghattranslator/Tareekh-factory, branch `flow-workflow`): code in `factory\`,
  scripts in `episodes\`, downloaded pictures in `images\`, recordings in `recordings\`, music in `music\`,
  queue in `TOPICS_DONE.txt`, status in `VIDEO_STATUS.txt`.
- ALL writing rules (language, hook, research, safety, JSON format, Flow prompt format) are in
  `_factory\PROMPT - Tareekh Ki Kahani.txt`. Read it in full before any script, check or prompt work. It wins over memory.

Talk to the user in simple English or Urdu (never Hindi/Devanagari script), short and direct.

## Step 1 - "NEXT VIDEO" / "VIDEO ON <topic>": the script
1. Read `TOPICS_DONE.txt` (NEXT line = number). Topic must be new.
2. Research on the web first (sources for every fact). Write parts A-L of the master prompt.
3. Save `episodes\tkNNN.json` (format 2, structure of `episodes\tk015.json`) and `episodes\tkNNN_upload.txt`
   (exactly the headings of `tk015_upload.txt`). Check the JSON parses and every scene has
   len(subtitle_en) == number of Urdu sentences (split on ۔ ؟ ! ?).
4. Update `TOPICS_DONE.txt` and `VIDEO_STATUS.txt`. Commit in `_factory` (do not push unless asked).
5. Tell him: record with `1 RECORD - laptop.bat` (or phone), then run `2 TRANSCRIBE.bat`.

## Step 4 - "transcribed tkNNN": check, exact subtitles, Flow prompts
1. Read `Flow\tkNNN\transcript.json` (sentences: scene, sentence, start, said, added, script, skipped) and the scene JSON.
2. FACT CHECK every sentence, hardest on `added` words. Report wrong lines (scene.sentence, what he said, correct
   wording, source) and which scenes to re-record. Missing scenes (`missing_scenes`) must be recorded first.
3. Write per scene `"spoken_ur"` and `"spoken_en"`: one string per script sentence (same count as narration_ur
   sentences, "" for skipped). spoken_ur = his exact words, fixing only Whisper spelling (names as in the script).
   spoken_en = faithful natural English of exactly that Urdu. These drive both .srt files
   (`factory\transcribe.py` cues()). Do not change narration_ur.
4. Write `Flow\tkNNN\PROMPTS.txt`: 20 prompts (15 IMAGE + 5 VIDEO), format of the master prompt, each tied to the exact
   words he said ("when you say: ..."), spread evenly by the `start` times over the whole video, videos never adjacent,
   videos on sentences of 5-10 s. Details true to the sources (era, clothes, buildings, landscape).
5. Add the shots to the scenes: `{"flow": N, "at": S}`. Where a real person/place/object/paper is named, put the real
   proof picture first on the same sentence: `{"search": "<exact English Wikipedia article>", "at": S, "secs": 2}`.
   Keep shots in sentence order. Keep existing maps and cards. Commit.
6. Tell him: make the 20 in Google Flow, save as `Flow\tkNNN\01.jpg ... 20.mp4`, then `3 RENDER.bat`.

## Step 6 - after RENDER
- RENDER stops (renders nothing) if a Flow number is missing, and names the numbers.
- Check `Ready to Upload\tkNNN\`: video, `Shorts\`, thumbnail, `tkNNN_subtitles_Urdu.srt`, `..._English.srt`,
  `tkNNN_chapters.txt`, `tkNNN_what_you_said.txt`, `images\tkNNN\SHOTLIST_tkNNN.txt` (wrong real pictures: fix the
  `search`, or add `"skip": true`, then render again after deleting the old video).
- Upload is by hand, then `4 DETAILS - after uploading.bat` (YouTube "altered content" is set automatically when Flow
  shots are used: `factory\upload_settings.txt ai_label=auto`).

## Factory facts (verified 4 Dec 2026)
- `factory\listen.py` (2 TRANSCRIBE) cleans each recording exactly like render, runs faster-whisper large-v3-turbo on CPU,
  caches in `recordings\tkNNN\_text\NN.json` (render reuses it), writes `Flow\tkNNN\TRANSCRIPT.txt` + `transcript.json`.
- Flow outputs are copied from `Flow\tkNNN\NN.*` to `images\tkNNN\<scene><letter>.*` at render time (`v2.take_flow`);
  a newer Flow file makes RENDER redo a finished video. Flow videos are never looped: slowed up to 1.6x, then the last
  frame is held. Two shots with the same "at": the first stays "secs" seconds (default 2).
- Real pictures: English Wikipedia lead image of the "search" article (Commons is often blocked by the ISP), free
  licences only; Higgsfield/other links via "url".
- Settings by environment variable: TK_MUSIC, TK_ZOOM, TK_SPLIT, TK_PAUSE_MAX, TK_BURN (burn subtitles), TK_WHISPER,
  TK_ALLOW_MISSING_FLOW=1 (render anyway), TK_TEST=1 (silent test render).
- Never touch finished episodes; change only what is needed; test before saying it works. Never push to GitHub
  without the user's yes (Kamran has read-only access to Sibghat's repo; his own GitHub is Kamran5H).
