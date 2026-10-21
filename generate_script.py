
import json
import os
import re
import sys
import time
from pathlib import Path

from google import genai
from google.genai import types


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"
STORY_FILE = ROOT / "output" / "selected_story.json"
CONFIG_FILE = ROOT / "config.json"

MODEL = os.getenv(
    "GEMINI_TEXT_MODEL",
    "gemini-3.5-flash-lite",
)

MINIMUM_TOTAL_CHARACTERS = 42000

SECTION_GOALS = [
    "Introduce the story, explain what happened, and establish why it matters.",
    "Explain the background, history, and events that led to the story.",
    "Examine the main people, organizations, decisions, and available evidence.",
    "Explore the causes, motivations, and wider context behind the story.",
    "Analyze public reactions, expert perspectives, and competing viewpoints.",
    "Explain the economic, political, social, or strategic consequences.",
    "Examine unresolved questions, risks, challenges, and possible developments.",
    "Explore effects on affected communities and relevant institutions.",
    "Examine another important dimension that has not yet been covered.",
    "Develop further relevant context and analysis without repetition.",
]


def read_json(path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def clean_response(text):
    text = text.strip()
    text = re.sub(r"\A```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```\s*\Z", "", text)
    text = re.sub(r"BEGIN_NARRATION", "", text, flags=re.I)
    text = re.sub(r"END_NARRATION", "", text, flags=re.I)
    return text.strip()


def generate_content_with_retry(client, prompt, max_retries=6):
    """Retry temporary Gemini service errors and rate limits."""

    for attempt in range(max_retries):
        try:
            return client.models.generate_content(
                model=MODEL,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.7,
                    max_output_tokens=3500,
                ),
            )

        except Exception as exc:
            message = str(exc).upper()

            retryable_codes = [
                "503",
                "UNAVAILABLE",
                "429",
                "RESOURCE_EXHAUSTED",
                "500",
                "INTERNAL",
                "408",
                "504",
                "DEADLINE_EXCEEDED",
                "TIMEOUT",
            ]

            retryable = any(
                code in message
                for code in retryable_codes
            )

            if not retryable or attempt == max_retries - 1:
                raise

            delay = min(60, 5 * (2 ** attempt))

            print(
                f"Temporary Gemini error: {exc}",
                flush=True,
            )
            print(
                f"Retrying in {delay} seconds "
                f"(retry {attempt + 1}/{max_retries})...",
                flush=True,
            )

            time.sleep(delay)

    raise RuntimeError("Gemini retries were exhausted.")


def make_prompt(
    story,
    section_number,
    previous_summary,
    current_total,
    minimum_total,
    is_conclusion=False,
):
    """Build a prompt without per-section character restrictions."""

    if is_conclusion:
        section_goal = (
            "Write the final concluding section of the complete episode. "
            "Bring together the major themes, explain their broader "
            "significance, acknowledge unresolved questions, and describe "
            "what developments listeners should watch next. End naturally. "
            "Do not repeat the entire episode or invent new facts."
        )
    elif section_number <= len(SECTION_GOALS):
        section_goal = SECTION_GOALS[section_number - 1]
    else:
        section_goal = (
            "Explore a distinct, relevant dimension of this news story "
            "that has not already been adequately covered. Add meaningful "
            "context, explanation, and analysis without repetition. "
            "Continue the narrative rather than concluding the episode."
        )

    return f"""
You are a professional long-form news podcast writer.

Write section {section_number} of a continuing podcast episode.

NEWS STORY
Headline: {story.get("title", "News story")}
Publisher: {story.get("source", "Unknown")}
Published: {story.get("published_at", "Unknown")}
Article URL: {story.get("url", "Not provided")}
RSS summary: {story.get("summary", "No summary supplied.")}

PURPOSE OF THIS SECTION
{section_goal}

PREVIOUS SECTION CONTEXT
{previous_summary or "This is the opening section."}

CURRENT EPISODE PROGRESS
The narration currently contains approximately {current_total} characters.
The full episode must contain at least {minimum_total} characters.

IMPORTANT LENGTH RULES
There is NO minimum character count for an individual section.
There is NO maximum character count for an individual section.
Write a complete, useful section of whatever length is appropriate.
Any non-empty narration section will be accepted.
The total length requirement applies to the entire episode, not each section.

WRITING RULES
1. Write natural, clear narration suitable for a news podcast.
2. Maintain a neutral, informative news-analysis tone.
3. Use full, developed paragraphs suitable for spoken narration.
4. Maintain continuity with earlier sections.
5. Avoid repeating information already adequately covered.
6. Do not invent quotations, statistics, events, or attributed claims.
7. Distinguish established facts from uncertainty and analysis.
8. The supplied RSS summary may be incomplete. Do not invent unsupported facts.
9. Do not claim to have researched sources you have not accessed.
10. Do not include a title, section heading, source list, citations,
    character count, greeting, or sign-off.
11. Do not describe your writing process or repeat these instructions.
12. Return only the spoken narration.
13. Do not include BEGIN_NARRATION or END_NARRATION markers.

{"This is the final section. Conclude the whole episode naturally." if is_conclusion else "This is a continuing section, not the final conclusion of the episode."}

Write only section {section_number}.
"""


