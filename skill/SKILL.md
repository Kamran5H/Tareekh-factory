---
name: explanation-videos
description: Make Urdu explainer documentaries for Kamran's YouTube channel "Explanation Videos" (name in _factory/CHANNEL.txt; Kamran records, makes Flow visuals, uploads) - one-story (7-8 min) spicy researched Urdu script with punch lines, own-voice recording, exact Urdu transcript + English subtitles, 10-14 Google Flow prompts (6-9 images + 4-5 videos), exact Wikimedia Commons/NASA/museum proof pictures checked via PICTURES_CHECK.jpg, render on Google Colab with 2.5D parallax, voice cleanup, music and automatic CHECK preview/report. Use when the user says NEXT VIDEO, VIDEO ON <topic>, "transcribed evNNN", "flow done", "render", Colab, or asks about the video factory, its scripts, subtitles, Flow prompts or videos.
---

# Explanation Videos - video factory

Everything lives in Google Drive: `G:\My Drive\Explanation Videos\` on the laptop
(= `/content/drive/MyDrive/Explanation Videos` on Colab). Shared with helpers by sharing that Drive folder.
Channel name, Urdu watermark, hashtag, channel id and the video prefix (`ev` -> ev001) are in `_factory\CHANNEL.txt`
(`factory/channel.py`). The earlier channel's work (Tareekh Ki Kahani, tk001-tk015) is archived in
`_factory\_old Tareekh Ki Kahani\` - never remake those topics.
- Top level = only working things: `0 START - Explanation Studio.bat` (the ONE window he uses: `factory/studio.py`, state in
  `factory/steps.py`; the other files are opened by it), `1 RECORD.bat`, `AI HELP - script and Flow prompts (any AI).bat`,
  `2 and 3 - COLAB transcribe and render.ipynb`, `4 DETAILS - after uploading.bat`, `START HERE.txt`, and the folders
  `Flow pictures and videos\` (= FLOW FOLDER), `Ready to Upload\`. NO phone recording any more (old phone tools are in
  `_factory\_old phone tools\`; never bring them back).
- `_factory\` = code and data (no .git inside, Drive must not sync git): `factory\` code (`paths.py` decides the
  folders: Drive layout when `START HERE.txt` sits next to `_factory`, else plain repo layout `Flow\`, `factory\_work`),
  `episodes\`, `images\`, `recordings\`, `music\`, `TOPICS_DONE.txt`, `VIDEO_STATUS.txt`, `colab\` (notebook source),
  `laptop tools\` (same TRANSCRIBE/RENDER on the laptop, slow).
- Git: `git --git-dir=D:\Explanation-Videos.git` (core.worktree = the Drive `_factory`). Branch `explanation-videos`.
  Remote `mine` = Kamran5H/Tareekh-factory (his GitHub). `origin` = Sibghat's old repo: never push there.
  Every commit on explanation-videos is pushed to `mine` automatically (post-commit hook in the git-dir);
  never push anything else and never to `origin`. GitHub CI (tests + checker) must stay green.
- ALL writing rules (language, hook, research, safety, JSON format, Flow prompt format) are in
  `_factory\PROMPT - Explanation Videos.txt`. Read it in full before any script, check or prompt work. It wins over memory.

Talk to the user in simple English or Urdu (never Hindi/Devanagari script), short, beginner friendly.
Claude cannot press Run in Colab: the user runs the boxes; Claude reads the results from Drive.

## Step 1 - "NEXT VIDEO" / "VIDEO ON <topic>": the script
1. Read `TOPICS_DONE.txt` (NEXT line = number). Topic must be new (history, surgery, heroes, soldiers, doctors,
   jungles, places, books, wonders of the universe ...).
2. Research on the web first (sources for every fact). Plan the STORY SPINE first (central question, answer, 3-5 stops,
   re-hooks), then write parts A-L of the master prompt. If he has retention times of the last video, run
   `python factory/retention.py <last> "1:12, 3:40"` and avoid that kind of line.
3. Save `episodes\evNNN.json` (format 2, structure of `examples\example_episode.json`) and `episodes\evNNN_upload.txt`
   (exact headings of `examples\example_upload.txt` - 4 DETAILS reads them). Follow the master prompt's QUALITY GATE.
   Then run `python factory/validate_episodes.py NNN --online` and fix until 0 errors (it catches sentence-count
   mismatches, Arabic letters, digits, wrong sound guides, copied scenes, invented Commons files, broken Shorts
   pictures, a photo on the hook sentence, too short or too long scripts, stage words, agenda openers and an unreadable
   upload file; it warns about a long hook or scene, more than 5 chapters, a long title or thumbnail text). Facts it cannot check:
   re-read every number, name and date against the sources yourself.
4. Update `TOPICS_DONE.txt` and `VIDEO_STATUS.txt`. Commit (git-dir above; the hook syncs it to GitHub).
5. ALSO WRITE THE FLOW PROMPTS NOW (Step 4, points 4-5), from the script. He reads it exactly, so there is NO transcribe step
   (his decision, 25 Dec 2026). RENDER listens by itself for the subtitle times and gets the proof pictures.
6. Tell him: open Explanation Studio and press the yellow button. Never list more steps than that.
- `factory/` top-level bats and START HERE.txt are not in git: after changing one, copy it to `top level files/` and commit.

## Step 4 - Flow prompts (with the script); points 0-3 only if he says "transcribed evNNN"
0. TRANSCRIPT.txt starts with "RE-RECORD THESE LINES" (`python factory/rerecord.py NNN`): give him that list first.
1. Read `Flow pictures and videos\evNNN\transcript.json` (stamps, missing_scenes, sentences: scene, sentence, start,
   said, added, script, skipped) and the scene JSON.
2. FACT CHECK every sentence, hardest on `added` words. Report wrong lines (scene.sentence, what he said, correct
   wording, source) and which scenes to re-record. Missing scenes must be recorded first.
3. Write per scene `"spoken_ur"`, `"spoken_en"` (one string per script sentence, "" = automatic) and
   `"spoken_for"` = transcript.json stamps[scene] (recording size; a re-recorded scene then falls back to automatic).
   spoken_ur = his exact words, fixing only Whisper spelling. spoken_en = faithful English of exactly that Urdu.
   WRONG WORD OR FACT SPOKEN: subtitles (Urdu + English), prompts and visuals show the CORRECT version, never the
   spoken mistake (never leave it "" = automatic). Still list it so he can re-record. Do not change narration_ur.
4. Write `Flow pictures and videos\evNNN\PROMPTS.txt`: 10-14 prompts (6-9 IMAGE + 4-5 VIDEO), master-prompt format,
   "when you say: <his first Urdu words>", spread evenly, Scene 1 sentence 1 MUST get the strongest Flow VIDEO
   (optionally add `"cold_open": {"flow": 1, "secs": 4}` at episode root), videos never adjacent, videos on sentences
   of 5-10 s, prefer sentences with no shot yet. Details true to the sources. No gore, no injured children.
5. Place the Flow shots with `flowprompts.add_flow_shots` (AI HELP SAVE and RENDER do it): it first freezes every
   existing picture name (`"img": "05b"`) and names Flow shots `05f07`, so Shorts' "image" and downloaded pictures
   never shift. Adding by hand: give the new shot `"img": "<scene>f<NN>"` and never re-order old shots.
   Then `python factory/flow_validator.py NNN` must say VALID.
6. Look at every Commons picture when you write the script (small versions are enough). Run `python factory/pics_only.py evNNN` yourself after changing a picture; inspect `images\evNNN\PICTURES_CHECK.jpg` (and `SHOTLIST_evNNN.txt`)
   before telling Kamran to render. Fix/replace any bad `"commons"` or `"search"` shot or add `"skip": true`. Commit.
7. Tell him: make the outputs in Google Flow, save as `01.jpg ... NN.mp4` in that folder, then Colab box 3 RENDER.

## ONE STORY, 7-8 MINUTES (his rule, 25 Dec 2026 - always apply; full text = STORY SPINE in the master prompt)
- One central question, asked in the hook, answered only in the last 60 s; 3-5 stops from weakest to strongest evidence
  (one person, place, moment, exact fact each); a fresh re-hook every 60-90 s; never the same twist twice in a row;
  no agenda opener, name lists or textbook background; ending = answer, one emotional line, max 2 call-to-action lines.
- 7-9 scenes, 5-8 short sentences each, 950-1,090 Urdu words (validate_episodes errors under 884 = 6:30 or over
  1,156 = 8:30). Measured on ev001 with `python factory/pace.py 1`: he speaks 144 words per minute; a finished video
  takes 136 script words per minute. ALL these numbers live in `factory/pace.py` - change them only there (and here).
- Finished episodes skip the new checks: `pace.is_finished` = listed in TOPICS_DONE.txt with a date before 2026-12-25
  (the date matters because a new script gets its line before it is checked). Today that is only ev001.
- Title: one line, max 60 characters. Urdu and Hindi lines go in the description. Thumbnail (`factory/covers.py`): one
  subject ("thumb_image" picks the picture), max 3 big words + optional max 3 Urdu words; thumb_sub is not drawn.
- No still, map or card over 8 s: `factory/pacing.py` splits longer holds at render; CHECK - report.txt gives ERROR
  (first 60 s) or WARNING for what is left.
- RENDER saves `Ready to Upload\evNNN\timeline.json` (every sentence and shot with its time); AI HELP > 5
  (`factory/retention.py`) shows the words at the times where viewers left.
- Only spicy lines: surprising exact facts, shocks, questions,
  twists, myths busted, punch lines. Cut definitions, background lessons, filler and repeats.
- ev001 was cut from 16 to 12 scenes on 8 Dec 2026 (scene 1 unchanged, so its recording was kept; the long script is in
  `episodes\_old drafts\ev001_long_16_scenes_recorded.json`, old takes in `recordings\_old ev001 long version (16 scenes)\`).
- Bats: `factory\setup.bat` finds Python (sets %PY%: python or py -3) and installs once per computer (marker in
  %LOCALAPPDATA%\ExplanationVideos, not in Drive). Never put `chcp 65001` before a `set /p` (it empties the answer):
  each bat switches to UTF-8 just before its main Python program. Bats must have CRLF line endings.
- Colab notebook: edit only `colab\make_notebook.py`, then `python colab/make_notebook.py` writes BOTH copies.
  Never install torch/CLIP there (breaks Colab's GPU). Boxes 2 and 3 run box 1 by themselves; box 1 finds the folder
  in My Drive, a shortcut or a shared drive, and points LD_LIBRARY_PATH at cuDNN/cuBLAS. If the GPU speech model
  still fails, transcribe.py switches to the processor by itself; listen.py goes on when one scene fails.

## QUALITY RULES (user feedback on the first video, Dec 2026 - always apply)
1. OPENING (first 30-60 s): attractive, shocking, full of suspense, perfect visuals. Scene 1 sentence 1 MUST be paired
   with the best Flow VIDEO (no weak Wikipedia photos, magazine covers or maps before the first Flow shot; RENDER
   protects the first 45 s and prints a WARNING if Scene 1 has no Flow video). Optional `"cold_open": {"flow": 1, "secs": 4}`.
2. Whole video cohesive and organised: every picture, Flow shot and card matches its sentence and fits 16:9.
3. Real pictures: ALWAYS prefer exact `"commons": "File:..."` (verified landscape, >= 1000 px wide, free licence)
   over loose `"search"` (search now auto-rejects portrait, <1000 px, covers, logos, skylines, hotels, military/USACE,
   graphic medical/wound photos, map-only images when unrequested, and unrelated animals, logging every rejection in
   `SHOTLIST_evNNN.txt`). Never a photo that contradicts the facts (e.g. coins for "shekel").
4. BEFORE telling him to render: TRANSCRIBE already made the sheet (re-run `python factory/pics_only.py evNNN` only after a picture fix),
   LOOK at `images\evNNN\PICTURES_CHECK.jpg` (and SHOTLIST), and fix `"commons"` or add `"skip": true` for any bad shot.

## Step 6 - after RENDER
- RENDER stops (renders nothing) if a Flow number is missing, and names the numbers.
- Check `Ready to Upload\evNNN\`: video (~8 Mbit/s), `CHECK - preview.jpg` (1 frame / 10 s), `CHECK - report.txt`
  (length, holds over 8 s, Flow shots used + times, missing Flow numbers, real pictures, motion check, <1.5 s shots, stage timings),
  `Shorts\`, thumbnail, Urdu + English .srt, chapters, timeline.json, what_you_said, and `_factory\images\evNNN\SHOTLIST_evNNN.txt`.
  (Wrong real picture: fix `"commons"`/`"search"` or add `"skip": true`, then box 3 with MAKE_AGAIN ticked.)
- Upload is by hand, then `4 DETAILS - after uploading.bat` (YouTube "altered content" is set automatically when Flow
  shots are used: `factory\upload_settings.txt ai_label=auto`).

## Factory facts (verified 4 Dec 2026)
- AI HELP > 6 (`ai_help.py next`) = next step of every video; > 7 (`drop`) skips a wrong real picture; > 8 (`fix`) copies the
  checker's errors + script for the AI (SAVE does this by itself). SAVE also moves the NEXT number in TOPICS_DONE.txt on.
- AI HELP (top-level bat -> `factory/ai_help.py`): lets him do steps 1 and 4 with any AI chat: copies a full request
  (master prompt + example JSON / transcript) to the clipboard, then SAVE reads the copied answer: episode JSON +
  upload file, PROMPTS.txt (headers `=== NN | IMAGE | scene S | sentence J | ...`) and {"spoken": {"S.J": [ur, en]}} fixes.
  `factory/flowprompts.py` places Flow shots from PROMPTS.txt headers (RENDER also does it if none are placed).
  Always write PROMPTS headers WITH "sentence J".
- Colab notebook (source `colab\Explanation_Videos_Colab.ipynb`, copy at the top level): box 1 mounts Drive, pip installs,
  tests NVENC (TK_NVENC=1 -> `v2.gpu_args` turns libx264 into h264_nvenc), work folder TK_WORK=/content/work.
  Box 2 = `factory/listen.py`, box 3 = `factory/render.py`. Whisper uses CUDA float16 when a GPU exists.
- `listen.py` cleans each recording exactly like render, faster-whisper large-v3-turbo, cache in
  `recordings\evNNN\_text\NN.json` (render reuses it; TK_RELISTEN=1 ignores it).
- Flow outputs are copied to `images\evNNN\<scene><letter>.*` at render time (`v2.take_flow`); a newer Flow file makes
  RENDER redo the video. Flow videos are slowed up to 1.6x, then the last frame is held. Two shots with the same "at":
  the first stays "secs" seconds (default 2).
- Real pictures: English Wikipedia lead image of the "search" article, free licences only. Never Shutterstock.
- Env settings: TK_MUSIC, TK_ZOOM, TK_SPLIT, TK_PAUSE_MAX, TK_BURN, TK_WHISPER, TK_PARALLAX=1 (default on in Colab GPU), TK_NVENC=1, TK_FINAL_BITRATE, TK_ALLOW_MISSING_FLOW=1, TK_TEST=1.
- KeZee Fun Studio (2D animation) is stopped; only ideas were reused (Drive as shared store, Colab for heavy work).
  Its private files (channel IDs, publishing) never go into this repo. Blender 2.5D parallax = possible later phase.
- Never touch finished episodes; change only what is needed; test before saying it works.
- Kilo Code (Nemotron 3 Ultra) has its own agent "explanation-videos" (`~/.config/kilo/agents/explanation-videos.md`)
  with these same rules. Its first try (Dec 2026) invented bat flags and modules that nothing used; those are kept in
  `old tools\kilo first try (not used)\`. Tests: `python -m pytest -q tests` (must stay green).
- On this laptop commons.wikimedia.org's API is often blocked; en.wikipedia.org's API (which serves Commons file info)
  and upload.wikimedia.org work - the checker uses them.

## FLOW HELPER (8 Dec 2026)
- Top-level `3 FLOW HELPER - paste prompts and save downloads.bat` -> `factory/flow_helper.py`: F9 pastes the next prompt from PROMPTS.txt into Google Flow (all IMAGE prompts first, then tells him to switch to VIDEO), F8 again, F7 back; it watches his Downloads folder and moves each finished Flow file to `Flow pictures and videos\evNNN\NN.ext` (images fill IMAGE numbers, videos VIDEO numbers, in prompt order, or by prompt words in the file name). U undo, Q quit. It never clicks Generate/Download or Colab (Google account safety): he does those.
