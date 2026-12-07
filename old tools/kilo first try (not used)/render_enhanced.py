"""Enhanced Video Factory - RENDER with parallel scenes, LUFS audio, QA gates, progress tracking."""
import asyncio
import json
import os
import re
import shutil
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Optional, List, Dict, Any
from concurrent.futures import ThreadPoolExecutor, as_completed

import v2
from settings import get_settings
from progress import ProgressBar, MultiProgress, progress_bar
from logging_setup import get_logger, LogContext, ensure_logging_initialized, log_timing
from loudness import normalize_master_audio, measure_loudness, TARGET_LUFS
from font_validator import validate_episode_urdu_coverage, FontValidationError

ensure_logging_initialized()
log = get_logger("render")

# ─── Config from settings ───
settings = get_settings()
ROOT = settings.root
EPIS = settings.episodes_dir
IMGS = settings.images_dir
RECS = settings.recordings_dir
READY = settings.ready_dir
MUSIC = settings.music_dir
WORK = settings.work_dir

W, H, FPS = settings.width, settings.height, settings.fps
SW, SH = settings.shorts_width, settings.shorts_height
SR = settings.sample_rate
TEST = settings.test_mode
PARALLEL = os.environ.get("TK_PARALLEL") == "1"
STRICT_QA = os.environ.get("TK_STRICT_QA") == "1"
MAX_WORKERS = min(4, os.cpu_count() or 4) if PARALLEL else 1


# ─── FFmpeg helpers ───
def ffmpeg_exe() -> str:
    return settings.ffmpeg_exe()


def run_ffmpeg(args: List[str], capture: bool = False, final: bool = False) -> subprocess.CompletedProcess:
    """Run FFmpeg with GPU args translation and error handling."""
    translated = settings.gpu_args(args, final=final)
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y"] + translated
    try:
        r = subprocess.run(cmd, capture_output=capture, text=True, encoding="utf-8", errors="replace")
    except Exception as e:
        raise RuntimeError(f"FFmpeg execution failed: {e}")
    if r.returncode:
        stderr = r.stderr if capture else ""
        raise RuntimeError(f"FFmpeg failed (rc={r.returncode}): {' '.join(cmd[:8])}\n{stderr[-500:]}")
    return r


# ─── Progress tracking ───
class RenderProgress:
    def __init__(self, total_scenes: int):
        self.total_scenes = total_scenes
        self.main_bar = ProgressBar(total_scenes, "Rendering scenes", "scene", bar_width=50)
        self.scene_bars = MultiProgress()
        self.start_time = time.time()

    def start_scene(self, scene_idx: int, desc: str = ""):
        self.scene_bars.add(f"scene_{scene_idx:02d}", 100, f"Scene {scene_idx:02d} {desc}")

    def update_scene(self, scene_idx: int, pct: int, desc: str = ""):
        bar = self.scene_bars.bars.get(f"scene_{scene_idx:02d}")
        if bar:
            bar.set_progress(pct, f"Scene {scene_idx:02d} {desc}")

    def finish_scene(self, scene_idx: int, success: bool = True):
        self.scene_bars.finish(f"scene_{scene_idx:02d}", "✓" if success else "✗")
        self.main_bar.update(1, f"Scene {scene_idx:02d} {'done' if success else 'failed'}")

    def finish_all(self, success: bool = True):
        self.main_bar.finish("All scenes done" if success else "Some scenes failed")
        self.scene_bars.finish_all()


# ─── Urdu font validation ───
def validate_urdu_fonts(episode_data: Dict) -> bool:
    """Validate Urdu glyph coverage before render. Returns True if OK."""
    try:
        report = validate_episode_urdu_coverage(episode_data)
        if not report.is_complete:
            log.error("Urdu font validation FAILED: %.1f%% coverage", report.coverage_pct)
            for cat, glyphs in report.missing_categories.items():
                log.error("  Missing %s: %s", cat, " ".join(glyphs[:10]))
            return False
        log.info("Urdu font validation OK: %.1f%% coverage", report.coverage_pct)
        return True
    except FontValidationError as e:
        log.error("Urdu font validation error: %s", e)
        return False