def generate_section(
    client,
    story,
    section_number,
    previous_summary,
    current_total,
    minimum_total,
    is_conclusion=False,
):
    """
    Generate one section.

    There are deliberately no per-section minimum or maximum
    character checks. Only empty responses are rejected.
    """

    prompt = make_prompt(
        story=story,
        section_number=section_number,
        previous_summary=previous_summary,
        current_total=current_total,
        minimum_total=minimum_total,
        is_conclusion=is_conclusion,
    )

    for attempt in range(1, 4):
        label = "conclusion" if is_conclusion else "section"

        print(
            f"Generating {label} {section_number} "
            f"(attempt {attempt}/3)...",
            flush=True,
        )

        response = generate_content_with_retry(
            client,
            prompt,
        )

        response_text = response.text or ""
        narration = clean_response(response_text)

        if narration:
            print(
                f"Section {section_number}: "
                f"{len(narration)} characters. Accepted.",
                flush=True,
            )
            return narration

        print(
            "Gemini returned an empty section. Trying again.",
            flush=True,
        )

        time.sleep(2)

    raise RuntimeError(
        f"Section {section_number} returned no narration "
        "after three attempts."
    )


def save_progress(path, story, sections, minimum_total):
    narration = "\n\n".join(sections).strip()

    data = {
        "headline": story.get("title", ""),
        "completed_sections": len(sections),
        "current_narration_characters": len(narration),
        "minimum_required_characters": minimum_total,
        "minimum_reached": len(narration) >= minimum_total,
        "sections": sections,
    }

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )


def save_final_files(story, sections, minimum_total):
    """Create the full script and narration-only output."""

    narration_text = "\n\n".join(sections).strip()
    actual_length = len(narration_text)

    if actual_length < minimum_total:
        raise RuntimeError(
            f"Final narration contains {actual_length} characters. "
            f"At least {minimum_total} are required."
        )

    script_parts = [
        f"EPISODE_TITLE: {story.get('title', 'News podcast')}",
        "EPISODE_METADATA:",
        f"Source: {story.get('source', 'Unknown')}",
        f"Article URL: {story.get('url', 'Not provided')}",
        f"Minimum narration characters: {minimum_total}",
        f"Generated sections: {len(sections)}",
        "",
    ]

    for number, narration in enumerate(sections, start=1):
        script_parts.extend(
            [
                f"BEGIN_SECTION_{number}",
                "BEGIN_NARRATION",
                narration,
                "END_NARRATION",
                f"END_SECTION_{number}",
                "",
            ]
        )

    script_path = OUTPUT_DIR / "script.md"
    narration_path = OUTPUT_DIR / "narration.txt"

    script_path.write_text(
        "\n".join(script_parts),
        encoding="utf-8",
    )

    narration_path.write_text(
        narration_text,
        encoding="utf-8",
    )

    print("", flush=True)
    print("=" * 55, flush=True)
    print("SCRIPT GENERATION COMPLETE", flush=True)
    print(f"Headline: {story.get('title', '')}", flush=True)
    print(f"Sections generated: {len(sections)}", flush=True)
    print(f"Total narration characters: {actual_length}", flush=True)
    print(f"Minimum required: {minimum_total}", flush=True)
    print(f"Full script: {script_path}", flush=True)
    print(f"Narration only: {narration_path}", flush=True)
    print("=" * 55, flush=True)


