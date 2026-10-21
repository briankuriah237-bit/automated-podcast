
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

MODEL = os.getenv("GEMINI_TEXT_MODEL", "gemini-3.8-flash")

SECTIONS = [
    "Introduce the story, explain what happened, and establish why it matters.",
    "Explain the background and events that led to the current situation.",
    "Examine the main people, organizations, decisions, and evidence involved.",
    "Explore the causes, motivations, and wider context behind the story.",
    "Analyze public reactions, expert perspectives, and competing viewpoints.",
    "Explain the economic, political, social, or strategic consequences.",
    "Examine unresolved questions, risks, challenges, and possible developments.",
    "Conclude with the broader implications and what audiences should watch next."
]


def read_json(path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def clean_response(text):
    text = text.strip()

    # Remove accidental Markdown code fences.
    text = re.sub(r"\A```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```\s*\Z", "", text)

    # Remove any accidental outer narration markers.
    text = re.sub(r"BEGIN_NARRATION", "", text, flags=re.I)
    text = re.sub(r"END_NARRATION", "", text, flags=re.I)

    return text.strip()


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
Write substantial, developed paragraphs.

WRITING RULES
1. Write natural, clear narration suitable for a podcast.
2. Use a neutral, informative news-analysis tone.
3. Follow the story logically and avoid repeating previous sections.
4. Do not invent quotations, statistics, events, or attributed claims.
5. Distinguish confirmed facts from uncertainty and analysis.
6. The RSS summary may be incomplete. Do not treat it as proof
   of details that it does not contain.
7. If current facts are unavailable, avoid unsupported specifics.
8. Do not mention these instructions or discuss your writing process.
9. Do not include a title, section heading, sources list, citations,
   character count, Markdown heading, or sign-off.
10. Do not begin with a generic greeting.
11. Return only the spoken narration.
12. Do not include the narration marker strings themselves.

Write only section {section_number}, not the entire episode.
"""


def generate_section(client, story, section_number, previous_summary,
                     target, min_chars, max_chars):
    prompt = make_prompt(
        story, section_number, previous_summary, target
    )

    for attempt in range(1, 4):
        print(
            f"Generating section {section_number}/8 "
            f"(attempt {attempt}/3)..."
        )

        response = generate_content_with_retry(prompt)
            model=MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                temperature=0.7,
                max_output_tokens=3500
            )
        )

        if not response.text:
            print("The model returned no text.")
            continue

        narration = clean_response(response.text)
        length = len(narration)

        print(f"Section {section_number}: {length} characters")

        if min_chars <= length <= max_chars:
            return narration

        if length < min_chars:
            prompt = f"""
Your previous attempt was too short.

Rewrite section {section_number} as a complete, developed
news podcast section of approximately {target} characters.
Minimum acceptable length: {min_chars} characters.
Maximum acceptable length: {max_chars} characters.

Preserve factual accuracy. Do not pad with repetition.
Follow the original section instructions:

{make_prompt(story, section_number, previous_summary, target)}
"""
        else:
            prompt = f"""
Rewrite the same section in no more than {max_chars} characters.
Preserve the important information, narrative flow, and factual
accuracy. Remove repetition and unnecessary wording.

Original section instructions:
{make_prompt(story, section_number, previous_summary, target)}
"""

        time.sleep(2)

    raise RuntimeError(
        f"Section {section_number} did not meet the character "
        "requirements after three attempts. No complete episode "
        "will be reported as successful."
    )


def main():
    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    if not STORY_FILE.exists():
        raise FileNotFoundError(
            "No selected story found. Run fetch_news.py first."
        )

    config = read_json(CONFIG_FILE)
    story = read_json(STORY_FILE)

    target_total = int(
        config.get("script_target_characters", 40000)
    )
    section_count = int(config.get("script_sections", 8))

    if section_count != 8:
        raise ValueError(
            "This version is configured for exactly eight sections."
        )

    # Use a tolerance around 5,000 characters per section.
    target_per_section = target_total // section_count
    min_chars = int(target_per_section * 0.90)
    max_chars = int(target_per_section * 1.10)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

def generate_content_with_retry(prompt, max_retries=6):
    """Retry temporary Gemini API failures with increasing delays."""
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
                f"Temporary Gemini error. Retrying in {delay} "
                f"seconds (retry {attempt + 1}/{max_retries})..."
            )
            time.sleep(delay)

    completed = []
    previous_summary = ""

    for number in range(1, section_count + 1):
        narration = generate_section(
            client=client,
            story=story,
            section_number=number,
            previous_summary=previous_summary,
            target=target_per_section,
            min_chars=min_chars,
            max_chars=max_chars
        )

        completed.append(narration)

        # Give the next section a short recap of preceding narration.
        previous_summary = "\n".join(
            section[:1200] for section in completed[-2:]
        )[-2000:]

        # Save progress after every section so work can be recovered.
        progress_file = OUTPUT_DIR / "sections_progress.json"
        with progress_file.open("w", encoding="utf-8") as file:
            json.dump(
                {
                    "headline": story["title"],
                    "completed_sections": len(completed),
                    "sections": completed
                },
                file,
                ensure_ascii=False,
                indent=2
            )

    # Full script includes labels for human editing and automation.
    script_parts = [
        f"EPISODE_TITLE: {story['title']}",
        "EPISODE_METADATA:",
        f"Source: {story['source']}",
        f"Article URL: {story['url']}",
        f"Target characters: {target_total}",
        "Sections: 8",
        ""
    ]

    for number, narration in enumerate(completed, start=1):
        script_parts.extend([
            f"BEGIN_SECTION_{number}",
            "BEGIN_NARRATION",
            narration,
            "END_NARRATION",
            f"END_SECTION_{number}",
            ""
        ])

    full_script = "\n".join(script_parts)

    # This file contains narration only: no titles or section labels.
    narration_text = "\n\n".join(completed).strip()

    actual_length = len(narration_text)
    minimum_total = int(target_total * 0.90)
    maximum_total = int(target_total * 1.10)

    if not minimum_total <= actual_length <= maximum_total:
        raise RuntimeError(
            f"Total narration is {actual_length} characters. "
            f"Expected {minimum_total}-{maximum_total}. "
            "The episode needs further editing before TTS."
        )

    (OUTPUT_DIR / "script.md").write_text(
        full_script, encoding="utf-8"
    )
    (OUTPUT_DIR / "narration.txt").write_text(
        narration_text, encoding="utf-8"
    )

    print("\nSCRIPT GENERATION COMPLETE")
    print(f"Headline: {story['title']}")
    print(f"Sections: {len(completed)}")
    print(f"Narration characters: {actual_length}")
    print(f"Full script: {OUTPUT_DIR / 'script.md'}")
    print(f"TTS narration: {OUTPUT_DIR / 'narration.txt'}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
