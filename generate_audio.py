
import base64
import os
import sys
import time
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

from google import genai


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"
NARRATION_FILE = OUTPUT_DIR / "narration.txt"
AUDIO_FILE = OUTPUT_DIR / "podcast.wav"

MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-3.8-flash-lite-tts",
)

VOICE = "Kore"
MAX_CHARS_PER_CHUNK = 2500

STYLE = (
    "Professional news podcast narration. Neutral, clear, "
    "confident delivery with natural pacing and pronunciation. "
    "Read the provided narration faithfully."
)


def split_text(text):
    """Split long narration into manageable chunks."""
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


def generate_audio_chunk(client, text, number, total):
    """Generate one WAV audio chunk, retrying temporary errors."""

    for attempt in range(1, 7):
        try:
            print(
                f"Generating audio {number}/{total}, "
                f"attempt {attempt}/6...",
                flush=True,
            )

            result = client.interactions.create(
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
                                        "style": STYLE,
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
            )

            audio_output = result.output_audio

            if not audio_output or not audio_output.data:
                raise RuntimeError(
                    "Gemini returned no audio data."
                )

            audio_bytes = base64.b64decode(
                audio_output.data
            )

            # Gemini 3.8 TTS returns WAV audio by default.
            # Confirm that the returned file is valid.
            with wave.open(
                __import__("io").BytesIO(audio_bytes),
                "rb",
            ) as wav_file:
                if wav_file.getnframes() <= 0:
                    raise RuntimeError(
                        "Gemini returned an empty WAV file."
                    )

            return audio_bytes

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

            retryable = any(
                code in message
                for code in retryable_codes
            )

            if not retryable or attempt == 6:
                raise

            delay = min(
                60,
                5 * (2 ** (attempt - 1)),
            )

            print(
                f"Temporary audio error: {exc}",
                flush=True,
            )
            print(
                f"Waiting {delay} seconds before retry...",
                flush=True,
            )

            time.sleep(delay)

    raise RuntimeError(
        f"Audio chunk {number} failed."
    )


def combine_audio_chunks(chunk_paths, final_path):
    """Combine compatible WAV chunks into a single WAV file."""

    if not chunk_paths:
        raise ValueError("No audio chunks were generated.")

    reference_params = None

    with wave.open(str(final_path), "wb") as output:
        for number, chunk_path in enumerate(
            chunk_paths,
            start=1,
        ):
            with wave.open(str(chunk_path), "rb") as source:
                params = source.getparams()

                if reference_params is None:
                    reference_params = params

                    output.setnchannels(params.nchannels)
                    output.setsampwidth(params.sampwidth)
                    output.setframerate(params.framerate)
                    output.setcomptype(
                        params.comptype,
                        params.compname,
                    )

                else:
                    expected = (
                        reference_params.nchannels,
                        reference_params.sampwidth,
                        reference_params.framerate,
                        reference_params.comptype,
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
                            "audio settings."
                        )

                frames = source.readframes(
                    source.getnframes()
                )
                output.writeframes(frames)

    with wave.open(str(final_path), "rb") as result:
        duration = (
            result.getnframes()
            / result.getframerate()
        )

    print(
        f"Combined audio duration: {duration / 60:.1f} minutes",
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
            f"Missing narration file: {NARRATION_FILE}. "
            "Generate and validate the script first."
        )

    narration = NARRATION_FILE.read_text(
        encoding="utf-8"
    ).strip()

    chunks = split_text(narration)

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    print("=" * 50, flush=True)
    print("PODCAST AUDIO GENERATION", flush=True)
    print(f"Model: {MODEL}", flush=True)
    print(f"Voice: {VOICE}", flush=True)
    print(f"Narration characters: {len(narration)}", flush=True)
    print(f"Audio chunks: {len(chunks)}", flush=True)
    print("=" * 50, flush=True)

    client = genai.Client(api_key=api_key)

    with TemporaryDirectory(
        prefix="podcast_audio_"
    ) as temp_directory:
        temp_directory = Path(temp_directory)
        chunk_paths = []

        for number, chunk in enumerate(
            chunks,
            start=1,
        ):
            audio_bytes = generate_audio_chunk(
                client,
                chunk,
                number,
                len(chunks),
            )

            chunk_path = (
                temp_directory / f"chunk_{number:03d}.wav"
            )

            chunk_path.write_bytes(audio_bytes)
            chunk_paths.append(chunk_path)

            print(
                f"Saved audio chunk {number}/{len(chunks)}",
                flush=True,
            )

        combine_audio_chunks(
            chunk_paths,
            AUDIO_FILE,
        )

    if (
        not AUDIO_FILE.exists()
        or AUDIO_FILE.stat().st_size == 0
    ):
        raise RuntimeError(
            "The final podcast audio file is missing or empty."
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
            f"ERROR: {exc}",
            file=sys.stderr,
            flush=True,
        )
        sys.exit(1)
