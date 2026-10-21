
import json
import os
import re
import sys
import hashlib
import urllib.request
import xml.etree.ElementTree as ET

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT / "config.json"
OUTPUT_DIR = ROOT / "output"
STORY_FILE = OUTPUT_DIR / "selected_story.json"
HISTORY_FILE = OUTPUT_DIR / "covered_stories.json"


def load_config():
    if not CONFIG_FILE.exists():
        raise FileNotFoundError("config.json was not found.")

    with CONFIG_FILE.open("r", encoding="utf-8") as f:
        config = json.load(f)

    if not config.get("rss_feeds"):
        raise ValueError("No RSS feeds are configured.")

    return config


def download_feed(url):
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "AutomatedPodcast/1.0"}
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def clean_text(value):
    if not value:
        return ""

    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


def parse_date(value):
    if not value:
        return None

    try:
        date = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            date = datetime.fromisoformat(
                value.replace("Z", "+00:00")
            )
        except (TypeError, ValueError):
            return None

    if date.tzinfo is None:
        date = date.replace(tzinfo=timezone.utc)

    return date.astimezone(timezone.utc)


def load_history():
    if not HISTORY_FILE.exists():
        return set()

    try:
        with HISTORY_FILE.open("r", encoding="utf-8") as f:
            records = json.load(f)
        return {
            item.get("id")
            for item in records
            if item.get("id")
        }
    except (OSError, json.JSONDecodeError):
        print("Warning: Could not read story history.")
        return set()


def read_feed(feed):
    print(f"Checking feed: {feed['name']}")

    raw_xml = download_feed(feed["url"])
    root = ET.fromstring(raw_xml)

    entries = root.findall(".//item")

    # Also support Atom-format feeds.
    if not entries:
        entries = root.findall(
            ".//{http://www.w3.org/2005/Atom}entry"
        )

    stories = []

    for entry in entries:
        def get_value(*names):
            for name in names:
                node = entry.find(name)
                if node is not None and node.text:
                    return node.text.strip()
            return ""

        title = get_value("title", "{http://www.w3.org/2005/Atom}title")
        link = get_value("link")

        if not link:
            atom_link = entry.find(
                "{http://www.w3.org/2005/Atom}link"
            )
            if atom_link is not None:
                link = atom_link.attrib.get("href", "")

        summary = get_value(
            "description",
            "summary",
            "{http://www.w3.org/2005/Atom}summary",
            "{http://www.w3.org/2005/Atom}content"
        )

        date_text = get_value(
            "pubDate",
            "published",
            "updated",
            "{http://www.w3.org/2005/Atom}published",
            "{http://www.w3.org/2005/Atom}updated"
        )

        if not title or not link:
            continue

        published = parse_date(date_text)

        # Avoid guessing whether undated stories are recent.
        if published is None:
            print(f"Skipping story with missing/invalid date: {title}")
            continue

        story_id = hashlib.sha256(
            link.strip().encode("utf-8")
        ).hexdigest()

        stories.append({
            "id": story_id,
            "title": clean_text(title),
            "url": link.strip(),
            "summary": clean_text(summary),
            "source": feed["name"],
            "published_at": published.isoformat()
        })

    return stories


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    config = load_config()
    previously_covered = load_history()

    max_age = int(config.get("max_story_age_hours", 24))
    cutoff = datetime.now(timezone.utc) - timedelta(hours=max_age)

    candidates = []

    for feed in config["rss_feeds"]:
        try:
            candidates.extend(read_feed(feed))
        except Exception as exc:
            print(f"Feed failed ({feed.get('name', 'RSS')}): {exc}")

    unique = {}

    for story in candidates:
        unique[story["id"]] = story

    fresh = []

    for story in unique.values():
        published = datetime.fromisoformat(story["published_at"])

        if published < cutoff:
            continue

        if story["id"] in previously_covered:
            continue

        fresh.append(story)

    fresh.sort(
        key=lambda item: item["published_at"],
        reverse=True
    )

    if not fresh:
        print("No new, dated, eligible stories were found.")
        print("The program will stop without generating an episode.")
        sys.exit(2)

    selected = fresh[0]

    with STORY_FILE.open("w", encoding="utf-8") as f:
        json.dump(selected, f, ensure_ascii=False, indent=2)

    print("\nSelected story:")
    print(f"Title: {selected['title']}")
    print(f"Source: {selected['source']}")
    print(f"Published: {selected['published_at']}")
    print(f"URL: {selected['url']}")
    print(f"\nSaved to: {STORY_FILE}")


if __name__ == "__main__":
    main()
