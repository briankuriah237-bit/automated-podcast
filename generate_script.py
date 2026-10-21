
import json
import os
import re
import sys
import time
from pathlib import Path

from google import genai
from google.genai import types


# ============================================================
# CONFIGURATION
# ============================================================

ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"
STORY_FILE = ROOT / "output" / "selected_story.json"
CONFIG_FILE = ROOT / "config.json"

MODEL = os.getenv(
    "GEMINI_TEXT_MODEL",
    "gemini-3.5-flash-lite"
)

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


# ============================================================
# FILE UTILITIES
# ============================================================

def read_json(path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def clean_response(text):
    """Remove accidental formatting without changing the narration."""
    text = text.strip()

    text = re.sub(
        r"\A```[a-zA-Z]*\s*",
        "",
        text
    )
    text = re.sub(
        r"\s*```\s*\Z",
        "",
        text
    )
    text = re.sub(
        r"BEGIN_NARRATION",
        "",
        text,
        flags=re.I
    )
    text = re.sub(
        r"END_NARRATION",
        "",
        text,
        flags=re.I
    )

    return text.strip()


# ============================================================
# GEMINI API WITH AUTOMATIC RETRIES
# ============================================================

def generate_content_with_retry(client, prompt, max_retries=6):
    """
    Retry temporary service errors and rate limits.

    The delay increases after each failure. Non-retryable errors
    are reported immediately.
    """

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
            error_text = str(exc).upper()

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

            retryable = any(
                code in error_text
                for code in retryable_codes
            )

            if not retryable or attempt == max_retries - 1:
                raise

            delay = min(
                60,
                5 * (2 ** attempt)
            )

            print(
                f"Temporary Gemini API error: {exc}",
                flush=True
            )
            print(
                f"Retrying in {delay} seconds "
                f"(retry {attempt + 1}/{max_retries})...",
                flush=True
            )

            time.sleep(delay)

    raise RuntimeError("Gemini retries were exhausted.")


# ============================================================
# BUILD THE PROMPT FOR EACH SECTION
# ============================================================

def make_prompt(story, section_number, previous_summary, target):
    section_goal = SECTIONS[section_number - 1]

    return f"""
You are a professional long-form news podcast writer.

Write section {section_number} of an eight-section podcast episode.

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

LENGTH REQUIREMENTS
Aim for approximately {target} characters of spoken narration.
The acceptable range is 4000 to 6000 characters.
Write full, developed paragraphs suitable for spoken narration.

WRITING RULES
1. Use natural, clear language suitable for a long-form podcast.
2. Maintain a neutral, informative news-analysis tone.
3. Follow the overall story logically.
4. Avoid repeating material already covered in previous sections.
5. Do not invent quotations, statistics, events, or attributed claims.
6. Distinguish established facts from uncertainty and analysis.
7. The supplied RSS summary may be incomplete.
8. Do not present unsupported details as confirmed facts.
9. Do not mention these instructions or discuss your writing process.
10. Do not include a title, section heading, citations, sources list,
    character count, Markdown heading, greeting, or sign-off.
11. Return only the spoken narration.
12. Use several substantial paragraphs, not single-sentence paragraphs.
13. Do not include BEGIN_NARRATION or END_NARRATION markers.

Write only section {section_number}, not the entire episode.
"""


# ============================================================
# GENERATE AND VALIDATE ONE SECTION
# ============================================================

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
        story,
        section_number,
        previous_summary,
        target,
    )

    prompt = original_prompt

    for attempt in range(1, 4):
        print(
            f"Generating section {section_number}/8 "
            f"(attempt {attempt}/3)...",
            flush=True,
        )

        response = generate_content_with_retry(
            client,
            prompt,
        )

        response_text = response.text

        if not response_text:
            print(
                "Gemini returned no text. Trying again.",
                flush=True,
            )
            prompt = original_prompt
            time.sleep(2)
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
The previous draft was too short.

Expand section {section_number} into a complete,
well-developed news podcast section.

Target: approximately {target} characters.
Minimum: {min_chars} characters.
Maximum: {max_chars} characters.

Add useful explanation, relevant context, and smooth transitions.
Do not repeat points or invent facts. Keep the narration accurate
and use full, developed paragraphs.

ORIGINAL INSTRUCTIONS:
{original_prompt}

PREVIOUS DRAFT:
{narration}

Return only the improved spoken narration.
"""

        else:
            prompt = f"""
