"""Enhanced TRANSCRIBE - Whisper GPU, WER/CER quality gates, detailed reports."""
import json
import glob
import os
import re
import sys
import time
from pathlib import Path

import v2
from settings import get_settings
from transcribe import hear, split_sentences, norm, align, scene_text, sentence_starts
from transcribe_quality import analyze_episode_transcription, print_transcription_report
from progress import ProgressBar
from logging_setup import get_logger, LogContext, ensure_logging_initialized, log_timing

ensure_logging_initialized()
log = get_logger("listen")

settings = get_settings()
EPIS = settings.episodes_dir
RECS = settings.recordings_dir
FLOW = settings.flow_dir


def transcribe_episode(episode_id: str, listen_again: bool = False, strict_qa: bool = False) -> bool:
    """Transcribe all recorded scenes for an episode."""
    ep_start = time.time()
    
    with LogContext(episode=episode_id, operation="transcribe"):
        log.info("Starting transcription for %s (listen_again=%s, strict_qa=%s)", 
                 episode_id, listen_again, strict_qa)
        
        # Load episode
        ep_file = EPIS / f"{episode_id}.json"
        if not ep_file.exists():
            log.error("Episode file not found: %s", ep_file)
            return False
        
        episode_data = json.loads(ep_file.read_text(encoding="utf-8"))
        scenes = episode_data.get("scenes", [])
        
        rec_dir = RECS / episode_id
        if not rec_dir.exists():
            log.error("Recordings directory not found: %s", rec_dir)
            return False
        
        # Find recorded scenes
        have = [i for i in range(1, len(scenes) + 1) if (rec_dir / f"{i:02d}.wav").exists()]
        gone = [i for i in range(1, len(scenes) + 1) if i not in have]
        
        if not have:
            log.error("No recordings found in %s", rec_dir)
            return False
        
        if gone:
            log.warning("Scenes not recorded yet: %s", gone)
        
        # Clear cache if listen_again
        if listen_again:
            cache_dir = rec_dir / "_text"
            for f in cache_dir.glob("*.json"):
                f.unlink()
            log.info("Cleared transcription cache")
        
        # Transcribe each scene
        flow_dir = FLOW / episode_id
        flow_dir.mkdir(parents=True, exist_ok=True)
        
        text_cache = rec_dir / "_text"
        text_cache.mkdir(parents=True, exist_ok=True)
        
        lines = [
            f"{episode_id} - WHAT YOU SAID (exact words, sentence by sentence)",
            "Format: scene.sentence [time] words. + = words you added yourself",
            ""
        ]
        all_items = []
        stamps = {}
        
        progress = ProgressBar(len(have), "Transcribing scenes", "scene", bar_width=40)
        
        for si in have:
            progress.update(1, f"Scene {si:02d}/{len(scenes)}")
            sc = scenes[si - 1]
            
            log.info("Scene %02d: cleaning audio...", si)
            a, _ = v2.scene_voice(episode_id, si, sc, settings.work_dir / f"{episode_id}_listen", rec_dir)
            
            # Transcribe with quality analysis
            d = scene_text(episode_id, si, sc, a, rec_dir / f"{si:02d}.wav", text_cache)
            dur = len(a) / v2.SR
            
            if d:
                stamps[str(si)] = str(d.get("stamp", "")).split("|")[1]
            
            lines.append(f"===== SCENE {si:02d}  ({dur/60:.0f}:{dur%60:02.0f})")
            
            if not d:
                lines.append("  (nothing heard - is the recording silent?)")
                lines.append("")
                continue
            
            starts = sentence_starts(d, dur)
            script_s = split_sentences(sc.get("narration_ur", ""))
            
            for j in range(d["n"]):
                said = d["tokens"][j][0] if j < len(d["tokens"]) else ""
                added = [t[0] for t in d["tokens"] if t[3] == j and t[4]]
                skipped = not said
                
                lines.append(f"{si:02d}.{j+1} [{starts[j]/60:.0f}:{starts[j]%60:02.0f}]  {said if said else '(not said)'}")
                if added:
                    lines.append(f"      + added: {' '.join(added)}")
                
                all_items.append({
                    "scene": si, "sentence": j+1, "start": round(starts[j], 2),
                    "said": said, "added": " ".join(added),
                    "script": script_s[j] if j < len(script_s) else "",
                    "skipped": skipped
                })
            lines.append("")
        
        if gone:
            lines.append("NOT RECORDED YET: scene " + ", ".join(f"{i:02d}" for i in gone))
        
        progress.finish()
        
        # Write transcript files
        transcript_txt = flow_dir / "TRANSCRIPT.txt"
        transcript_txt.write_text("\n".join(lines) + "\n", encoding="utf-8")
        
        transcript_json = flow_dir / "transcript.json"
        transcript_json.write_text(json.dumps({
            "ep": episode_id,
            "missing_scenes": gone,
            "stamps": stamps,
            "sentences": all_items
        }, ensure_ascii=False, indent=1), encoding="utf-8")
        
        log.info("Transcript written: %s", transcript_txt)
        log.info("Transcript JSON: %s", transcript_json)
        
        # ── Quality analysis ───
        if strict_qa or os.environ.get("TK_STRICT_QA") == "1":
            log.info("Running transcription quality analysis...")
            quality_report = analyze_episode_transcription(
                episode_id, episode_data, RECS, text_cache
            )
            print_transcription_report(quality_report)
            
            # Save quality report
            qa_file = text_cache / "quality_report.json"
            quality_report.save_json(qa_file)
            log.info("Quality report saved: %s", qa_file)
            
            # Check for re-record recommendations
            if quality_report.scenes_needing_rerecord:
                log.warning("Scenes recommended for re-record: %s", quality_report.scenes_needing_rerecord)
                if strict_qa:
                    log.error("Strict QA: re-record required before render")
                    return False
        
        elapsed = time.time() - ep_start
        log_timing(log, f"Total transcribe {episode_id}", elapsed)
        
        print(f"\n✅ DONE in {elapsed/60:.1f} min")
        print(f"Open: My Drive > Explanation Videos > Flow pictures and videos > {episode_id} > TRANSCRIPT.txt")
        print(f"Then tell Claude: transcribed {episode_id}")
        
        return True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Enhanced Transcription")
    parser.add_argument("episode", help="Episode ID (e.g., ev001 or 1)")
    parser.add_argument("--listen-again", action="store_true", help="Re-transcribe (ignore cache)")
    parser.add_argument("--strict-qa", action="store_true", help="Enable WER/CER quality gates")
    args = parser.parse_args()
    
    if args.listen_again:
        os.environ["TK_RELISTEN"] = "1"
    if args.strict_qa:
        os.environ["TK_STRICT_QA"] = "1"
    
    # Normalize episode ID
    ep = args.episode
    if ep.isdigit():
        ep = f"ev{int(ep):03d}"
    elif not ep.startswith("ev"):
        ep = f"ev{ep}"
    
    success = transcribe_episode(ep, listen_again=args.listen_again, strict_qa=args.strict_qa)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()