def main():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing from GitHub Actions Secrets."
        )

    if not CONFIG_FILE.exists():
        raise FileNotFoundError(
            f"Configuration file not found: {CONFIG_FILE}"
        )

    if not STORY_FILE.exists():
        raise FileNotFoundError(
            "Selected story not found. Run fetch_news.py first."
        )

    config = read_json(CONFIG_FILE)
    story = read_json(STORY_FILE)

    if not story.get("title"):
        raise ValueError("The selected story has no headline.")

    minimum_total = max(
        MINIMUM_TOTAL_CHARACTERS,
        int(config.get("minimum_narration_characters", 50000)),
    )

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    client = genai.Client(
        api_key=api_key,
    )

    completed = []
    previous_summary = ""
    progress_file = OUTPUT_DIR / "sections_progress.json"

    print("=" * 55, flush=True)
    print("DYNAMIC-LENGTH PODCAST SCRIPT GENERATOR", flush=True)
    print(f"Model: {MODEL}", flush=True)
    print(f"Story: {story['title']}", flush=True)
    print(f"Minimum total narration: {minimum_total}", flush=True)
    print("Per-section character limits: NONE", flush=True)
    print("Maximum section count: NONE", flush=True)
    print("=" * 55, flush=True)

    # Generate continuing sections until the combined narration
    # reaches the required total. No section is rejected for length.
    while True:
        current_narration = "\n\n".join(completed).strip()
        current_total = len(current_narration)

        if current_total >= minimum_total:
            print(
                f"Minimum reached: {current_total} characters.",
                flush=True,
            )
            break

        section_number = len(completed) + 1

        narration = generate_section(
            client=client,
            story=story,
            section_number=section_number,
            previous_summary=previous_summary,
            current_total=current_total,
            minimum_total=minimum_total,
            is_conclusion=False,
        )

        completed.append(narration)

        current_narration = "\n\n".join(completed).strip()
        current_total = len(current_narration)

        previous_summary = "\n".join(
            section[:1500] for section in completed[-3:]
        )[-3000:]

        save_progress(
            progress_file,
            story,
            completed,
            minimum_total,
        )

        print(
            f"Progress saved: {len(completed)} sections, "
            f"{current_total}/{minimum_total} characters.",
            flush=True,
        )

    # Once the minimum is reached, produce a separate conclusion.
    # It is also accepted at any non-zero length.
    conclusion_number = len(completed) + 1

    current_narration = "\n\n".join(completed).strip()
    current_total = len(current_narration)

    conclusion = generate_section(
        client=client,
        story=story,
        section_number=conclusion_number,
        previous_summary=previous_summary,
        current_total=current_total,
        minimum_total=minimum_total,
        is_conclusion=True,
    )

    completed.append(conclusion)

    save_progress(
        progress_file,
        story,
        completed,
        minimum_total,
    )

    save_final_files(
        story,
        completed,
        minimum_total,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            f"ERROR: {type(exc).__name__}: {exc}",
            file=sys.stderr,
            flush=True,
        )
        sys.exit(1)
