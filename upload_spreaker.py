
import json
import os
import sys
import wave
from datetime import datetime, timezone
from pathlib import Path

import requests


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"

AUDIO_FILE = OUTPUT_DIR / "podcast.wav"
METADATA_FILE = OUTPUT_DIR / "youtube_metadata.json"
RESULT_FILE = OUTPUT_DIR / "spreaker_upload.json"

API_BASE = "https://api.spreaker.com/v2"
EXPECTED_SHOW_ID = "6806102"
EXPECTED_SHOW_TITLE = "OX News Daily"

# Automatic Spreaker advertising markers.
# Each marker allows a maximum of 4 advertisements.
# Timecodes are in milliseconds.
AD_CUEPOINTS = [
    {"timecode": 120000, "ads_max_count": 4},  # 2 minutes
    {"timecode": 240000, "ads_max_count": 4},  # 4 minutes
]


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



def find_model(data, identifier):
    """Find a Spreaker model object containing its identifying field."""
    if isinstance(data, dict):
        if data.get(identifier) is not None:
            return data

        for value in data.values():
            found = find_model(value, identifier)
            if found is not None:
                return found

    elif isinstance(data, list):
        for value in data:
            found = find_model(value, identifier)
            if found is not None:
                return found

    return None


def verify_show_destination(show_id, headers):
    """Fail before upload unless credentials target the intended OX News Daily show."""
    if str(show_id) != EXPECTED_SHOW_ID:
        raise RuntimeError(
            "SPREAKER_SHOW_ID does not match the intended OX News Daily show "
            f"({EXPECTED_SHOW_ID}). Update this repository's secret before uploading."
        )

    response = requests.get(
        f"{API_BASE}/shows/{show_id}",
        headers=headers,
        timeout=(30, 60),
    )

    if not response.ok:
        raise RuntimeError(
            "Could not verify the configured Spreaker show. "
            f"HTTP {response.status_code}: {response.text[:1200]}"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Spreaker returned invalid JSON for the show lookup.") from exc

    show = find_model(payload, "show_id")
    if show is None:
        raise RuntimeError("Spreaker show lookup returned no show object.")

    actual_id = str(show.get("show_id", ""))
    actual_title = str(show.get("title", "")).strip()

    if actual_id != EXPECTED_SHOW_ID:
        raise RuntimeError(
            f"Spreaker resolved show ID {actual_id}, expected {EXPECTED_SHOW_ID}."
        )

    if EXPECTED_SHOW_TITLE.casefold() not in actual_title.casefold():
        raise RuntimeError(
            "Spreaker show ID is not the expected OX News Daily show. "
            f"Returned show title: {actual_title!r}"
        )

    print(
        f"Verified Spreaker destination: {actual_title} "
        f"(show ID {actual_id}).",
        flush=True,
    )


def verify_uploaded_draft(episode_id, expected_show_id, headers):
    """Read the uploaded episode back from Spreaker and verify its owner, show and type."""
    response = requests.get(
        f"{API_BASE}/episodes/{episode_id}",
        headers=headers,
        timeout=(30, 60),
    )

    if not response.ok:
        raise RuntimeError(
            "Spreaker accepted the audio upload but episode verification failed. "
            f"HTTP {response.status_code}: {response.text[:1200]}"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError("Spreaker returned invalid JSON for the episode lookup.") from exc

    episode = find_model(payload, "episode_id")
    if episode is None:
        raise RuntimeError(
            f"Spreaker returned no episode object for episode {episode_id}."
        )

    actual_show_id = str(episode.get("show_id", ""))
    episode_type = str(episode.get("type", "")).upper()
    encoding_status = str(episode.get("encoding_status", "UNKNOWN")).upper()

    if actual_show_id != str(expected_show_id):
        raise RuntimeError(
            f"Episode {episode_id} belongs to show {actual_show_id}, "
            f"not expected show {expected_show_id}."
        )

    if episode_type != "DRAFT":
        raise RuntimeError(
            f"Episode {episode_id} is {episode_type or 'UNKNOWN'}, not DRAFT. "
            "It was not published by this workflow."
        )

    if encoding_status == "ERROR":
        raise RuntimeError(
            f"Episode {episode_id} is a draft, but Spreaker audio processing failed."
        )

    result = {
        "episode_id": str(episode_id),
        "show_id": actual_show_id,
        "type": episode_type,
        "encoding_status": encoding_status,
    }

    print(
        "Spreaker verification passed: "
        f"episode {episode_id}, show {actual_show_id}, "
        f"type {episode_type}, encoding {encoding_status}.",
        flush=True,
    )
    return result



def verify_published_episode(episode_id, expected_show_id, headers):
    """Read the episode back and require a public, recorded Spreaker episode."""
    response = requests.get(
        f"{API_BASE}/episodes/{episode_id}",
        headers=headers,
        timeout=(30, 60),
    )

    if not response.ok:
        raise RuntimeError(
            "Spreaker accepted the publish request but public verification failed. "
            f"HTTP {response.status_code}: {response.text[:1200]}"
        )

    try:
        payload = response.json()
    except ValueError as exc:
        raise RuntimeError(
            "Spreaker returned invalid JSON while verifying the published episode."
        ) from exc

    episode = find_model(payload, "episode_id")
    if episode is None:
        raise RuntimeError(
            f"Spreaker returned no episode object for episode {episode_id}."
        )

    actual_show_id = str(episode.get("show_id", ""))
    episode_type = str(episode.get("type", "")).upper()
    visibility = str(episode.get("visibility", "")).upper()
    encoding_status = str(episode.get("encoding_status", "UNKNOWN")).upper()

    if actual_show_id != str(expected_show_id):
        raise RuntimeError(
            f"Published episode {episode_id} belongs to show {actual_show_id}, "
            f"not expected show {expected_show_id}."
        )

    if episode_type != "RECORDED":
        raise RuntimeError(
            f"Episode {episode_id} has type {episode_type or 'UNKNOWN'}, "
            "not RECORDED after the publish request."
        )

    if visibility != "PUBLIC":
        raise RuntimeError(
            f"Episode {episode_id} visibility is {visibility or 'UNKNOWN'}, "
            "not PUBLIC after the publish request."
        )

    if encoding_status == "ERROR":
        raise RuntimeError(
            f"Episode {episode_id} is public but Spreaker audio processing failed."
        )

    result = {
        "episode_id": str(episode_id),
        "show_id": actual_show_id,
        "type": episode_type,
        "visibility": visibility,
        "encoding_status": encoding_status,
        "published_at": episode.get("published_at"),
    }

    print(
        "Spreaker public verification passed: "
        f"episode {episode_id}, show {actual_show_id}, "
        f"type {episode_type}, visibility {visibility}, "
        f"encoding {encoding_status}.",
        flush=True,
    )
    return result


def save_result(episode_id, show_id, title, status, details=None):
    """Save episode upload information."""
    result = {
        "show_id": show_id,
        "episode_id": str(episode_id),
        "title": title,
        "status": status,
        "details": details or {},
    }

    RESULT_FILE.parent.mkdir(parents=True, exist_ok=True)

    RESULT_FILE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def get_audio_duration_ms():
    """Read the actual duration of the generated WAV file."""

    with wave.open(str(AUDIO_FILE), "rb") as audio:
        frame_rate = audio.getframerate()
        frame_count = audio.getnframes()

        if frame_rate <= 0:
            raise RuntimeError("Invalid WAV audio sample rate.")

        duration_ms = round(
            frame_count * 1000 / frame_rate
        )

    return int(duration_ms)


def add_ad_cuepoints(episode_id, headers, duration_ms):
    """
    Add advertisements at 2 and 4 minutes.

    Each position allows a maximum of four advertisements.
    Markers beyond the audio duration are skipped.
    """

    valid_cuepoints = [
        cuepoint
        for cuepoint in AD_CUEPOINTS
        if cuepoint["timecode"] < duration_ms
    ]

    skipped_cuepoints = [
        cuepoint
        for cuepoint in AD_CUEPOINTS
        if cuepoint["timecode"] >= duration_ms
    ]

    print("", flush=True)
    print("=" * 55, flush=True)
    print("ADDING SPREAKER ADVERTISING MARKERS", flush=True)
    print(
        f"Episode duration: {duration_ms / 60000:.2f} minutes",
        flush=True,
    )

    for cuepoint in valid_cuepoints:
        minutes = cuepoint["timecode"] // 60000

        print(
            f"Ad marker at minute {minutes}: "
            f"maximum {cuepoint['ads_max_count']} ads",
            flush=True,
        )

    for cuepoint in skipped_cuepoints:
        minutes = cuepoint["timecode"] // 60000

        print(
            f"Skipping minute {minutes}: "
            "episode is not long enough.",
            flush=True,
        )

    if not valid_cuepoints:
        print(
            "WARNING: No advertising markers could be added.",
            flush=True,
        )
        print("=" * 55, flush=True)

        return {
            "success": False,
            "cuepoints": [],
            "skipped": skipped_cuepoints,
            "reason": "Episode too short for the configured markers.",
        }

    print("Sending cuepoints to Spreaker...", flush=True)

    response = requests.post(
        f"{API_BASE}/episodes/{episode_id}/cuepoints",
        headers=headers,
        data={
            "cuepoints": json.dumps(valid_cuepoints)
        },
        timeout=(30, 120),
    )

    if not response.ok:
        print(
            "ERROR: Spreaker rejected the advertising markers.",
            flush=True,
        )

        print(
            f"HTTP {response.status_code}: "
            f"{response.text[:2000]}",
            flush=True,
        )

        return {
            "success": False,
            "http_status": response.status_code,
            "error": response.text[:2000],
            "attempted_cuepoints": valid_cuepoints,
            "skipped": skipped_cuepoints,
        }

    try:
        response_data = response.json()
    except ValueError:
        response_data = {
            "raw_response": response.text[:1500]
        }

    print(
        "Advertising markers successfully submitted to Spreaker.",
        flush=True,
    )
    print("=" * 55, flush=True)

    return {
        "success": True,
        "cuepoints": valid_cuepoints,
        "skipped": skipped_cuepoints,
        "response": response_data,
    }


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

    if not description.startswith("contains AI\n\n"):
        raise ValueError(
            "The episode description must start with exactly "
            "'contains AI' followed by one blank line."
        )

    if isinstance(tags, list):
        tags_text = ",".join(
            str(tag).strip()
            for tag in tags
            if str(tag).strip()
        )
    else:
        tags_text = str(tags).strip()

    # Read actual WAV duration before uploading.
    duration_ms = get_audio_duration_ms()

    headers = {
        "Authorization": f"Bearer {token}",
        "User-Agent": "OXNewsDaily-AutomatedPodcast/1.0",
    }

    # Stop immediately if this repository's secret points to a different show.
    verify_show_destination(show_id, headers)

    print("=" * 55, flush=True)
    print("SPREAKER PUBLISHING UPLOAD", flush=True)
    print(f"Show ID: {show_id}", flush=True)
    print(f"Episode title: {title}", flush=True)
    print(
        f"Audio size: "
        f"{AUDIO_FILE.stat().st_size / (1024 * 1024):.2f} MB",
        flush=True,
    )
    print(
        f"Audio duration: {duration_ms / 60000:.2f} minutes",
        flush=True,
    )
    print("Publishing mode: PUBLISH IMMEDIATELY", flush=True)
    print("=" * 55, flush=True)

    # STEP 1: Create an unpublished Spreaker draft.
    draft_response = requests.post(
        f"{API_BASE}/episodes/drafts",
        headers=headers,
        data={
            "title": title,
            "show_id": show_id,
            "description": description,
            "tags": tags_text,
            "ai_generated": "1",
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

    # Save episode ID immediately in case a later step fails.
    save_result(
        episode_id=episode_id,
        show_id=show_id,
        title=title,
        status="draft_created",
        details={
            "audio_uploaded": False
        },
    )

    print(
        f"Draft created. Episode ID: {episode_id}",
        flush=True,
    )

    # STEP 2: Upload audio to the unpublished draft.
    print("Uploading podcast.wav to the Spreaker episode...", flush=True)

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

    # Confirm the episode really exists on the intended show and remains unpublished.
    episode_verification = verify_uploaded_draft(
        episode_id=episode_id,
        expected_show_id=EXPECTED_SHOW_ID,
        headers=headers,
    )

    print(
        "Podcast audio successfully uploaded and verified.",
        flush=True,
    )

    # STEP 3: Add automatic advertising markers.
    cuepoint_result = add_ad_cuepoints(
        episode_id=episode_id,
        headers=headers,
        duration_ms=duration_ms,
    )

    if not cuepoint_result.get("success"):
        print(
            "WARNING: Advertising markers were not fully applied. "
            "Continuing with episode publication.",
            flush=True,
        )

    # STEP 4: Publish the uploaded draft immediately.
    # Spreaker publishes a draft when published_at is set to the current UTC time.
    published_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    print(f"Publishing episode at {published_at} UTC...", flush=True)

    publish_response = requests.post(
        f"{API_BASE}/episodes/{episode_id}",
        headers=headers,
        data={"published_at": published_at},
        timeout=(30, 120),
    )

    if not publish_response.ok:
        save_result(
            episode_id=episode_id,
            show_id=show_id,
            title=title,
            status="publish_failed",
            details={
                "audio_uploaded": True,
                "upload_response": upload_data,
                "draft_verification": episode_verification,
                "cuepoint_result": cuepoint_result,
                "http_status": publish_response.status_code,
                "error": publish_response.text[:1500],
            },
        )
        raise RuntimeError(
            "Audio uploaded successfully, but Spreaker rejected the publish request. "
            "The episode may still be a draft. "
            f"HTTP {publish_response.status_code}: {publish_response.text[:2000]}"
        )

    published_verification = verify_published_episode(
        episode_id=episode_id,
        expected_show_id=EXPECTED_SHOW_ID,
        headers=headers,
    )

    # STEP 5: Save the verified public episode and advertising marker details.
    save_result(
        episode_id=episode_id,
        show_id=show_id,
        title=title,
        status="published",
        details={
            "audio_uploaded": True,
            "visibility": "PUBLIC",
            "published_at": published_at,
            "audio_duration_minutes": round(
                duration_ms / 60000, 2
            ),
            "upload_response": upload_data,
            "draft_verification": episode_verification,
            "published_verification": published_verification,
            "advertising_markers": cuepoint_result,
        },
    )

    print("", flush=True)
    print("=" * 55, flush=True)
    print("SPREAKER PUBLISHED UPLOAD COMPLETE", flush=True)
    print(f"Show: {show_id}", flush=True)
    print(f"Episode ID: {episode_id}", flush=True)
    print(f"Title: {title}", flush=True)
    print("Audio uploaded and episode published publicly.", flush=True)

    if cuepoint_result.get("success"):
        print(
            "2-minute marker: maximum 4 ads",
            flush=True,
        )
        print(
            "4-minute marker: maximum 4 ads",
            flush=True,
        )
        print(
            "Maximum possible ads across both markers: 8",
            flush=True,
        )
    else:
        print(
            "WARNING: Episode uploaded, but its duration "
            "was too short for the configured markers.",
            flush=True,
        )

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
