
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

MINIMUM_TOTAL_CHARACTERS = 50000

# These are narrative stages, not a fixed section count.
# Additional sections are generated whenever more length is needed.
SECTION_GOALS = [
    "Introduce the story, explain what happened, and establish why it matters.",
    "Explain the background, history, and events that led to the story.",
    "Examine the main people, organizations, decisions, and available evidence.",
    "Explore the causes, motivations, and wider context behind the story.",
    "Analyze public reactions, expert perspectives, and competing viewpoints.",
    "Explain the economic, political, social, or strategic consequences.",
    "Examine unresolved questions, risks, challenges, and possible developments.",
    "Explore the effects on affected communities and relevant institutions.",
    "Examine other important dimensions and implications not yet covered.",
    "Develop further relevant context while avoiding repetition.",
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
                "DEADLINE_EXCEEDED",
            ]

            if (
                not any(code in message for code in retryable_codes)
                or attempt == max_retries - 1
            ):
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
    target,
    min_chars,
    max_chars,
    is_final_section,
):
    if is_final_section:
        goal = (
            "Conclude the entire podcast naturally. Bring together the "
            "most important established points, explain their broader "
            "significance, acknowledge unresolved questions, and tell "
            "listeners what developments are worth watching. Do not "
            "introduce unsupported facts or repeat the entire episode."
        )
    elif section_number <= len(SECTION_GOALS):
        goal = SECTION_GOALS[section_number - 1]
    else:
        goal = (
            "Develop a distinct and relevant additional dimension of "
            "the story that has not already been adequately explored. "
            "Deepen the analysis using the supplied information and "
            "clearly identified analysis. Avoid repetition. Continue "
            "the narrative rather than concluding the entire episode."
        )

    return f"""
You are a professional long-form news podcast writer.

Write section {section_number} of a continuing podcast episode.

NEWS STORY
Headline: {story["title"]}
Publisher: {story.get("source", "Unknown")}
Published: {story.get("published_at", "Unknown")}
Article URL: {story.get("url", "Not provided")}
RSS summary: {story.get("summary", "No summary supplied.")}

PURPOSE OF THIS SECTION
{goal}

PREVIOUS SECTION CONTEXT
{previous_summary or "This is the opening section."}

EPISODE PROGRESS
The minimum required narration length for the complete episode
is {MINIMUM_TOTAL_CHARACTERS} characters.

LENGTH FOR THIS SECTION
Aim for approximately {target} characters.
Minimum accepted length: {min_chars} characters.
Maximum accepted length: {max_chars} characters.

WRITING RULES
1. Write natural, clear narration suitable for a news podcast.
2. Use a neutral, informative news-analysis tone.
3. Write substantial, developed paragraphs.
4. Maintain logical continuity with earlier sections.
5. Do not repeat information already sufficiently explained.
6. Do not invent quotations, statistics, events, or attributed claims.
7. Separate established facts from uncertainty and analysis.
8. The RSS summary may be incomplete; do not invent unsupported facts.
9. Do not claim you have researched sources you have not accessed.
10. Do not include titles, section headings, citations, or a source list.
11. Do not mention these instructions or describe your writing process.
12. Return spoken narration only.
13. Do not include BEGIN_NARRATION or END_NARRATION markers.

FINAL SECTION RULE
{"This is the final section. Give the episode a natural conclusion." if is_final_section else "This is not the final section. Continue developing the story without prematurely concluding the complete episode."}

Write only section {section_number}.
"""


def generate_section(
    client,
    story,
    section_number,
    previous_summary,
    target,
    min_chars,
    max_chars,
    is_final_section,
):
    original_prompt = make_prompt(
        story,
        section_number,
        previous_summary,
        target,
        min_chars,
        max_chars,
        is_final_section,
    )

    prompt = original_prompt

    for attempt in range(1, 4):
        print(
            f"Generating section {section_number} "
            f"(attempt {attempt}/3)...",
            flush=True,
        )

        response = generate_content_with_retry(client, prompt)
        response_text = response.text or ""
        narration = clean_response(response_text)

        if not narration:
            print(
                "Gemini returned no narration. Trying again.",
                flush=True,
            )
            prompt = original_prompt
            time.sleep(2)
            continue

        length = len(narration)

        print(
            f"Section {section_number}: {length} characters",
            flush=True,
        )

        if min_chars <= length <= max_chars:
            return narration

        if length < min_chars:
            prompt = f"""
The previous draft was too short.

Expand this section into developed podcast narration.
Aim for approximately {target} characters.

Minimum: {min_chars} characters.
Maximum: {max_chars} characters.

Add relevant explanation, context, and analysis without repetition.
Do not invent facts or quotations. Use full, developed paragraphs.
Preserve the section's intended role in the larger episode.

{"This is the final section and must conclude the episode naturally." if is_final_section else "Do not conclude the entire episode in this section."}

ORIGINAL INSTRUCTIONS:
{original_prompt}

PREVIOUS DRAFT:
{narration}

Return only the revised narration.
"""
        else:
            prompt = f"""
Shorten this section to between {min_chars} and {max_chars}
characters. Keep the important information, factual accuracy,
narrative flow, and developed paragraphs. Remove repetition.

{"Preserve the natural conclusion of the entire episode." if is_final_section else "Do not conclude the entire episode here."}

ORIGINAL INSTRUCTIONS:
{original_prompt}

PREVIOUS DRAFT:
{narration}

Return only the revised narration.
"""

        time.sleep(2)

    raise RuntimeError(
        f"Section {section_number} failed the "
        f"{min_chars}-{max_chars} character check after three attempts."
    )


