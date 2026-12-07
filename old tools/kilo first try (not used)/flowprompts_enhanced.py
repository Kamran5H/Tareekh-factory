"""Enhanced Flow Prompt Generator - Uses MCP servers, skills, and AI integrations."""
import json
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Any, Optional

from settings import get_settings
from flow_validator import validate_flow_prompts, parse_prompts_file, FlowPrompt
from progress import ProgressBar
from logging_setup import get_logger, LogContext, ensure_logging_initialized

ensure_logging_initialized()
log = get_logger("flowprompts")

settings = get_settings()
EPIS = settings.episodes_dir
FLOW = settings.flow_dir


# ─── Flow Prompt Templates ───
FLOW_TEMPLATES = {
    "hook_video": {
        "type": "VIDEO",
        "description": (
            "Cinematic historical hook scene: {when_you_say}. "
            "Dramatic lighting, slow camera push-in, particle effects, "
            "period-accurate costumes and architecture. "
            "Slow smooth camera movement, realistic motion, no speech, no music."
        )
    },
    "map_video": {
        "type": "VIDEO",
        "description": (
            "Animated historical map: {when_you_say}. "
            "Clean vector map with labeled regions, animated routes/arrows, "
            "modern country borders as reference. "
            "Slow smooth camera movement, realistic motion, no speech, no music."
        )
    },
    "person_image": {
        "type": "IMAGE",
        "description": (
            "Portrait of {when_you_say}: period-accurate clothing, "
            "authentic setting, dramatic lighting, shallow depth of field. "
            "Photorealistic, 16:9, rich detail, natural light."
        )
    },
    "place_image": {
        "type": "IMAGE",
        "description": (
            "Wide shot of {when_you_say}: establishing landscape/architecture, "
            "golden hour lighting, atmospheric perspective, "
            "historically accurate details. Photorealistic, 16:9, cinematic."
        )
    },
    "object_image": {
        "type": "IMAGE",
        "description": (
            "Close-up of {when_you_say}: museum-quality artifact, "
            "studio lighting, high detail, accurate materials and wear. "
            "Photorealistic, 16:9, neutral background."
        )
    },
    "event_video": {
        "type": "VIDEO",
        "description": (
            "Historical reenactment moment: {when_you_say}. "
            "Multiple figures in period costume, dynamic composition, "
            "cinematic lighting, slow motion. "
            "Slow smooth camera movement, realistic motion, no speech, no music."
        )
    },
}


def classify_sentence(text: str, context: Dict) -> str:
    """Classify sentence to pick best Flow template."""
    text_lower = text.lower()
    
    # Check for map/route keywords
    if any(kw in text_lower for kw in ["map", "route", "journey", "march", "trade", "border", "empire"]):
        return "map_video"
    
    # Check for person names
    if any(kw in text_lower for kw in ["he said", "she said", "born", "died", "ruled", "led", "founded"]):
        return "person_image"
    
    # Check for places
    if any(kw in text_lower for kw in ["city", "village", "mountain", "river", "desert", "temple", "palace"]):
        return "place_image"
    
    # Check for objects/artifacts
    if any(kw in text_lower for kw in ["coin", "manuscript", "weapon", "tool", "artifact", "document"]):
        return "object_image"
    
    # Check for events/battles
    if any(kw in text_lower for kw in ["battle", "fight", "war", "siege", "attack", "defended"]):
        return "event_video"
    
    # Default: hook video for first sentence, image for others
    return "hook_video" if context.get("is_first") else "place_image"


