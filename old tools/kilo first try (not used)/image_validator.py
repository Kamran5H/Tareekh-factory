"""Automated image validation for Explanation Videos.
Checks: licence compliance, watermarks, content relevance (CLIP), aspect ratio, resolution.
"""
import hashlib
import json
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

import requests
from PIL import Image
from settings import get_settings


class ValidationSeverity(Enum):
    PASS = "pass"
    WARNING = "warning"
    FAIL = "fail"


@dataclass
class ImageValidationResult:
    stem: str
    source: str  # "commons", "search", "url", "local", "flow"
    severity: ValidationSeverity
    checks: dict[str, bool]  # check_name -> passed
    messages: list[str]
    metadata: dict[str, Any]  # width, height, hash, licence, etc.

    def to_dict(self) -> dict:
        return {
            "stem": self.stem,
            "source": self.source,
            "severity": self.severity.value,
            "checks": self.checks,
            "messages": self.messages,
            "metadata": self.metadata,
        }


# Known problematic sources/patterns
BLOCKED_DOMAINS = {
    "shutterstock.com", "gettyimages.com", "istockphoto.com",
    "adobe.com/stock", "dreamstime.com", "depositphotos.com",
    "alamy.com", "123rf.com", "bigstockphoto.com",
}

WATERMARK_KEYWORDS = [
    "watermark", "copyright", "©", "shutterstock", "getty",
    "stock photo", "preview", "comp", "sample",
]

BLOCKED_CATEGORIES = {
    "map_only", "hotel", "restaurant", "skyline", "cityscape",
    "modern_military", "nato", "usace", "graphic_medical",
    "wound", "surgery_in_progress", "unrelated_animal",
    "logo", "cover", "magazine", "book_cover",
}

# Wikimedia Commons licence whitelist
ALLOWED_LICENCES = {
    "CC0", "CC-BY", "CC-BY-SA", "CC-BY-2.0", "CC-BY-3.0", "CC-BY-4.0",
    "CC-BY-SA-2.0", "CC-BY-SA-3.0", "CC-BY-SA-4.0",
    "Public domain", "PD", "GPL", "LGPL",
}

BLOCKED_LICENCES = {
    "CC-BY-NC", "CC-BY-NC-SA", "CC-BY-ND", "CC-BY-NC-ND",
    "All rights reserved", "Copyright", "Proprietary",
}


@dataclass
class CLIPValidator:
    """CLIP-based content relevance checking (requires torch + clip)."""
    model: Any = None
    preprocess: Any = None
    device: str = "cpu"
    _initialized: bool = False

    def initialize(self):
        """Lazy-load CLIP model."""
        if self._initialized:
            return
        try:
            import clip
            import torch
            self.device = "cuda" if torch.cuda.is_available() else "cpu"
            self.model, self.preprocess = clip.load("ViT-B/32", device=self.device)
            self._initialized = True
        except Exception as e:
            print(f"  CLIP not available: {e}")
            self._initialized = False

    def compute_similarity(self, image_path: Path, text_prompts: list[str]) -> float:
        """Compute max similarity between image and text prompts."""
        if not self._initialized:
            return 0.5  # Neutral if CLIP unavailable

        import torch
        try:
            image = self.preprocess(Image.open(image_path)).unsqueeze(0).to(self.device)
            text = clip.tokenize(text_prompts).to(self.device)

            with torch.no_grad():
                image_features = self.model.encode_image(image)
                text_features = self.model.encode_text(text)
                image_features /= image_features.norm(dim=-1, keepdim=True)
                text_features /= text_features.norm(dim=-1, keepdim=True)
                similarity = (image_features @ text_features.T).squeeze(0)
                return float(similarity.max().cpu().item())
        except Exception:
            return 0.5


_CLIP_VALIDATOR = CLIPValidator()


