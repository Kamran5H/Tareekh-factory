"""Flow prompt validation.
Validates PROMPTS.txt against episode JSON:
- Scene/sentence references exist
- No duplicate flow numbers
- Correct format (headers with scene/sentence)
- Required fields present
"""
import re
from dataclasses import dataclass
from pathlib import Path

import pace
from settings import get_settings


@dataclass
class FlowPrompt:
    number: int
    type_: str  # "IMAGE" or "VIDEO"
    scene: int
    sentence: int
    when_you_say: str
    description: str
    raw_header: str


@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[str]
    warnings: list[str]
    prompts: list[FlowPrompt]
    duplicate_flow_numbers: list[int]
    missing_references: list[tuple[int, int]]  # (scene, sentence)


def parse_prompts_file(prompts_path: Path) -> list[FlowPrompt]:
    """Parse PROMPTS.txt into structured FlowPrompt objects."""
    content = prompts_path.read_text(encoding="utf-8")
    lines = content.splitlines()

    prompts = []
    current_prompt = None
    description_lines = []

    for line in lines:
        # Match header: === 07 | IMAGE | scene 5 | sentence 4 | when you say: <text>
        header_match = re.match(
            r'^===\s+(\d+)\s*\|\s*(IMAGE|VIDEO)\s*\|\s*scene\s+(\d+)\s*\|\s*sentence\s+(\d+)\s*\|\s*when you say:\s*(.+)$',
            line.strip()
        )

        if header_match:
            # Save previous prompt
            if current_prompt:
                current_prompt.description = "\n".join(description_lines).strip()
                prompts.append(current_prompt)

            # Start new prompt
            number = int(header_match.group(1))
            type_ = header_match.group(2)
            scene = int(header_match.group(3))
            sentence = int(header_match.group(4))
            when_you_say = header_match.group(5).strip()

            current_prompt = FlowPrompt(
                number=number,
                type_=type_,
                scene=scene,
                sentence=sentence,
                when_you_say=when_you_say,
                description="",
                raw_header=line.strip(),
            )
            description_lines = []
        elif current_prompt is not None:
            # Accumulate description lines
            description_lines.append(line)

    # Don't forget the last prompt
    if current_prompt:
        current_prompt.description = "\n".join(description_lines).strip()
        prompts.append(current_prompt)

    return prompts


def validate_prompts_against_episode(
    prompts: list[FlowPrompt],
    episode_data: dict,
) -> ValidationResult:
    """Validate parsed prompts against episode JSON."""
    errors = []
    warnings = []
    duplicate_flow_numbers = []
    missing_references = []

    # Build scene/sentence map from episode
    scenes = episode_data.get("scenes", [])
    scene_sentence_counts = {}
    for i, scene in enumerate(scenes, 1):
        narration = scene.get("narration_ur", "")
        # Count sentences (split on Urdu punctuation)
        sentences = [s.strip() for s in re.split(r'[۔؟!?]', narration) if s.strip()]
        scene_sentence_counts[i] = len(sentences)

    # Check for duplicate flow numbers
    flow_numbers = {}
    for p in prompts:
        if p.number in flow_numbers:
            duplicate_flow_numbers.append(p.number)
        else:
            flow_numbers[p.number] = p

    # Validate each prompt
    for p in prompts:
        # Check scene exists
        if p.scene not in scene_sentence_counts:
            errors.append(f"Flow {p.number}: Scene {p.scene} does not exist (episode has {len(scenes)} scenes)")
            missing_references.append((p.scene, p.sentence))
            continue

        # Check sentence exists in that scene
        max_sentence = scene_sentence_counts[p.scene]
        if p.sentence < 1 or p.sentence > max_sentence:
            errors.append(
                f"Flow {p.number}: Scene {p.scene} has only {max_sentence} sentences, "
                f"but prompt references sentence {p.sentence}"
            )
            missing_references.append((p.scene, p.sentence))

        # Check when_you_say is not empty
        if not p.when_you_say:
            warnings.append(f"Flow {p.number}: 'when you say' text is empty")

        # Check description is not empty
        if not p.description:
            warnings.append(f"Flow {p.number}: Description is empty")

        # Check video prompts have "Slow smooth camera movement" text
        if p.type_ == "VIDEO":
            desc_lower = p.description.lower()
            if "slow smooth camera movement" not in desc_lower:
                warnings.append(
                    f"Flow {p.number} (VIDEO): Description should contain "
                    f"'Slow smooth camera movement, realistic motion, no speech, no music.'"
                )

    # Check for adjacent videos (should not be adjacent)
    for i in range(len(prompts) - 1):
        if prompts[i].type_ == "VIDEO" and prompts[i + 1].type_ == "VIDEO":
            warnings.append(
                f"Flow {prompts[i].number} and {prompts[i + 1].number}: "
                f"Two VIDEO prompts are adjacent (should have IMAGE between them)"
            )

    # Check count
    image_count = sum(1 for p in prompts if p.type_ == "IMAGE")
    video_count = sum(1 for p in prompts if p.type_ == "VIDEO")
    total = len(prompts)

    if not pace.is_finished(episode_data.get("id", "")):       # any count works; these are only the recommended numbers
        for n, (lo, hi), what in ((total, pace.FLOW_TOTAL, "prompts"), (image_count, pace.FLOW_IMAGES, "IMAGE prompts"),
                                  (video_count, pace.FLOW_VIDEOS, "VIDEO prompts")):
            if not lo <= n <= hi:
                warnings.append(f"{n} {what} (recommended: {lo}-{hi})")

    # Check Scene 1 Sentence 1 has a VIDEO
    first_scene_first_sentence = False
    for p in prompts:
        if p.scene == 1 and p.sentence == 1:
            first_scene_first_sentence = True
            if p.type_ != "VIDEO":
                errors.append(
                    "Scene 1 Sentence 1 MUST be paired with a VIDEO prompt "
                    "(hook requires strongest Flow video)"
                )
            break

    if not first_scene_first_sentence:
        errors.append("No prompt found for Scene 1 Sentence 1 (required)")

    # Check no videos in last 20 seconds (approximate - last 2-3 scenes)
    # This is harder to validate without timing info, skip for now

    return ValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        prompts=prompts,
        duplicate_flow_numbers=duplicate_flow_numbers,
        missing_references=missing_references,
    )