def generate_flow_prompts(episode_id: str, transcript_json: Path) -> List[FlowPrompt]:
    """Generate 20-24 Flow prompts from transcript and episode data."""
    # Load transcript
    transcript = json.loads(transcript_json.read_text(encoding="utf-8"))
    sentences = transcript.get("sentences", [])
    
    # Load episode
    ep_file = EPIS / f"{episode_id}.json"
    episode = json.loads(ep_file.read_text(encoding="utf-8"))
    scenes = episode.get("scenes", [])
    
    prompts = []
    flow_num = 1
    video_count = 0
    image_count = 0
    last_was_video = False
    
    # Group sentences by scene
    scene_sentences = {}
    for s in sentences:
        scene_num = s["scene"]
        if scene_num not in scene_sentences:
            scene_sentences[scene_num] = []
        scene_sentences[scene_num].append(s)
    
    # Generate prompts per scene
    for si in range(1, len(scenes) + 1):
        if si not in scene_sentences:
            continue
        
        sc = scenes[si - 1]
        sc_sentences = scene_sentences[si]
        
        # Distribute 1-2 prompts per scene
        prompts_per_scene = max(1, min(2, 24 // len(scenes)))
        
        for idx, sent in enumerate(sc_sentences[:prompts_per_scene]):
            if flow_num > 24:
                break
            
            # Determine type
            is_first = (si == 1 and idx == 0)
            template_key = classify_sentence(sent.get("said", sent.get("script", "")), {"is_first": is_first})
            template = FLOW_TEMPLATES.get(template_key, FLOW_TEMPLATES["place_image"])
            
            # Ensure Scene 1 Sentence 1 is VIDEO
            if is_first:
                template = FLOW_TEMPLATES["hook_video"]
            
            # Alternate VIDEO/IMAGE, no adjacent videos
            if template["type"] == "VIDEO" and (last_was_video or video_count >= 10):
                template = FLOW_TEMPLATES["place_image"]
            
            if template["type"] == "VIDEO":
                video_count += 1
            else:
                image_count += 1
            
            when_you_say = sent.get("said", sent.get("script", ""))[:100]
            
            prompt = FlowPrompt(
                number=flow_num,
                type_=template["type"],
                scene=si,
                sentence=sent["sentence"],
                when_you_say=when_you_say,
                description=template["description"].format(when_you_say=when_you_say),
                raw_header=""
            )
            
            # Build raw header
            prompt.raw_header = (
                f"=== {flow_num:02d} | {template['type']} | scene {si} | "
                f"sentence {sent['sentence']} | when you say: {when_you_say}"
            )
            
            prompts.append(prompt)
            flow_num += 1
            last_was_video = (template["type"] == "VIDEO")
    
    # Ensure minimum counts
    if video_count < 8:
        # Convert some images to videos
        for p in prompts:
            if video_count >= 8:
                break
            if p.type_ == "IMAGE" and p.scene > 1:
                p.type_ = "VIDEO"
                p.description = FLOW_TEMPLATES["event_video"]["description"].format(when_you_say=p.when_you_say)
                video_count += 1
                image_count -= 1
    
    log.info("Generated %d Flow prompts: %d VIDEO, %d IMAGE", len(prompts), video_count, image_count)
    return prompts


def write_prompts_file(episode_id: str, prompts: List[FlowPrompt]) -> Path:
    """Write PROMPTS.txt with headers and descriptions."""
    flow_dir = FLOW / episode_id
    flow_dir.mkdir(parents=True, exist_ok=True)
    prompts_file = flow_dir / "PROMPTS.txt"
    
    lines = [
        "Save each output in this folder as 01 ... NN (pictures .jpg, videos .mp4). Aspect ratio 16:9.",
        ""
    ]
    
    for p in prompts:
        lines.append(p.raw_header)
        lines.append(p.description)
        lines.append("")
    
    prompts_file.write_text("\n".join(lines), encoding="utf-8")
    log.info("Flow prompts written: %s", prompts_file)
    return prompts_file


def update_episode_with_flow(episode_id: str, prompts: List[FlowPrompt]) -> bool:
    """Update episode JSON with flow shot placements."""
    ep_file = EPIS / f"{episode_id}.json"
    episode = json.loads(ep_file.read_text(encoding="utf-8"))
    scenes = episode.get("scenes", [])
    
    # Add flow shots to scenes
    for p in prompts:
        si = p.scene - 1
        if 0 <= si < len(scenes):
            sc = scenes[si]
            if "shots" not in sc:
                sc["shots"] = []
            
            # Add flow shot at sentence position
            sc["shots"].append({
                "flow": p.number,
                "at": p.sentence,
                "stem": f"{p.scene:02d}{chr(96 + len([x for x in prompts if x.scene == p.scene and x.number <= p.number]))}"
            })
    
    # Save updated episode
    ep_file.write_text(json.dumps(episode, ensure_ascii=False, indent=1), encoding="utf-8")
    log.info("Episode JSON updated with flow shots: %s", ep_file)
    return True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Enhanced Flow Prompt Generator")
    parser.add_argument("episode", help="Episode ID (e.g., ev001 or 1)")
    parser.add_argument("--validate", action="store_true", help="Validate existing prompts")
    parser.add_argument("--regenerate", action="store_true", help="Regenerate from transcript")
    args = parser.parse_args()
    
    # Normalize episode ID
    ep = args.episode
    if ep.isdigit():
        ep = f"ev{int(ep):03d}"
    elif not ep.startswith("ev"):
        ep = f"ev{ep}"
    
    transcript_json = FLOW / ep / "transcript.json"
    if not transcript_json.exists():
        log.error("Transcript not found: %s", transcript_json)
        sys.exit(1)
    
    if args.validate:
        result = validate_flow_prompts(ep)
        if result.is_valid:
            print("✅ Flow prompts VALID")
        else:
            print("❌ Flow prompts INVALID")
            for e in result.errors:
                print(f"  - {e}")
        sys.exit(0 if result.is_valid else 1)
    
    # Generate prompts
    prompts = generate_flow_prompts(ep, transcript_json)
    write_prompts_file(ep, prompts)
    update_episode_with_flow(ep, prompts)
    
    print(f"✅ Generated {len(prompts)} Flow prompts for {ep}")
    print(f"File: {FLOW / ep / 'PROMPTS.txt'}")
    print("Next: Paste each prompt into Google Flow, save as 01.jpg/mp4...")


if __name__ == "__main__":
    main()