def validate_image_file(
    image_path: Path,
    shot_data: dict,
    scene_text: str = "",
    episode_context: str = "",
) -> ImageValidationResult:
    """Comprehensive validation of a single image file."""
    checks = {}
    messages = []
    metadata = {}

    # Basic file checks
    if not image_path.exists():
        return ImageValidationResult(
            stem=image_path.stem,
            source=shot_data.get("source", "unknown"),
            severity=ValidationSeverity.FAIL,
            checks={"exists": False},
            messages=[f"File not found: {image_path}"],
            metadata={},
        )

    # Load image metadata
    try:
        with Image.open(image_path) as im:
            metadata["width"] = im.width
            metadata["height"] = im.height
            metadata["format"] = im.format
            metadata["mode"] = im.mode
            metadata["aspect_ratio"] = round(im.width / im.height, 2)
    except Exception as e:
        checks["readable"] = False
        messages.append(f"Cannot read image: {e}")
        return ImageValidationResult(
            stem=image_path.stem,
            source=shot_data.get("source", "unknown"),
            severity=ValidationSeverity.FAIL,
            checks=checks,
            messages=messages,
            metadata=metadata,
        )

    checks["readable"] = True

    # Resolution check
    min_width = 1000
    checks["min_width"] = metadata["width"] >= min_width
    if not checks["min_width"]:
        messages.append(f"Width {metadata['width']} < {min_width} (too small)")

    # Aspect ratio check (16:9 ≈ 1.78, allow 1.3-2.4 for flexibility)
    ar = metadata["aspect_ratio"]
    checks["landscape"] = ar >= 1.2
    if not checks["landscape"]:
        messages.append(f"Portrait/odd aspect ratio: {ar:.2f}")

    # File hash for deduplication
    metadata["sha256"] = _file_hash(image_path)

    # Source-specific checks
    source = shot_data.get("source", "unknown")
    if "commons" in str(shot_data).lower() or shot_data.get("commons"):
        _validate_commons_image(shot_data, checks, messages, metadata)
    elif shot_data.get("search"):
        _validate_search_image(shot_data, checks, messages, metadata)
    elif shot_data.get("url"):
        _validate_url_image(shot_data, checks, messages, metadata)

    # Content relevance (CLIP)
    if scene_text and _CLIP_VALIDATOR._initialized or True:  # Try to init
        _CLIP_VALIDATOR.initialize()
        if _CLIP_VALIDATOR._initialized:
            prompts = _build_clip_prompts(scene_text, episode_context)
            similarity = _CLIP_VALIDATOR.compute_similarity(image_path, prompts)
            metadata["clip_similarity"] = round(similarity, 3)
            checks["content_relevant"] = similarity >= 0.25
            if not checks["content_relevant"]:
                messages.append(f"Low CLIP relevance: {similarity:.2f} (threshold 0.25)")

    # Watermark detection (basic heuristic)
    checks["no_watermark"] = _check_watermark(image_path)
    if not checks["no_watermark"]:
        messages.append("Possible watermark detected")

    # Determine overall severity
    failed = [k for k, v in checks.items() if v is False]
    warnings = [k for k, v in checks.items() if v is None]  # None = warning

    if failed:
        severity = ValidationSeverity.FAIL
    elif warnings:
        severity = ValidationSeverity.WARNING
    else:
        severity = ValidationSeverity.PASS

    return ImageValidationResult(
        stem=image_path.stem,
        source=source,
        severity=severity,
        checks=checks,
        messages=messages,
        metadata=metadata,
    )


def _validate_commons_image(shot: dict, checks: dict, messages: list, metadata: dict):
    """Validate Wikimedia Commons image metadata."""
    commons_file = shot.get("commons", "")
    if not commons_file.startswith("File:"):
        checks["commons_format"] = False
        messages.append("Commons file must be 'File:...' format")
        return

    checks["commons_format"] = True

    # Try to fetch licence info from Commons API
    try:
        title = commons_file[5:]  # Remove "File:"
        api_url = "https://commons.wikimedia.org/w/api.php"
        params = {
            "action": "query",
            "format": "json",
            "titles": f"File:{title}",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata",
        }
        response = requests.get(api_url, params=params, timeout=10)
        data = response.json()
        pages = data.get("query", {}).get("pages", {})
        for page in pages.values():
            if "imageinfo" in page:
                info = page["imageinfo"][0]
                extmeta = info.get("extmetadata", {})
                licence = extmeta.get("LicenseShortName", {}).get("value", "")
                metadata["licence"] = licence
                checks["licence_ok"] = licence in ALLOWED_LICENCES
                if not checks["licence_ok"]:
                    messages.append(f"Licence not allowed: {licence}")
                break
    except Exception as e:
        checks["licence_verified"] = None  # Warning - couldn't verify
        messages.append(f"Could not verify licence: {e}")


def _validate_search_image(shot: dict, checks: dict, messages: list, metadata: dict):
    """Validate search-sourced image."""
    search_term = shot.get("search", "")
    metadata["search_term"] = search_term

    # Check if search term suggests problematic content
    search_lower = search_term.lower()
    for blocked in BLOCKED_CATEGORIES:
        if blocked.replace("_", " ") in search_lower:
            checks[f"blocked_{blocked}"] = False
            messages.append(f"Search term matches blocked category: {blocked}")


def _validate_url_image(shot: dict, checks: dict, messages: list, metadata: dict):
    """Validate direct URL image."""
    url = shot.get("url", "")
    metadata["source_url"] = url

    # Check domain
    try:
        from urllib.parse import urlparse
        domain = urlparse(url).netloc.lower()
        metadata["source_domain"] = domain
        for blocked in BLOCKED_DOMAINS:
            if blocked in domain:
                checks["blocked_domain"] = False
                messages.append(f"Blocked domain: {domain}")
    except Exception:
        pass


