
import json
import os
import re
import sys
import time
from pathlib import Path

import requests

from publication_policy import find_publication_mentions as shared_find_publication_mentions

from google import genai
from google.genai import types


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"
STORY_FILE = ROOT / "output" / "selected_story.json"
NARRATION_FILE = OUTPUT_DIR / "narration.txt"

MODEL = os.getenv(
    "GEMINI_TEXT_MODEL",
    "gemini-3.5-flash-lite",
)

AI_DISCLOSURE = "contains AI"

# News publishers, broadcasters, newspapers, magazines, and digital outlets
# that must never appear in episode descriptions.
FORBIDDEN_PUBLICATION_NAMES = (
    "ABC News", "Al Jazeera", "Associated Press", "AP News", "Axios",
    "BBC News", "BBC", "Bloomberg", "Boston Globe", "Breitbart",
    "Business Insider", "CBS News", "CBC News", "Chicago Tribune",
    "Christian Science Monitor", "CNBC", "CNN", "CTV News",
    "Daily Beast", "Daily Mail", "Daily Telegraph", "Deutsche Welle", "DW News",
    "Euronews", "Financial Times", "Forbes", "Fox Business", "Fox News",
    "France 24", "Hindustan Times", "HuffPost", "ITV News",
    "LA Times", "Los Angeles Times", "Miami Herald", "NBC News",
    "New York Post", "New York Times", "Newsmax", "Newsweek", "NHK", "NPR",
    "OANN", "One America News", "PBS NewsHour", "PBS", "Politico",
    "ProPublica", "Reuters", "Sky News", "South China Morning Post",
    "TechCrunch", "The Daily Beast", "The Epoch Times", "The Japan Times",
    "Time Magazine", "Times of India", "USA Today", "Vanity Fair",
    "Wall Street Journal", "Washington Post", "Wired", "CNET", "Engadget",
    "The Washington Post", "The Wall Street Journal", "The New York Times",
    "The New York Post", "MSNBC", "MSN", "Google News", "Yahoo News",
    "NewsNation", "Scripps News", "The Daily Caller", "Washington Examiner",
    "The Intercept", "The Globe and Mail", "Toronto Star", "Vancouver Sun",
    "Sydney Morning Herald", "The Straits Times",
    "The Korea Herald", "The Korea Times", "Channel NewsAsia", "The Irish Times",
    "The Sunday Times", "Middle East Eye", "Middle East Monitor", "Al-Monitor",
    "MarketWatch", "Barron's", "Fortune Magazine", "Sports Illustrated",
    "The Athletic", "ESPN", "Bleacher Report", "Rolling Stone",
    "The Hollywood Reporter", "The Daily Wire", "Semafor", "Ars Technica",
    "Mashable", "Gizmodo", "The Bulwark", "The Daily Dot", "Al Monitor",
    "The New York Daily News",
)

PUBLICATION_NAME_PATTERN = re.compile(
    r"(?<![A-Za-z0-9])(?:"
    + "|".join(
        re.escape(name)
        for name in sorted(FORBIDDEN_PUBLICATION_NAMES, key=len, reverse=True)
    )
    + r")(?![A-Za-z0-9])",
    flags=re.IGNORECASE,
)
WEBSITE_PATTERN = re.compile(
    r"(?:https?://|www\.)|(?:\b[a-z0-9-]+\.)+(?:com|org|net|news|co|io|tv|uk|us|gov|edu|info|biz|app|ai)\b",
    flags=re.IGNORECASE,
)


def find_publication_violations(description):
    """Return publisher names or website references forbidden in descriptions."""
    violations = [
        match.group(0)
        for match in PUBLICATION_NAME_PATTERN.finditer(description)
    ]
    if WEBSITE_PATTERN.search(description):
        violations.append("website URL/domain")
    return sorted(set(violations), key=str.casefold)


MAX_ATTEMPTS = 6


def is_retryable_error(exc):
    """Identify temporary API, server, timeout, and connection errors."""
    message = f"{type(exc).__name__}: {exc}".upper()

    retryable_terms = [
        "429",
        "500",
        "502",
        "503",
        "504",
        "408",
        "UNAVAILABLE",
        "RESOURCE_EXHAUSTED",
        "INTERNAL SERVER ERROR",
        "BAD GATEWAY",
        "GATEWAY TIMEOUT",
        "DEADLINE_EXCEEDED",
        "TIMEOUT",
        "TIMED OUT",
        "CONNECTION ERROR",
        "CONNECTION RESET",
        "CONNECTION ABORTED",
        "CONNECTION REFUSED",
        "REMOTE PROTOCOL ERROR",
        "SERVER DISCONNECTED",
        "NETWORK ERROR",
        "TEMPORARILY UNAVAILABLE",
        "SERVICE UNAVAILABLE",
    ]

    return any(term in message for term in retryable_terms)