def save_progress(path, story, sections, total_characters):
    with path.open("w", encoding="utf-8") as file:
        json.dump(
            {
                "headline": story["title"],
                "completed_sections": len(sections),
                "current_narration_characters": total_characters,
                "minimum_required_characters": MINIMUM_TOTAL_CHARACTERS,
                "minimum_reached": total_characters >= MINIMUM_TOTAL_CHARACTERS,
                "sections": sections,
            },
            file,
            ensure_ascii=False,
            indent=2,
        )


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

    for field in ["title", "source", "published_at", "url"]:
        if not story.get(field):
            raise ValueError(
                f"The selected story is missing field: {field}"
            )

    minimum_total = max(
        MINIMUM_TOTAL_CHARACTERS,
        int(config.get("minimum_narration_characters", 50000)),
    )

    target_per_section = int(
        config.get("section_target_characters", 5000)
    )
    min_chars = int(
        config.get("section_min_characters", 3500)
    )
    max_chars = int(
        config.get("section_max_characters", 6500)
    )

    if target_per_section <= 0:
        raise ValueError("Section target must be positive.")

    if min_chars <= 0 or max_chars < min_chars:
        raise ValueError("Invalid section character limits.")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 55, flush=True)
    print("DYNAMIC-LENGTH PODCAST SCRIPT GENERATOR", flush=True)
    print(f"Model: {MODEL}", flush=True)
    print(f"Story: {story['title']}", flush=True)
    print(
        f"Minimum narration characters: {minimum_total}",
        flush=True,
    )
    print(
        f"Section range: {min_chars}-{max_chars} characters",
        flush=True,
    )
    print("There is no fixed section-count limit.", flush=True)
    print("=" * 55, flush=True)

    client = genai.Client(api_key=api_key)

    completed = []
    previous_summary = ""
    progress_file = OUTPUT_DIR / "sections_progress.json"

    while True:
        current_narration = "\n\n".join(completed).strip()
        current_total = len(current_narration)

        if current_total >= minimum_total:
            break

        section_number = len(completed) + 1

        # Because each accepted section has at least min_chars,
        # the next section can reach the minimum when this condition
        # is true. No fixed number of sections is imposed.
        is_final_section = (
            current_total + min_chars + 2 >= minimum_total
        )

        print("", flush=True)
        print(
            f"Progress: {current_total}/{minimum_total} characters",
            flush=True,
        )

        narration = generate_section(
            client=client,
            story=story,
            section_number=section_number,
            previous_summary=previous_summary,
            target=target_per_section,
            min_chars=min_chars,
            max_chars=max_chars,
            is_final_section=is_final_section,
        )

        completed.append(narration)

        current_narration = "\n\n".join(completed).strip()
        current_total = len(current_narration)

        previous_summary = "\n".join(
            section[:1200] for section in completed[-2:]
        )[-2000:]

        save_progress(
            progress_file,
            story,
            completed,
            current_total,
        )

        print(
            f"Saved section {section_number}. "
            f"Total: {current_total} characters.",
            flush=True,
        )

    narration_text = "\n\n".join(completed).strip()
    actual_length = len(narration_text)

    if actual_length < minimum_total:
        raise RuntimeError(
            f"Final narration has only {actual_length} characters. "
            f"Minimum required: {minimum_total}."
        )

    script_parts = [
        f"EPISODE_TITLE: {story['title']}",
        "EPISODE_METADATA:",
        f"Source: {story['source']}",
        f"Article URL: {story['url']}",
        f"Minimum narration characters: {minimum_total}",
        f"Generated sections: {len(completed)}",
        "",
    ]

    for number, narration in enumerate(completed, start=1):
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

    save_progress(
        progress_file,
        story,
        completed,
        actual_length,
    )

    print("", flush=True)
    print("=" * 55, flush=True)
    print("SCRIPT GENERATION COMPLETE", flush=True)
    print(f"Headline: {story['title']}", flush=True)
    print(f"Sections generated: {len(completed)}", flush=True)
    print(f"Total narration characters: {actual_length}", flush=True)
    print(f"Minimum required: {minimum_total}", flush=True)
    print(f"Full script: {script_path}", flush=True)
    print(f"Narration only: {narration_path}", flush=True)
    print("=" * 55, flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