# ─── Scene rendering (parallel) ───
def render_scene_worker(args: tuple) -> Dict[str, Any]:
    """Worker function for parallel scene rendering."""
    scene_idx, scene_data, episode_id, work_dir, settings_obj = args
    scene_start = time.time()
    
    try:
        si = scene_idx
        sc = scene_data
        ep = episode_id
        work = work_dir
        
        # Prepare scene work directory
        scene_work = work / f"scene_{si:02d}"
        scene_work.mkdir(parents=True, exist_ok=True)
        
        # Normalize shots
        shots = v2.norm_shots(si, sc)
        if not shots:
            return {"scene": si, "success": False, "error": "No shots", "duration": time.time() - scene_start}
        
        # Prepare images and render clips
        img2x_files = []
        vis_frames = []
        clip_files = []
        
        for idx, sh in enumerate(shots):
            stem = sh["stem"]
            pic = v2.find_pic(ep, stem)
            vid = v2.find_vid(ep, stem)
            
            if vid and not pic:
                img2x = scene_work / f"{stem}_2x.jpg"
                v2.extract_flow_frame(ep, stem, img2x)
                img2x_files.append((img2x, sh))
            elif pic:
                img2x = scene_work / f"{stem}_2x.jpg"
                v2.cover2x(pic, img2x)
                img2x_files.append((img2x, sh))
            else:
                img2x = scene_work / f"{stem}_2x.jpg"
                v2.placeholder(img2x, sc, si)
                img2x_files.append((img2x, sh))
        
        # Render each shot to clip
        for idx, (img2x, sh) in enumerate(img2x_files):
            frames = int(sh.get("w", 1.0) * FPS * 5)
            vis_frames.append(frames)
            clip_file = scene_work / f"clip_{idx:02d}.mp4"
            motion = idx % len(v2.MOTIONS)
            v2.shot_clip(str(img2x), frames, motion, str(clip_file))
            clip_files.append(clip_file)
        
        # Compose scene clips
        scene_clip = scene_work / f"scene_{si:02d}.mp4"
        v2.compose_clips(clip_files, vis_frames, str(scene_clip))
        
        duration = time.time() - scene_start
        return {
            "scene": si,
            "success": True,
            "clip_path": scene_clip,
            "vis_frames": sum(vis_frames),
            "duration": duration
        }
        
    except Exception as e:
        import traceback
        return {
            "scene": scene_idx,
            "success": False,
            "error": f"{type(e).__name__}: {e}",
            "traceback": traceback.format_exc(),
            "duration": time.time() - scene_start
        }


def render_scenes_parallel(episode_id: str, scenes: List[Dict], work_dir: Path) -> List[Dict]:
    """Render all scenes in parallel with progress tracking."""
    tasks = [
        (i + 1, sc, episode_id, work_dir, settings)
        for i, sc in enumerate(scenes)
    ]
    
    results = [None] * len(tasks)
    progress = RenderProgress(len(tasks))
    
    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        future_to_idx = {executor.submit(render_scene_worker, task): i for i, task in enumerate(tasks)}
        
        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            scene_idx = idx + 1
            try:
                result = future.result()
                results[idx] = result
                progress.finish_scene(scene_idx, result.get("success", False))
                if not result.get("success"):
                    log.error("Scene %02d failed: %s", scene_idx, result.get("error"))
            except Exception as e:
                log.exception("Scene %02d worker exception", scene_idx)
                results[idx] = {"scene": scene_idx, "success": False, "error": str(e)}
                progress.finish_scene(scene_idx, False)
    
    progress.finish_all(all(r.get("success", False) for r in results))
    return results


