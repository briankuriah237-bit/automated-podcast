
import json
import os
import sys
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"

AUDIO_FILE = OUTPUT_DIR / "podcast.wav"
METADATA_FILE = OUTPUT_DIR / "youtube_metadata.json"
RESULT_FILE = OUTPUT_DIR / "spreaker_upload.json"

API_BASE = "https://api.spreaker.com/v2"


def find_episode_id(data):
    """Find episode_id in Spreaker's JSON response."""
    if isinstance(data, dict):
        if data.get("episode_id") is not None:
            return data["episode_id"]

        for value in data.values():
            found = find_episode_id(value)
            if found is not None:
                return found

    elif isinstance(data, list):
        for value in data:
            found = find_episode_id(value)
            if found is not None:
                return found

    return None


def save_result(episode_id, show_id, title, status, details=None):
    result = {
        "show_id": show_id,
        "episode_id": str(episode_id),
        "title": title,
        "status": status,
        "details": details or {},
    }

    RESULT_FILE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main():
    token = os.getenv("SPREAKER_ACCESS_TOKEN")
    show_id = os.getenv("SPREAKER_SHOW_ID")

    if not token:
        raise RuntimeError(
            "SPREAKER_ACCESS_TOKEN is missing from GitHub Secrets."
        )

    if not show_id:
        raise RuntimeError(
            "SPREAKER_SHOW_ID is missing from GitHub Secrets."
        )

    if not AUDIO_FILE.exists():
        raise FileNotFoundError(
            f"Audio file not found: {AUDIO_FILE}"
        )

    if AUDIO_FILE.stat().st_size == 0:
        raise RuntimeError("The podcast WAV file is empty.")

    if not METADATA_FILE.exists():
        raise FileNotFoundError(
            f"Metadata file not found: {METADATA_FILE}"
        )

    with METADATA_FILE.open("r", encoding="utf-8") as file:
        metadata = json.load(file)

    title = str(metadata.get("title", "")).strip()
    description = str(metadata.get("description", "")).strip()
    tags = metadata.get("tags", [])

    if not title:
        raise ValueError("Episode title is missing.")

    if not description:
        raise ValueError("Episode description is missing.")

    if not description.startswith(
        "Contains AI-generated narration and synthetic AI voiceover."
    ):
        raise ValueError(
            "The episode description must start with the AI disclosure."
        )

    if isinstance(tags, list):
        tags_text = ",".join(
            str(tag).strip()
            for tag in tags
            if str(tag).strip()
        )
    else:
        tags_text = str(tags).strip()

    headers = {
        "Authorization": f"Bearer {token}",
        "User-Agent": "OXNewsDaily-AutomatedPodcast/1.0",
    }

    print("=" * 55, flush=True)
    print("SPREAKER DRAFT UPLOAD", flush=True)
    print(f"Show ID: {show_id}", flush=True)
    print(f"Episode title: {title}", flush=True)
    print(
        f"Audio size: {AUDIO_FILE.stat().st_size / (1024 * 1024):.2f} MB",
        flush=True,
    )
    print("Publishing mode: DRAFT, not public", flush=True)
    print("=" * 55, flush=True)

    # Step 1: Create an unpublished draft with its metadata.
    # Spreaker documents title and show_id as required fields.
    draft_response = requests.post(
        f"{API_BASE}/episodes/drafts",
        headers=headers,
        data={
            "title": title,
            "show_id": show_id,
            "description": description,
            "tags": tags_text,
        },
        timeout=(30, 120),
    )

    if not draft_response.ok:
        raise RuntimeError(
            "Spreaker draft creation failed. "
            f"HTTP {draft_response.status_code}: "
            f"{draft_response.text[:2000]}"
        )

    try:
        draft_data = draft_response.json()
    except ValueError as exc:
        raise RuntimeError(
            "Spreaker returned an invalid JSON response "
            "when creating the draft."
        ) from exc

    episode_id = find_episode_id(draft_data)

    if episode_id is None:
        raise RuntimeError(
            "Spreaker created a response but no episode ID "
            "could be found. Response: "
            + json.dumps(draft_data)[:2000]
        )

    # Save the ID immediately in case audio upload fails.
    save_result(
        episode_id=episode_id,
        show_id=show_id,
        title=title,
        status="draft_created",
        details={"audio_uploaded": False},
    )

    print(
        f"Draft created. Episode ID: {episode_id}",
        flush=True,
    )

    # Step 2: Upload audio to that draft. This does not publish it.
    print("Uploading podcast.wav to the draft...", flush=True)

    with AUDIO_FILE.open("rb") as audio:
        upload_response = requests.post(
            f"{API_BASE}/episodes/{episode_id}",
            headers=headers,
            files={
                "media_file": (
                    AUDIO_FILE.name,
                    audio,
                    "audio/wav",
                )
            },
            timeout=(30, 900),
        )

    if not upload_response.ok:
        save_result(
            episode_id=episode_id,
            show_id=show_id,
            title=title,
            status="draft_created_audio_upload_failed",
            details={
                "audio_uploaded": False,
                "http_status": upload_response.status_code,
                "error": upload_response.text[:1500],
            },
        )

        raise RuntimeError(
            "The draft exists, but its audio upload failed. "
            f"HTTP {upload_response.status_code}: "
            f"{upload_response.text[:2000]}"
        )

    try:
        upload_data = upload_response.json()
    except ValueError:
        upload_data = {}

    save_result(
        episode_id=episode_id,
        show_id=show_id,
        title=title,
        status="draft_audio_uploaded",
        details={
            "audio_uploaded": True,
            "response": upload_data,
        },
    )

    print("", flush=True)
    print("=" * 55, flush=True)
    print("SPREAKER DRAFT UPLOAD COMPLETE", flush=True)
    print(f"Show: {show_id}", flush=True)
    print(f"Episode ID: {episode_id}", flush=True)
    print(f"Title: {title}", flush=True)
    print("Audio uploaded; episode remains unpublished.", flush=True)
    print(f"Upload result: {RESULT_FILE}", flush=True)
    print("=" * 55, flush=True)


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