The previous draft was too long.

Rewrite section {section_number} to contain between
{min_chars} and {max_chars} characters, including spaces.

Preserve the essential information, context, narrative flow,
and factual accuracy. Remove repetition and unnecessary wording.
Do not invent facts. Keep the narration in full paragraphs.

ORIGINAL INSTRUCTIONS:
{original_prompt}

PREVIOUS DRAFT:
{narration}

Return only the shortened spoken narration.
"""

        time.sleep(2)

    raise RuntimeError(
        f"Section {section_number} failed the "
        f"{min_chars}-{max_chars} character check "
        "after three attempts."
    )


# ============================================================
# SAVE PROGRESS AFTER EVERY SECTION
# ============================================================

def save_progress(path, headline, sections):
    data = {
        "headline": headline,
        "completed_sections": len(sections),
        "sections": sections,
    }

    with path.open("w", encoding="utf-8") as file:
        json.dump(
            data,
            file,
            ensure_ascii=False,
            indent=2,
        )


# ============================================================
# MAIN EPISODE GENERATION
# ============================================================

def main():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing. Check GitHub Actions Secrets."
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

    required_fields = [
        "title",
        "source",
        "published_at",
        "url",
    ]

    for field in required_fields:
        if not story.get(field):
            raise ValueError(
                f"The selected story is missing field: {field}"
            )

    target_total = int(
        config.get("script_target_characters", 40000)
    )
    section_count = int(
        config.get("script_sections", 8)
    )

    if section_count != 8:
        raise ValueError(
            "This script requires exactly eight sections."
        )

    if target_total <= 0:
        raise ValueError(
            "script_target_characters must be greater than zero."
        )

    target_per_section = target_total // section_count

    # Each section may range from 80% to 120% of its target.
    min_chars = int(target_per_section * 0.80)
    max_chars = int(target_per_section * 1.20)

    # The final episode must remain within 90% to 110%
    # of the overall configured character target.
    minimum_total = int(target_total * 0.90)
    maximum_total = int(target_total * 1.10)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=" * 55, flush=True)
    print("AUTOMATED PODCAST SCRIPT GENERATOR", flush=True)
    print("=" * 55, flush=True)
    print(f"Model: {MODEL}", flush=True)
    print(f"Story: {story['title']}", flush=True)
    print(f"Number of sections: {section_count}", flush=True)
    print(f"Target total characters: {target_total}", flush=True)
    print(
        f"Section range: {min_chars}-{max_chars} characters",
        flush=True,
    )
    print(
        f"Final episode range: {minimum_total}-{maximum_total}",
        flush=True,
    )

    client = genai.Client(api_key=api_key)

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

        # Give the following section a recap of recent narration.
        previous_summary = "\n".join(
            section[:1200]
            for section in completed[-2:]
        )[-2000:]

        save_progress(
            progress_file,
            story["title"],
            completed,
        )

        running_total = sum(
            len(section)
            for section in completed
        )

        print(
            f"Saved progress: {len(completed)}/{section_count} sections",
            flush=True,
        )
        print(
            f"Characters generated so far: {running_total}",
            flush=True,
        )

    # Combine only spoken narration for TTS.
    narration_text = "\n\n".join(completed).strip()
    actual_length = len(narration_text)

    print(
        f"Final narration length: {actual_length} characters",
        flush=True,
    )

    if not minimum_total <= actual_length <= maximum_total:
        raise RuntimeError(
            f"Total narration is {actual_length} characters. "
            f"Expected {minimum_total}-{maximum_total}. "
            "The eight sections were generated, but the episode "
            "failed the total-length validation."
        )

    # Create the complete script with markers for clean_script.py.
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

    script_path.write_text(
        full_script,
        encoding="utf-8",
    )

    narration_path.write_text(
        narration_text,
        encoding="utf-8",
    )

    print("", flush=True)
    print("=" * 55, flush=True)
    print("SCRIPT GENERATION COMPLETE", flush=True)
    print("=" * 55, flush=True)
    print(f"Headline: {story['title']}", flush=True)
    print(f"Sections generated: {len(completed)}", flush=True)
    print(f"Narration characters: {actual_length}", flush=True)
    print(f"Full script: {script_path}", flush=True)
    print(f"Narration-only file: {narration_path}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(
            f"ERROR: {exc}",
            file=sys.stderr,
            flush=True,
        )
        sys.exit(1)