# ─── Main render function ───
def render_episode(episode_id: str, make_again: bool = False) -> bool:
    """Main entry point for rendering an episode."""
    ep_start = time.time()
    
    with LogContext(episode=episode_id, operation="render"):
        log.info("Starting render for %s", episode_id)
        
        # Load episode
        ep_file = EPIS / f"{episode_id}.json"
        if not ep_file.exists():
            log.error("Episode file not found: %s", ep_file)
            return False
        
        episode_data = json.loads(ep_file.read_text(encoding="utf-8"))
        scenes = episode_data.get("scenes", [])
        
        if not scenes:
            log.error("No scenes in episode")
            return False
        
        # ── Quality gates ───
        if STRICT_QA:
            log.info("Running strict QA checks...")
            
            # Urdu font validation
            if not validate_urdu_fonts(episode_data):
                log.error("Urdu font validation failed - cannot render")
                return False
            
            # Image validation
            from image_validator import validate_episode_images
            img_results = validate_episode_images(episode_id)
            failed = [r for r in img_results if r.severity.value == "fail"]
            if failed:
                log.error("Image validation failed: %d images", len(failed))
                for r in failed:
                    log.error("  %s: %s", r.stem, r.messages)
                return False
            
            # Flow validation
            from flow_validator import validate_flow_prompts
            flow_result = validate_flow_prompts(episode_id)
            if not flow_result.is_valid:
                log.error("Flow prompt validation failed")
                for e in flow_result.errors:
                    log.error("  %s", e)
                return False
        
        # ── Output directory ───
        out_dir = READY / episode_id
        out_dir.mkdir(parents=True, exist_ok=True)
        
        if make_again:
            for f in out_dir.glob("*.mp4"):
                f.unlink()
            shutil.rmtree(out_dir / "Shorts", ignore_errors=True)
        
        # ── Work directory ───
        work = WORK / episode_id
        if work.exists():
            shutil.rmtree(work)
        work.mkdir(parents=True)
        
        # ── Render scenes ───
        log.info("Rendering %d scenes (parallel=%s, workers=%d)", len(scenes), PARALLEL, MAX_WORKERS)
        scene_results = render_scenes_parallel(episode_id, scenes, work)
        
        # Check for failures
        failed_scenes = [r for r in scene_results if not r.get("success")]
        if failed_scenes:
            log.error("Failed scenes: %s", [r["scene"] for r in failed_scenes])
            return False
        
        # ── Compose final video ───
        log.info("Composing final video...")
        clips = [str(r["clip_path"]) for r in scene_results if r.get("clip_path")]
        vis = [r["vis_frames"] for r in scene_results if r.get("clip_path")]
        
        if not clips:
            log.error("No scene clips to compose")
            return False
        
        # Prepare overlays (simplified - full logic in v2.py)
        overlays = []  # Would call v2.prepare_overlays() in full implementation
        
        # Compose video
        final_video = out_dir / f"{episode_id}.mp4"
        v2.compose_final(clips, vis, overlays, str(final_video), episode_data, settings)
        
        # ── Audio mastering with LUFS ───
        log.info("Mastering audio with LUFS normalization...")
        voice_files = []
        for si, sc in enumerate(scenes, 1):
            rec_file = RECS / episode_id / f"{si:02d}.wav"
            if rec_file.exists():
                voice_files.append(rec_file)
        
        if voice_files:
            # Concatenate voice
            voice_concat = work / "voice_concat.wav"
            concat_list = work / "voice_list.txt"
            concat_list.write_text("\n".join(f"file '{f}'" for f in voice_files))
            run_ffmpeg(["-f", "concat", "-safe", "0", "-i", str(concat_list), "-c", "copy", str(voice_concat)])
            
            # Select music bed
            music_bed = MUSIC / "bed_calm.wav"
            for sc in scenes:
                mood = sc.get("mood", "calm")
                if mood == "tense":
                    music_bed = MUSIC / "bed_tense.wav"
                    break
                elif mood == "epic":
                    music_bed = MUSIC / "bed_epic.wav"
            
            # Normalize and mix with LUFS
            master_audio = out_dir / "master.wav"
            normalize_master_audio(voice_concat, music_bed, master_audio)
            
            # Mux final video with mastered audio
            final_muxed = out_dir / f"{episode_id}_final.mp4"
            run_ffmpeg([
                "-i", str(final_video), "-i", str(master_audio),
                "-map", "0:v", "-map", "1:a",
                "-c:v", "copy", "-c:a", "aac", "-b:a", "256k",
                "-shortest", str(final_muxed)
            ], final=True)
            final_muxed.replace(final_video)
        
        # ── Generate QA artifacts ───
        log.info("Generating QA artifacts...")
        from qa_report import make_preview_sheet, write_check_report, probe_video
        
        vinfo = probe_video(final_video)
        make_preview_sheet(final_video, out_dir / "CHECK - preview.jpg", interval=10, cols=6)
        
        report_info = {
            "ep": episode_id,
            "title": episode_data.get("title", ""),
            "seconds": vinfo.get("seconds") or sum(vis) / FPS,
            "size_mb": vinfo.get("size_mb"),
            "bitrate_mbps": vinfo.get("bitrate_mbps"),
            "encoder": settings.encoder_name(),
            "parallax_on": settings.parallax_enabled,
        }
        write_check_report(out_dir / "CHECK - report.txt", report_info)
        
        # ── Subtitles ───
        # (Full subtitle generation would go here)
        
        total_time = time.time() - ep_start
        log_timing(log, f"Total render {episode_id}", total_time)
        log.info("Render complete in %.1fs: %s", total_time, final_video)
        
        return True


# ─── CLI entry ───
def main():
    import argparse
    parser = argparse.ArgumentParser(description="Enhanced Video Renderer")
    parser.add_argument("episode", help="Episode ID (e.g., ev001 or 1)")
    parser.add_argument("--make-again", action="store_true", help="Re-render from scratch")
    parser.add_argument("--parallel", action="store_true", help="Force parallel rendering")
    parser.add_argument("--strict-qa", action="store_true", help="Enable strict QA gates")
    args = parser.parse_args()
    
    # Override env from args
    if args.parallel:
        os.environ["TK_PARALLEL"] = "1"
    if args.strict_qa:
        os.environ["TK_STRICT_QA"] = "1"
    
    # Normalize episode ID
    ep = args.episode
    if ep.isdigit():
        ep = f"ev{int(ep):03d}"
    elif not ep.startswith("ev"):
        ep = f"ev{ep}"
    
    success = render_episode(ep, make_again=args.make_again)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()