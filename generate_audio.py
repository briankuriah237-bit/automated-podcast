
import base64
import hashlib
import json
import os
import sys
import time
import wave
from pathlib import Path
from io import BytesIO

from google import genai
from google.genai import types


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"
NARRATION_FILE = OUTPUT_DIR / "narration.txt"
AUDIO_DIR = OUTPUT_DIR / "audio_chunks"
AUDIO_FILE = OUTPUT_DIR / "podcast.wav"
MANIFEST_FILE = AUDIO_DIR / "manifest.json"

MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-3.8-flash-lite-tts",
)

VOICE = "Kore"
MAX_CHARS_PER_CHUNK = 1000
REQUEST_TIMEOUT_SECONDS = 90
MAX_ATTEMPTS = 4


def split_text(text):
    """Split narration into manageable chunks at word boundaries."""
    text = " ".join(text.split())

    if not text:
        raise ValueError("The narration file is empty.")

    chunks = []
    remaining = text

    while len(remaining) > MAX_CHARS_PER_CHUNK:
        split_at = remaining.rfind(
            " ",
            0,
            MAX_CHARS_PER_CHUNK,
        )

        if split_at <= 0:
            split_at = MAX_CHARS_PER_CHUNK

        chunks.append(remaining[:split_at].strip())
        remaining = remaining[split_at:].strip()

    if remaining:
        chunks.append(remaining)

    return chunks


def is_valid_wav(path):
    if not path.exists() or path.stat().st_size == 0:
        return False

    try:
        with wave.open(str(path), "rb") as audio:
            return audio.getnframes() > 0
    except Exception:
        return False


def request_audio(client, text, number, total):
    """Generate one audio chunk with a bounded timeout."""

    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.monotonic()

        print(
            f"Generating audio chunk {number}/{total} "
            f"(attempt {attempt}/{MAX_ATTEMPTS})...",
            flush=True,
        )

        try:
            interaction = client.interactions.create(
                model=MODEL,
                input=[
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": text,
                                "annotations": [
                                    {
                                        "type": "speech_metadata",
                                        "style": (
                                            "Professional news podcast "
                                            "narration. Clear, neutral, "
                                            "confident delivery with "
                                            "natural pacing. Read the "
                                            "supplied narration faithfully."
                                        ),
                                    }
                                ],
                            }
                        ],
                    }
                ],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [
                        {"voice": VOICE}
                    ]
                },
                # The Interactions API takes this timeout in seconds.
                timeout=REQUEST_TIMEOUT_SECONDS,
            )

            audio_output = interaction.output_audio

            if not audio_output or not audio_output.data:
                raise RuntimeError(
                    "Gemini returned no audio data."
                )

            audio_bytes = base64.b64decode(
                audio_output.data
            )

            with wave.open(BytesIO(audio_bytes), "rb") as check:
                if check.getnframes() <= 0:
                    raise RuntimeError(
                        "Gemini returned an empty WAV file."
                    )

            elapsed = time.monotonic() - started

            print(
                f"Chunk {number}/{total} completed "
                f"in {elapsed:.1f} seconds.",
                flush=True,
            )

            return audio_bytes

        except Exception as exc:
            message = str(exc).upper()
            exception_name = type(exc).__name__.upper()

            retryable_codes = [
                "408",
                "429",
                "500",
                "502",
                "503",
                "504",
                "UNAVAILABLE",
                "RESOURCE_EXHAUSTED",
                "INTERNAL",
                "DEADLINE_EXCEEDED",
                "TIMEOUT",
                "TIMED OUT",
                "CONNECTION RESET",
            ]

            retryable = (
                any(code in message for code in retryable_codes)
                or any(
                    word in exception_name
                    for word in [
                        "TIMEOUT",
                        "CONNECTERROR",
                        "NETWORKERROR",
                        "REMOTEPROTOCOLERROR",
                    ]
                )
            )

            if not retryable or attempt == MAX_ATTEMPTS:
                raise

            delay = min(
                30,
                5 * (2 ** (attempt - 1)),
            )

            print(
                f"Temporary audio error: {type(exc).__name__}: {exc}",
                flush=True,
            )
            print(
                f"Retrying chunk {number} in {delay} seconds.",
                flush=True,
            )

            time.sleep(delay)

    raise RuntimeError(
        f"Chunk {number} failed after {MAX_ATTEMPTS} attempts."
    )


def save_manifest(narration_hash, total_chunks):
    completed = sum(
        1
        for index in range(1, total_chunks + 1)
        if is_valid_wav(
            AUDIO_DIR / f"chunk_{index:03d}.wav"
        )
    )

    MANIFEST_FILE.write_text(
        json.dumps(
            {
                "narration_sha256": narration_hash,
                "total_chunks": total_chunks,
                "completed_chunks": completed,
            },
            indent=2,
        ),
        encoding="utf-8",
    )


