
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
EPISODE_DIR = ROOT / "output" / "episode"

SCRIPT_FILE = EPISODE_DIR / "script.md"
NARRATION_FILE = EPISODE_DIR / "narration.txt"
CONFIG_FILE = ROOT / "config.json"


def main():
    if not SCRIPT_FILE.exists():
        raise FileNotFoundError(
            "script.md is missing. Generate the script first."
        )

    with CONFIG_FILE.open("r", encoding="utf-8") as f:
        config = json.load(f)

    script = SCRIPT_FILE.read_text(encoding="utf-8")

    # Only accept properly marked narration sections.
    pattern = re.compile(
        r"BEGIN_NARRATION\s*(.*?)\s*END_NARRATION",
        re.DOTALL
    )

    sections = pattern.findall(script)

    if len(sections) != 8:
        raise ValueError(
            f"Expected 8 narration sections; found {len(sections)}. "
            "Refusing to send an incorrectly formatted script to TTS."
        )

    # Reject unmatched or malformed markers.
    if (
        script.count("BEGIN_NARRATION") != 8
        or script.count("END_NARRATION") != 8
    ):
        raise ValueError("Narration markers are missing or malformed.")

    narrations = []

    for number, section in enumerate(sections, start=1):
        text = section.strip()

        if not text:
            raise ValueError(
                f"Narration section {number} is empty."
            )

        # Refuse nested or leaked control markers.
        if re.search(
            r"BEGIN_|END_|EPISODE_TITLE:|EPISODE_METADATA:",
            text,
            re.IGNORECASE
        ):
            raise ValueError(
                f"Unexpected control text in section {number}."
            )

        narrations.append(text)

    narration = "\n\n".join(narrations).strip()
    char_count = len(narration)

    target = int(config.get("script_target_characters", 40000))
    minimum = int(target * 0.90)
    maximum = int(target * 1.10)

    print(f"Extracted narration: {char_count} characters")

    if not minimum <= char_count <= maximum:
        raise ValueError(
            f"Narration length is outside the allowed range "
            f"({minimum}-{maximum} characters)."
        )

    EPISODE_DIR.mkdir(parents=True, exist_ok=True)

    # This file contains only text extracted from narration markers.
    NARRATION_FILE.write_text(
        narration + "\n",
        encoding="utf-8"
    )

    print("Narration validation successful.")
    print(f"Saved narration to: {NARRATION_FILE}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