def generate_metadata(client, prompt):
    """Generate metadata with Groq first and Gemini as a fallback."""
    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key:
        model = os.getenv("GROQ_TEXT_MODEL", "openai/gpt-oss-120b")
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                print(
                    f"Groq metadata attempt {attempt} of {MAX_ATTEMPTS} using {model}...",
                    flush=True,
                )
                response = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={
                        "Authorization": f"Bearer {groq_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.4,
                        "max_completion_tokens": 2500,
                        "response_format": {"type": "json_object"},
                        "reasoning_effort": "low",
                    },
                    timeout=180,
                )
                response.raise_for_status()
                raw = response.json()["choices"][0]["message"]["content"]
                metadata = json.loads(raw)
                if not isinstance(metadata, dict):
                    raise ValueError("Groq returned JSON that is not an object.")
                for field in ("title", "description", "tags"):
                    if field not in metadata:
                        raise ValueError(f"Groq metadata is missing field: {field}")
                print(f"Groq metadata generated successfully with {model}.", flush=True)
                return metadata
            except Exception as exc:
                retryable = is_retryable_error(exc)
                if isinstance(exc, (json.JSONDecodeError, ValueError)):
                    retryable = True
                if attempt >= MAX_ATTEMPTS or not retryable:
                    print(
                        f"Groq metadata failed: {type(exc).__name__}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
                    break
                delay = min(60, attempt * 10)
                print(
                    f"Groq metadata attempt failed: {exc}. Retrying in {delay}s...",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(delay)

    if client is None:
        raise RuntimeError(
            "Groq metadata generation failed and GEMINI_API_KEY is not configured."
        )

    print("Falling back to Gemini for episode metadata.", flush=True)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            print(
                f"Gemini metadata attempt {attempt} of {MAX_ATTEMPTS}...",
                flush=True,
            )
            response = client.models.generate_content(
                model=os.getenv("GEMINI_TEXT_MODEL", "gemini-3.5-flash-lite"),
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=0.4,
                    max_output_tokens=2500,
                    response_mime_type="application/json",
                ),
            )
            if not response.text:
                raise ValueError("Gemini returned an empty metadata response.")
            metadata = json.loads(response.text)
            if not isinstance(metadata, dict):
                raise ValueError("Gemini returned JSON that is not an object.")
            required_fields = ["title", "description", "tags"]
            missing_fields = [field for field in required_fields if field not in metadata]
            if missing_fields:
                raise ValueError("Gemini metadata is missing fields: " + ", ".join(missing_fields))
            print("Gemini metadata response received successfully.", flush=True)
            return metadata
        except Exception as exc:
            retryable = is_retryable_error(exc)
            if isinstance(exc, (json.JSONDecodeError, ValueError)):
                retryable = True
            if attempt >= MAX_ATTEMPTS or not retryable:
                raise
            delay = min(60, attempt * 10)
            print(
                f"Gemini metadata attempt failed: {exc}. Retrying in {delay}s...",
                file=sys.stderr,
                flush=True,
            )
            time.sleep(delay)

    raise RuntimeError("Metadata generation failed after all provider attempts.")

def main():
    api_key = os.getenv("GEMINI_API_KEY")
    groq_api_key = os.getenv("GROQ_API_KEY")

    if not api_key and not groq_api_key:
        raise RuntimeError(
            "Configure at least one GitHub secret: GROQ_API_KEY or GEMINI_API_KEY."
        )

    if not STORY_FILE.exists():
        raise FileNotFoundError(
            "Selected story not found. Run fetch_news.py first."
        )

    if not NARRATION_FILE.exists():
        raise FileNotFoundError(
            "Narration not found. Generate and validate the script first."
        )

    with STORY_FILE.open("r", encoding="utf-8") as file:
        story = json.load(file)

    narration = NARRATION_FILE.read_text(
        encoding="utf-8"
    ).strip()

    if not narration:
        raise ValueError("The narration file is empty.")

    # Use the beginning and ending of a long episode as context.
    if len(narration) > 18000:
        episode_context = (
            narration[:12000]
            + "\n\n[Middle of episode omitted]\n\n"
            + narration[-6000:]
        )
    else:
        episode_context = narration

    prompt = f"""
You create accurate, engaging YouTube metadata for news podcasts.

ABSOLUTE PUBLICATION EXCLUSION — EVERY OUTPUT FIELD
Do not mention or identify any publication, publisher, newspaper, magazine,
news website, broadcaster, news agency, newsletter, media outlet, journalist,
reporter, article, byline, source credit, URL, or domain in the title,
description, hashtags, or tags. This prohibition covers every outlet, not
only major or familiar names. Do not name a publication even when it is the
subject of the story. Use only the underlying facts. If a story cannot be
described accurately without naming a publication, omit that story.


STORY HEADLINE
{story.get("title", "News podcast episode")}

SOURCE-HANDLING RULE
The RSS publisher identity is internal workflow information. Do not name or
acknowledge any publisher, news outlet, broadcaster, newspaper, magazine,
media company, news website, or publication in the episode description.

EPISODE NARRATION
{episode_context}

Create these three items.

TITLE:
Write one compelling, accurate, search-friendly YouTube title
under 100 characters. Do not use misleading clickbait.

DESCRIPTION:
The description must begin with this exact lowercase text on its own line:
{AI_DISCLOSURE}

After one blank line, write a useful description of this specific
episode. Explain the main story, important background, major issues,
and why the topic matters. Use readable paragraphs and relevant search
terms naturally. Do not invent facts, quotations, dates, or statistics.
Do not claim to have checked sources that were not supplied.

STRICT DESCRIPTION EXCLUSION:
Do not name or mention any publication, news outlet, broadcaster,
newspaper, magazine, media company, source brand, or news website.
Do not include publisher credits, citations, source lists, URLs, or domains.
This rule applies even when a publisher is mentioned in the source material
or narration. Describe the news event itself without naming who published
or reported it. The description will be rejected and regenerated if it
contains a prohibited publisher name or any website address.

End with two to four relevant hashtags.

TAGS:
Provide 12 to 20 relevant YouTube tags as separate strings.
Include the story's subject, relevant names, related topics, and
news podcast search terms. Avoid unrelated or repetitive tags.

Return valid JSON only in this exact structure:
{{
  "title": "Your title",
  "description": "Your description",
  "tags": ["tag one", "tag two", "tag three"]
}}
"""

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    client = genai.Client(api_key=api_key) if api_key else None

    print(
        "Generating YouTube title, description, and tags...",
        flush=True,
    )

    # A description that names a publisher or contains a website address is
    # rejected. Keep generating a fresh description until it passes.
    metadata_prompt = prompt
    description_attempt = 0

    while True:
        description_attempt += 1
        print(
            f"Metadata quality attempt {description_attempt}; "
            "publication-name checks are mandatory.",
            flush=True,
        )
        metadata = generate_metadata(client, metadata_prompt)

        title = str(metadata.get("title", "")).strip()
        description = str(metadata.get("description", "")).strip()
        tags = metadata.get("tags", [])

        if not title:
            raise ValueError("No YouTube title was generated.")
        if not description:
            raise ValueError("No YouTube description was generated.")

        if len(title) > 100:
            title = title[:97].rstrip() + "..."

        # Enforce the exact AI disclosure before checking the full description.
        description = re.sub(
            r"^\s*contains\s+ai[^\r\n]*(?:\r?\n|$)",
            "",
            description,
            count=1,
            flags=re.IGNORECASE,
        ).strip()
        description = AI_DISCLOSURE + "\n\n" + description

        candidate_parts = [title, description]
        if isinstance(tags, list):
            candidate_parts.extend(str(tag) for tag in tags)
        else:
            candidate_parts.append(str(tags))
        violations = shared_find_publication_mentions("\\n".join(candidate_parts), story)
        if not violations:
            print(
                f"Description accepted after {description_attempt} "
                "quality attempt(s): no publisher names or website addresses.",
                flush=True,
            )
            break

        print(
            "Description rejected because it contains prohibited "
            + ", ".join(violations)
            + ". Generating a different description; no retry limit.",
            file=sys.stderr,
            flush=True,
        )
        metadata_prompt = (
            prompt
            + "\n\nPREVIOUS DESCRIPTION REJECTED. "
            + "Generate a completely different description. Do not mention "
            + "any publisher, news outlet, broadcaster, newspaper, magazine, "
            + "media company, website, URL, or domain. Never repeat the "
            + "prohibited terms from the previous attempt. Avoid source "
            + "credits, citations, and publication attributions. "
            + "This is a strict acceptance requirement."
        )
        time.sleep(min(10, description_attempt))

    if not isinstance(tags, list):
        raise ValueError("Generated tags are not in list format.")

    cleaned_tags = []
    seen = set()

    for tag in tags:
        if not isinstance(tag, str):
            continue

        tag = re.sub(r"\s+", " ", tag).strip()

        if not tag:
            continue

        key = tag.casefold()

        if key not in seen:
            seen.add(key)
            cleaned_tags.append(tag)

    if not cleaned_tags:
        raise ValueError("No usable tags were generated.")

    final_publication_issues = shared_find_publication_mentions(
        "\\n".join([title, description] + cleaned_tags),
        story,
    )
    if final_publication_issues:
        raise ValueError(
            "Publication/source exclusion failed after metadata validation: "
            + ", ".join(final_publication_issues)
        )

    metadata = {
        "title": title,
        "description": description,
        "tags": cleaned_tags,
    }

    json_path = OUTPUT_DIR / "youtube_metadata.json"
    text_path = OUTPUT_DIR / "youtube_metadata.txt"

    json_path.write_text(
        json.dumps(
            metadata,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    text_content = (
        "YOUTUBE TITLE\n"
        + title
        + "\n\nYOUTUBE DESCRIPTION\n"
        + description
        + "\n\nYOUTUBE TAGS\n"
        + ", ".join(cleaned_tags)
        + "\n"
    )

    text_path.write_text(
        text_content,
        encoding="utf-8",
    )

    print("", flush=True)
    print("YOUTUBE METADATA COMPLETE", flush=True)
    print(f"Title: {title}", flush=True)
    print(f"Tags generated: {len(cleaned_tags)}", flush=True)
    print(f"Text file: {text_path}", flush=True)
    print(f"JSON file: {json_path}", flush=True)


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