def prepare_chunk_folder(narration_hash):
    AUDIO_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    old_hash = None

    if MANIFEST_FILE.exists():
        try:
            data = json.loads(
                MANIFEST_FILE.read_text(encoding="utf-8")
            )
            old_hash = data.get("narration_sha256")
        except (OSError, json.JSONDecodeError):
            old_hash = None

    if old_hash != narration_hash:
        print(
            "Narration changed. Removing old audio chunks.",
            flush=True,
        )

        for path in AUDIO_DIR.glob("chunk_*.wav"):
            path.unlink()

        MANIFEST_FILE.unlink(missing_ok=True)


def combine_wav_files(chunk_paths, destination):
    if not chunk_paths:
        raise ValueError("No audio chunks are available.")

    reference = None

    with wave.open(str(destination), "wb") as output:
        for number, path in enumerate(chunk_paths, start=1):
            if not is_valid_wav(path):
                raise ValueError(
                    f"Audio chunk {number} is missing or invalid."
                )

            with wave.open(str(path), "rb") as source:
                params = source.getparams()

                if reference is None:
                    reference = params

                    output.setnchannels(params.nchannels)
                    output.setsampwidth(params.sampwidth)
                    output.setframerate(params.framerate)
                    output.setcomptype(
                        params.comptype,
                        params.compname,
                    )
                else:
                    expected = (
                        reference.nchannels,
                        reference.sampwidth,
                        reference.framerate,
                        reference.comptype,
                    )
                    actual = (
                        params.nchannels,
                        params.sampwidth,
                        params.framerate,
                        params.comptype,
                    )

                    if actual != expected:
                        raise ValueError(
                            f"Audio chunk {number} has incompatible "
                            "WAV settings."
                        )

                output.writeframes(
                    source.readframes(source.getnframes())
                )

    with wave.open(str(destination), "rb") as audio:
        duration = audio.getnframes() / audio.getframerate()

    print(
        f"Combined audio duration: {duration / 60:.1f} minutes.",
        flush=True,
    )


def main():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is missing from GitHub Secrets."
        )

    if not NARRATION_FILE.exists():
        raise FileNotFoundError(
            f"Narration file not found: {NARRATION_FILE}"
        )

    narration = NARRATION_FILE.read_text(
        encoding="utf-8"
    ).strip()

    chunks = split_text(narration)

    narration_hash = hashlib.sha256(
        narration.encode("utf-8")
    ).hexdigest()

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    prepare_chunk_folder(narration_hash)

    # Timeout is specified in milliseconds in HttpOptions.
    # Disable SDK retries: request_audio manages retries itself.
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=REQUEST_TIMEOUT_SECONDS * 1000,
            retry_options=types.HttpRetryOptions(
                attempts=1
            ),
        ),
    )

    print("=" * 50, flush=True)
    print("PODCAST AUDIO GENERATION", flush=True)
    print(f"Model: {MODEL}", flush=True)
    print(f"Voice: {VOICE}", flush=True)
    print(f"Narration characters: {len(narration)}", flush=True)
    print(f"Chunks required: {len(chunks)}", flush=True)
    print(
        f"Per-request timeout: {REQUEST_TIMEOUT_SECONDS} seconds",
        flush=True,
    )
    print("=" * 50, flush=True)

    chunk_paths = []

    for number, chunk in enumerate(chunks, start=1):
        chunk_path = (
            AUDIO_DIR / f"chunk_{number:03d}.wav"
        )
        chunk_paths.append(chunk_path)

        if is_valid_wav(chunk_path):
            print(
                f"Reusing chunk {number}/{len(chunks)}.",
                flush=True,
            )
            continue

        audio_bytes = request_audio(
            client,
            chunk,
            number,
            len(chunks),
        )

        # Save each completed chunk immediately.
        chunk_path.write_bytes(audio_bytes)

        save_manifest(
            narration_hash,
            len(chunks),
        )

        print(
            f"Saved chunk {number}/{len(chunks)}.",
            flush=True,
        )

    combine_wav_files(
        chunk_paths,
        AUDIO_FILE,
    )

    if (
        not AUDIO_FILE.exists()
        or AUDIO_FILE.stat().st_size == 0
    ):
        raise RuntimeError(
            "The final podcast WAV file is missing or empty."
        )

    print("", flush=True)
    print("PODCAST AUDIO GENERATION COMPLETE", flush=True)
    print(f"Audio saved to: {AUDIO_FILE}", flush=True)
    print(
        f"File size: "
        f"{AUDIO_FILE.stat().st_size / (1024 * 1024):.2f} MB",
        flush=True,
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
