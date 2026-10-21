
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

MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite")

SECTIONS = [
    "Introduce the story, explain what happened, and establish why it matters.",
    "Explain the background and events that led to the current situation.",
    "Examine the main people, organizations, decisions, and evidence involved.",
    "Explore the causes, motivations, and wider context behind the story.",
    "Analyze public reactions, expert perspectives, and competing viewpoints.",
    "Explain the economic, political, social, or strategic consequences.",
    "Examine unresolved questions, risks, challenges, and possible developments.",
    "Conclude with the broader implications and what audiences should watch next.",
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
    """Retry temporary Gemini service and rate-limit errors."""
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
            error_text = str(exc)
            retryable = any(
                code in error_text
                for code in [
                    "503",
                    "UNAVAILABLE",
                    "429",
                    "RESOURCE_EXHAUSTED",
                    "500",
                    "INTERNAL",
                    "408",
                    "DEADLINE_EXCEEDED",
                ]
            )

            if not retryable or attempt == max_retries - 1:
                raise

            delay = min(60, 5 * (2 ** attempt))
            print(
                f"Temporary Gemini error. Waiting {delay} seconds "
                f"before retry {attempt + 1}/{max_retries}...",
                flush=True,
            )
            time.sleep(delay)


def make_prompt(story, section_number, previous_summary, target):
    section_goal = SECTIONS[section_number - 1]

    return f"""
You are a professional long-form news podcast writer.

Create section {section_number} of an eight-section podcast episode.

NEWS STORY
Headline: {story["title"]}
Publisher: {story["source"]}
Published: {story["published_at"]}
Article URL: {story["url"]}
RSS summary: {story.get("summary", "No summary supplied.")}

SECTION PURPOSE
{section_goal}

PREVIOUS SECTION CONTEXT
{previous_summary or "This is the opening section."}

LENGTH
Aim for approximately {target} characters of spoken narration.
Write substantial, developed paragraphs. Do not use short,
single-sentence paragraphs.

WRITING RULES
1. Use natural, clear narration suitable for a podcast.
2. Maintain a neutral, informative news-analysis tone.
3. Follow the story logically without repeating previous sections.
4. Do not invent quotations, statistics, events, or attributed claims.
5. Distinguish confirmed facts from uncertainty and analysis.
6. The RSS summary may be incomplete. Do not invent details
   that are not supported by the supplied information.
7. Avoid unsupported claims when current facts are unavailable.
8. Do not mention these instructions or discuss your writing process.
9. Do not include a title, section heading, sources list, citations,
   character count, Markdown heading, or sign-off.
10. Do not begin with a generic greeting.
11. Return only the spoken narration.
12. Do not include narration marker strings.

Write only section {section_number}, not the entire episode.
"""


def generate_section(
    client,
    story,
    section_number,
    previous_summary,
    target,
    min_chars,
    max_chars,
):
    original_prompt = make_prompt(
        story, section_number, previous_summary, target
    )
    prompt = original_prompt

    for attempt in range(1, 4):
        print(
            f"Generating section {section_number}/8 "
            f"(attempt {attempt}/3)...",
            flush=True,
        )

        response = generate_content_with_retry(client, prompt)
        response_text = response.text

        if not response_text:
            print("Gemini returned no text.", flush=True)
            prompt = original_prompt
            continue

        narration = clean_response(response_text)
        length = len(narration)

        print(
            f"Section {section_number}: {length} characters",
            flush=True,
        )

        if min_chars <= length <= max_chars:
            return narration

        if length < min_chars:
            prompt = f"""
Rewrite section {section_number} as a complete, developed
news podcast section of approximately {target} characters.

Minimum acceptable length: {min_chars} characters.
Maximum acceptable length: {max_chars} characters.

Expand the explanation with relevant context, careful analysis,
and natural narrative transitions. Do not pad with repetition.
Do not invent facts or quotations.

Original instructions:
{original_prompt}

Previous attempt to improve:
{narration}
"""
        else:
            prompt = f"""
Shorten the following section to between {min_chars} and
{max_chars} characters. Preserve its important information,
narrative flow, and factual accuracy. Remove repetition.

Original instructions:
{original_prompt}

Previous attempt to shorten:
{narration}
"""

        time.sleep(2)

    raise RuntimeError(
        f"Section {section_number} failed to meet the required "
        f"{min_chars}-{max_chars} character range after three attempts."
    )


def main():
    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError(
            "GEMINI_API_KEY is missing from the environment."
        )

    if not CONFIG_FILE.exists():
        raise FileNotFoundError(f"Config file not found: {CONFIG_FILE}")

    if not STORY_FILE.exists():
        raise FileNotFoundError(
            "No selected story found. Run fetch_news.py first."
        )

    config = read_json(CONFIG_FILE)
    story = read_json(STORY_FILE)

    required_story_fields = ["title", "source", "published_at", "url"]
    for field in required_story_fields:
        if not story.get(field):
            raise ValueError(
                f"The selected story is missing the required field: {field}"
            )

    target_total = int(
        config.get("script_target_characters", 40000)
    )
    section_count = int(config.get("script_sections", 8))

    if section_count != 8:
        raise ValueError(
            "This script requires exactly eight sections."
        )

    target_per_section = target_total // section_count
    min_chars = int(target_per_section * 0.90)
    max_chars = int(target_per_section * 1.10)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Using Gemini model: {MODEL}", flush=True)
    print(f"Story: {story['title']}", flush=True)
    print(f"Target narration: {target_total} characters", flush=True)

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    completed = []
    previous_summary = ""

    progress_file = OUTPUT_DIR / "sections_progress.json"

    for number in range(1, section_count + 1):
        narration = generate_section(
            client=client,
            story=story,
            section_number=number,
            previous_summary=previous_summary,
            target=target_per_section,
            min_chars=min_chars,
            max_chars=max_chars,
        )

        completed.append(narration)

        previous_summary = "\n".join(
            section[:1200] for section in completed[-2:]
        )[-2000:]

        with progress_file.open("w", encoding="utf-8") as file:
            json.dump(
                {
                    "headline": story["title"],
                    "completed_sections": len(completed),
                    "sections": completed,
                },
                file,
                ensure_ascii=False,
                indent=2,
            )

        print(
            f"Saved progress: {len(completed)}/{section_count} sections",
            flush=True,
        )

    narration_text = "\n\n".join(completed).strip()
    actual_length = len(narration_text)

    minimum_total = int(target_total * 0.90)
    maximum_total = int(target_total * 1.10)

    if not minimum_total <= actual_length <= maximum_total:
        raise RuntimeError(
            f"Total narration is {actual_length} characters. "
            f"Expected {minimum_total}-{maximum_total}."
        )

    script_parts = [
        f"EPISODE_TITLE: {story['title']}",
        "EPISODE_METADATA:",
        f"Source: {story['source']}",
        f"Article URL: {story['url']}",
        f"Target characters: {target_total}",
        "Sections: 8",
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

    full_script = "\n".join(script_parts)

    script_path = OUTPUT_DIR / "script.md"
    narration_path = OUTPUT_DIR / "narration.txt"

    script_path.write_text(full_script, encoding="utf-8")
    narration_path.write_text(narration_text, encoding="utf-8")

    print("\nSCRIPT GENERATION COMPLETE", flush=True)
    print(f"Headline: {story['title']}", flush=True)
    print(f"Sections: {len(completed)}", flush=True)
    print(f"Narration characters: {actual_length}", flush=True)
    print(f"Full script: {script_path}", flush=True)
    print(f"TTS narration: {narration_path}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        sys.exit(1)
