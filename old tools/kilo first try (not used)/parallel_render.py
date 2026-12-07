"""Parallel scene rendering using ThreadPoolExecutor.
Speeds up rendering by processing independent scenes concurrently.
"""
import os
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import v2
from settings import get_settings


@dataclass
class SceneRenderTask:
    scene_idx: int
    scene_data: dict
    episode_id: str
    work_dir: Path
    output_dir: Path
    settings: Any


@dataclass
class SceneRenderResult:
    scene_idx: int
    success: bool
    clip_path: Path | None = None
    vis_frames: int = 0
    error: str | None = None
    duration_sec: float = 0.0


def _render_single_scene(task: SceneRenderTask) -> SceneRenderResult:
    """Render a single scene to a clip. Runs in worker thread."""
    start_time = time.time()
    try:
        si = task.scene_idx
        sc = task.scene_data
        ep = task.episode_id
        work = task.work_dir
        out = task.output_dir

        # Create scene work directory
        scene_work = work / f"scene_{si:02d}"
        scene_work.mkdir(parents=True, exist_ok=True)

        # Get shots for this scene
        shots = v2.norm_shots(si, sc)
        if not shots:
            return SceneRenderResult(si, False, error="No shots in scene")

        # Prepare images for each shot
        img2x_files = []
        vis_frames = []

        for sh in shots:
            stem = sh["stem"]
            # Find or download the image
            pic = v2.find_pic(ep, stem)
            vid = v2.find_vid(ep, stem)

            if vid and not pic:
                # Flow video - handle separately
                img2x = scene_work / f"{stem}_2x.jpg"
                v2.extract_flow_frame(ep, stem, img2x)
                img2x_files.append((img2x, sh))
            elif pic:
                # Regular picture
                img2x = scene_work / f"{stem}_2x.jpg"
                v2.cover2x(pic, img2x)
                img2x_files.append((img2x, sh))
            else:
                # Generate title card
                img2x = scene_work / f"{stem}_2x.jpg"
                v2.placeholder(img2x, sc, si)
                img2x_files.append((img2x, sh))

        # Render each shot to a clip
        clip_files = []
        for idx, (img2x, sh) in enumerate(img2x_files):
            frames = int(sh.get("w", 1.0) * v2.FPS * 5)  # Default 5 seconds per shot
            vis_frames.append(frames)
            clip_file = scene_work / f"clip_{idx:02d}.mp4"
            motion = idx % len(v2.MOTIONS)
            v2.shot_clip(str(img2x), frames, motion, str(clip_file))
            clip_files.append(clip_file)

        # Compose scene clips with crossfades
        scene_clip = out / f"scene_{si:02d}.mp4"
        v2.compose_clips(clip_files, vis_frames, str(scene_clip))

        duration = time.time() - start_time
        return SceneRenderResult(
            scene_idx=si,
            success=True,
            clip_path=scene_clip,
            vis_frames=sum(vis_frames),
            duration_sec=duration,
        )

    except Exception as e:
        import traceback
        return SceneRenderResult(
            scene_idx=task.scene_idx,
            success=False,
            error=f"{type(e).__name__}: {e}\n{traceback.format_exc()}",
            duration_sec=time.time() - start_time,
        )


def render_scenes_parallel(
    episode_id: str,
    scenes: list[dict],
    work_dir: Path,
    output_dir: Path,
    max_workers: int | None = None,
    progress_callback: Callable[[int, int], None] | None = None,
) -> list[SceneRenderResult]:
    """Render all scenes in parallel.

    Args:
        episode_id: Episode identifier (e.g., "ev001")
        scenes: List of scene data dicts
        work_dir: Working directory for temp files
        output_dir: Output directory for scene clips
        max_workers: Max concurrent workers (default: CPU count)
        progress_callback: Called with (completed, total) after each scene

    Returns:
        List of SceneRenderResult in scene order
    """
    settings = get_settings()

    if max_workers is None:
        # Limit workers to avoid memory/GPU contention
        max_workers = min(os.cpu_count() or 4, len(scenes), 4)

    tasks = [
        SceneRenderTask(
            scene_idx=i + 1,
            scene_data=sc,
            episode_id=episode_id,
            work_dir=work_dir,
            output_dir=output_dir,
            settings=settings,
        )
        for i, sc in enumerate(scenes)
    ]

    results = [None] * len(tasks)
    completed = 0

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_idx = {executor.submit(_render_single_scene, task): i for i, task in enumerate(tasks)}

        for future in as_completed(future_to_idx):
            idx = future_to_idx[future]
            try:
                result = future.result()
                results[idx] = result
            except Exception as e:
                results[idx] = SceneRenderResult(
                    scene_idx=idx + 1,
                    success=False,
                    error=f"Executor error: {e}",
                )

            completed += 1
            if progress_callback:
                progress_callback(completed, len(tasks))

    return results


def compose_final_video(
    episode_id: str,
    scene_results: list[SceneRenderResult],
    output_path: Path,
    episode_data: dict,
    settings: Any,
) -> bool:
    """Compose final video from scene clips with overlays, music, subtitles."""
    try:
        # Collect successful scene clips in order
        clips = []
        vis = []
        for r in scene_results:
            if r.success and r.clip_path and r.clip_path.exists():
                clips.append(str(r.clip_path))
                vis.append(r.vis_frames)
            else:
                print(f"  WARNING: Scene {r.scene_idx} failed or missing: {r.error}")
                return False

        if not clips:
            print("  ERROR: No successful scene clips to compose")
            return False

        # Prepare overlays (titles, maps, cards, watermark)
        overlays = v2.prepare_overlays(episode_id, episode_data, scene_results)

        # Compose with music and subtitles
        v2.compose_final(clips, vis, overlays, str(output_path), episode_data, settings)

        return True

    except Exception as e:
        print(f"  ERROR composing final video: {e}")
        return False


# Backwards compatibility: add to v2 module
def patch_v2_for_parallel():
    """Monkey-patch v2 with parallel rendering functions."""
    v2.render_scenes_parallel = render_scenes_parallel
    v2.compose_final_video = compose_final_video


if __name__ == "__main__":
    # Test with a dummy episode
    import json
    settings = get_settings()
    ep_id = "ev001"
    ep_file = settings.episodes_dir / f"{ep_id}.json"

    if ep_file.exists():
        ep_data = json.loads(ep_file.read_text(encoding="utf-8"))
        scenes = ep_data.get("scenes", [])

        work = settings.work_dir / "parallel_test"
        out = settings.images_dir / ep_id / "clips"

        print(f"Rendering {len(scenes)} scenes in parallel...")
        results = render_scenes_parallel(
            ep_id, scenes, work, out,
            progress_callback=lambda c, t: print(f"  Progress: {c}/{t}")
        )

        for r in results:
            status = "✓" if r.success else "✗"
            print(f"  {status} Scene {r.scene_idx:02d}: {r.duration_sec:.1f}s {'OK' if r.success else r.error}")

        # Compose final
        final_out = settings.ready_dir / ep_id / f"{ep_id}.mp4"
        if compose_final_video(ep_id, results, final_out, ep_data, settings):
            print(f"Final video: {final_out}")
        else:
            print("Final composition failed")
    else:
        print(f"Episode {ep_id} not found for testing")
