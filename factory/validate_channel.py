"""Validate CHANNEL.txt format."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from settings import get_settings


def validate_channel(filepath: Path) -> list[str]:
    errors = []
    content = filepath.read_text(encoding="utf-8").strip()
    lines = [line.strip() for line in content.splitlines() if line.strip() and not line.strip().startswith("#")]

    expected_keys = {"name", "name_ur", "hashtag", "channel_id", "link", "prefix"}
    found_keys = set()

    for line in lines:
        if "=" not in line:
            errors.append(f"Invalid line (no '='): {line}")
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip()

        if key not in expected_keys:
            errors.append(f"Unknown key: {key}")
            continue

        if key in found_keys:
            errors.append(f"Duplicate key: {key}")
            continue
        found_keys.add(key)

        # Value validation
        if key == "name" and not val:
            errors.append("name cannot be empty")
        if key == "hashtag" and val and not val.startswith("#"):
            errors.append("hashtag should start with #")
        if key == "channel_id" and val and not val.startswith("UC"):
            errors.append("channel_id should start with UC")
        if key == "prefix" and val and not re.match(r"^[a-z]{2,4}$", val):
            errors.append("prefix should be 2-4 lowercase letters (e.g., 'ev', 'tk')")

    missing = expected_keys - found_keys
    if missing:
        errors.append(f"Missing keys: {', '.join(sorted(missing))}")

    return errors


def main():
    settings = get_settings()
    channel_file = settings.root / "CHANNEL.txt"

    if len(sys.argv) > 1:
        channel_file = Path(sys.argv[1])

    errors = validate_channel(channel_file)
    if errors:
        print(f"❌ {channel_file.name}: {len(errors)} error(s)")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)
    else:
        print(f"✓ {channel_file.name} valid")
        sys.exit(0)


if __name__ == "__main__":
    main()