def validate_flow_prompts(episode_id: str) -> ValidationResult:
    """Main validation entry point for an episode."""
    settings = get_settings()

    # Load episode JSON
    ep_file = settings.episodes_dir / f"{episode_id}.json"
    if not ep_file.exists():
        return ValidationResult(
            is_valid=False,
            errors=[f"Episode file not found: {ep_file}"],
            warnings=[],
            prompts=[],
            duplicate_flow_numbers=[],
            missing_references=[],
        )

    episode_data = json.loads(ep_file.read_text(encoding="utf-8"))

    # Load PROMPTS.txt
    prompts_file = settings.flow_dir / episode_id / "PROMPTS.txt"
    if not prompts_file.exists():
        return ValidationResult(
            is_valid=False,
            errors=[f"PROMPTS.txt not found: {prompts_file}"],
            warnings=[],
            prompts=[],
            duplicate_flow_numbers=[],
            missing_references=[],
        )

    prompts = parse_prompts_file(prompts_file)
    return validate_prompts_against_episode(prompts, episode_data)


def print_validation_result(result: ValidationResult):
    """Print human-readable validation result."""
    if result.is_valid:
        print("✓ Flow prompts VALID")
    else:
        print("✗ Flow prompts INVALID")

    if result.errors:
        print("\nErrors:")
        for e in result.errors:
            print(f"  ✗ {e}")

    if result.warnings:
        print("\nWarnings:")
        for w in result.warnings:
            print(f"  ⚠ {w}")

    if result.duplicate_flow_numbers:
        print(f"\nDuplicate flow numbers: {result.duplicate_flow_numbers}")

    if result.missing_references:
        print(f"\nMissing scene/sentence references: {result.missing_references}")

    print(f"\nTotal prompts: {len(result.prompts)}")
    img = sum(1 for p in result.prompts if p.type_ == "IMAGE")
    vid = sum(1 for p in result.prompts if p.type_ == "VIDEO")
    print(f"  IMAGE: {img}, VIDEO: {vid}")


# Add json import at top if not present
import json

if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.path.insert(0, str(Path(__file__).resolve().parent)); import channel
    ep_id = channel.ep(sys.argv[1]) if len(sys.argv) > 1 else channel.ep(1)
    if not (get_settings().flow_dir / ep_id / "PROMPTS.txt").exists():
        print(f"  {ep_id}: no PROMPTS.txt yet (Flow prompts are written after TRANSCRIBE)."); sys.exit(0)
    result = validate_flow_prompts(ep_id)
    print_validation_result(result)
    sys.exit(0 if result.is_valid else 1)