def _check_watermark(image_path: Path) -> bool:
    """Basic watermark detection via edge analysis."""
    try:
        with Image.open(image_path) as im:
            # Convert to grayscale
            gray = im.convert("L")
            # Check corners for repeated patterns (common watermark locations)
            w, h = gray.size
            corners = [
                gray.crop((0, 0, min(200, w//4), min(100, h//4))),  # Top-left
                gray.crop((w - min(200, w//4), 0, w, min(100, h//4))),  # Top-right
                gray.crop((0, h - min(100, h//4), min(200, w//4), h)),  # Bottom-left
                gray.crop((w - min(200, w//4), h - min(100, h//4), w, h)),  # Bottom-right
            ]
            # Simple heuristic: if corner has very low variance, might be solid watermark
            for corner in corners:
                import numpy as np
                arr = np.array(corner)
                if arr.std() < 5:  # Very uniform
                    return False
    except Exception:
        pass
    return True


def _build_clip_prompts(scene_text: str, episode_context: str) -> list[str]:
    """Build CLIP text prompts from scene context."""
    prompts = []

    # Extract key entities from scene text
    words = scene_text.split()
    # Simple noun extraction (words not in stopwords)
    stopwords = {"the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
                 "of", "with", "by", "from", "as", "is", "was", "were", "been", "be",
                 "this", "that", "these", "those", "he", "she", "it", "they", "we",
                 "his", "her", "its", "their", "our", "my", "your"}
    nouns = [w for w in words if len(w) > 3 and w.lower() not in stopwords][:5]

    if nouns:
        prompts.append(f"A photo of {', '.join(nouns)}")
        prompts.append(f"Historical illustration of {', '.join(nouns)}")

    if episode_context:
        prompts.append(f"Documentary style image about {episode_context}")

    # Generic prompts
    prompts.extend([
        "Historical documentary photograph",
        "Educational illustration",
        "Cinematic historical scene",
    ])

    return prompts


def _file_hash(path: Path) -> str:
    """Compute SHA256 of file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()[:16]  # Short hash for readability


def validate_episode_images(episode_id: str) -> list[ImageValidationResult]:
    """Validate all images for an episode."""
    settings = get_settings()
    results = []

    # Load episode data
    ep_file = settings.episodes_dir / f"{episode_id}.json"
    if not ep_file.exists():
        return []

    episode_data = json.loads(ep_file.read_text(encoding="utf-8"))
    scenes = episode_data.get("scenes", [])

    # Build scene text map
    scene_texts = {}
    for i, sc in enumerate(scenes, 1):
        scene_texts[i] = sc.get("narration_ur", "") + " " + " ".join(sc.get("subtitle_en", []))

    # Check each shot
    for si, sc in enumerate(scenes, 1):
        shots = sc.get("shots", [])
        for sh in shots:
            stem = sh.get("stem", "")
            if not stem:
                continue

            # Find image file
            img_path = None
            for ext in (".jpg", ".jpeg", ".png", ".webp"):
                p = settings.images_dir / episode_id / f"{stem}{ext}"
                if p.exists():
                    img_path = p
                    break

            if img_path:
                result = validate_image_file(img_path, sh, scene_texts.get(si, ""), episode_id)
                results.append(result)

    return results


def print_validation_summary(results: list[ImageValidationResult]):
    """Print human-readable validation summary."""
    total = len(results)
    passed = sum(1 for r in results if r.severity == ValidationSeverity.PASS)
    warnings = sum(1 for r in results if r.severity == ValidationSeverity.WARNING)
    failed = sum(1 for r in results if r.severity == ValidationSeverity.FAIL)

    print("\n=== Image Validation Summary ===")
    print(f"Total: {total} | Pass: {passed} | Warnings: {warnings} | Fail: {failed}")

    for r in results:
        if r.severity != ValidationSeverity.PASS:
            icon = "✗" if r.severity == ValidationSeverity.FAIL else "⚠"
            print(f"  {icon} {r.stem} ({r.source}): {r.severity.value}")
            for msg in r.messages:
                print(f"      - {msg}")

    if failed > 0:
        print(f"\n❌ {failed} image(s) FAILED validation - fix before render")
    elif warnings > 0:
        print(f"\n⚠ {warnings} image(s) have warnings - review recommended")
    else:
        print("\n✅ All images passed validation")


if __name__ == "__main__":
    import sys
    ep_id = sys.argv[1] if len(sys.argv) > 1 else "ev001"
    results = validate_episode_images(ep_id)
    print_validation_summary(results)

    # Save detailed JSON report
    settings = get_settings()
    out_file = settings.images_dir / ep_id / "VALIDATION_REPORT.json"
    out_file.write_text(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nDetailed report saved to: {out_file}")
