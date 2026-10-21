
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"
SCRIPT_FILE = OUTPUT_DIR / "script.md"
NARRATION_FILE = OUTPUT_DIR / "narration.txt"
CONFIG_FILE = ROOT / "config.json"

ABSOLUTE_MINIMUM_CHARACTERS = 50000


def main():
    if not SCRIPT_FILE.exists():
        raise FileNotFoundError(
            f"{SCRIPT_FILE} is missing. Generate the script first."
        )

    if CONFIG_FILE.exists():
        with CONFIG_FILE.open("r", encoding="utf-8") as file:
            config = json.load(file)
    else:
        config = {}

    minimum_required = max(
        ABSOLUTE_MINIMUM_CHARACTERS,
        int(config.get("minimum_narration_characters", 50000)),
    )

    script_text = SCRIPT_FILE.read_text(encoding="utf-8")

    begin_count = script_text.count("BEGIN_NARRATION")
    end_count = script_text.count("END_NARRATION")

    if begin_count == 0:
        raise RuntimeError(
            "No narration sections were found in script.md."
        )

    if begin_count != end_count:
        raise RuntimeError(
            f"Narration markers do not match: "
            f"{begin_count} BEGIN markers and {end_count} END markers."
        )

    pattern = re.compile(
        r"BEGIN_NARRATION\s*(.*?)\s*END_NARRATION",
        re.DOTALL,
    )

    matches = pattern.findall(script_text)

    if len(matches) != begin_count:
        raise RuntimeError(
            "Some narration blocks could not be extracted safely."
        )

    sections = []

    for number, block in enumerate(matches, start=1):
        narration = block.strip()

        if not narration:
            raise RuntimeError(
                f"Narration section {number} is empty."
            )

        if "BEGIN_NARRATION" in narration or "END_NARRATION" in narration:
            raise RuntimeError(
                f"Unexpected narration markers inside section {number}."
            )

        sections.append(narration)

    narration_text = "\n\n".join(sections).strip()
    actual_length = len(narration_text)

    print(f"Sections found: {len(sections)}", flush=True)
    print(
        f"Narration characters: {actual_length}",
        flush=True,
    )
    print(
        f"Minimum required: {minimum_required}",
        flush=True,
    )

    if actual_length < minimum_required:
        raise RuntimeError(
            f"Narration is only {actual_length} characters. "
            f"At least {minimum_required} are required."
        )

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    NARRATION_FILE.write_text(
        narration_text,
        encoding="utf-8",
    )

    print("SCRIPT VALIDATION COMPLETE", flush=True)
    print(f"Extracted narration: {NARRATION_FILE}", flush=True)
    print(f"Number of sections: {len(sections)}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
