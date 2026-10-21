
import base64
import io
import os
import re
import sys
import tempfile
import time
import wave
from pathlib import Path

from google import genai


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "output" / "episode"
NARRATION_FILE = OUTPUT_DIR / "narration.txt"

AUDIO_FILE = OUTPUT_DIR / "podcast.wav"

# Gemini's dedicated text-to-speech model.
TTS_MODEL = os.getenv(
    "GEMINI_TTS_MODEL",
    "gemini-3.8-flash-lite-tts"
)

VOICE = "Kore"

SPEAKING_STYLE = (
    "Professional news podcast narrator. "
    "Clear pronunciation, warm and confident voice, "
    "steady natural pacing, neutral informative delivery. "
    "Read the supplied text verbatim without adding words."
)

# Keep requests manageable and split only at whitespace.
MAX_CHARS_PER_CHUNK = 2800


def split_narration(text):
    """Split narration into manageable chunks at word boundaries."""
    text = re.sub(r"\s+", " ", text).strip()

    if not text:
        raise ValueError("The narration file is empty.")

    words = text.split()
    chunks = []
    current_words = []
    current_length = 0

    for word in words:
        extra_length = len(word) + (1 if current_words else 0)

        if (
            current_words
            and current_length + extra_length > MAX_CHARS_PER_CHUNK
        ):
            chunks.append(" ".join(current_words))
            current_words = []
            current_length = 0
            extra_length = len(word)

        if len(word) > MAX_CHARS_PER_CHUNK:
            raise ValueError(
                "A single word exceeds the audio chunk size."
            )

        current_words.append(word)
        current_length += extra_length

    if current_words:
        chunks.append(" ".join(current_words))

    return chunks


def request_audio(client, text, chunk_number, total_chunks):
    """Generate audio, retrying temporary API failures."""

    for attempt in range(1, 7):
        try:
            print(
                f"Generating audio chunk {chunk_number}/{total_chunks} "
                f"(attempt {attempt}/6)...",
                flush=True,
            )

            response = client.models.generate_content(
                model=TTS_MODEL,
                contents=[
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": text,
                                "speech_metadata": {
                                    "style": SPEAKING_STYLE
                                },
                            }
                        ],
                    }
                ],
                config={
                    "response_modalities": ["AUDIO"],
                    "speech_config": {
                        "voice_config": {
                            "voice": VOICE
                        }
                    },
                },
            )

            for candidate in response.candidates or []:
                for part in candidate.content.parts or []:
                    inline_data = part.inline_data

                    if not inline_data:
                        continue

                    mime_type = inline_data.mime_type or ""

                    if not mime_type.startswith("audio/"):
                        continue

                    audio_data = inline_data.data

                    if isinstance(audio_data, str):
                        audio_data = base64.b64decode(audio_data)

                    if not audio_data:
                        continue

                    # Confirm the response is a readable WAV file.
                    with wave.open(
                        io.BytesIO(audio_data), "rb"
                    ) as wav_check:
                        if wav_check.getnframes() == 0:
                            raise ValueError(
                                "Gemini returned an empty audio file."
                            )

                    return audio_data

            raise RuntimeError(
                "Gemini returned no usable audio data."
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
                or attempt == 6
            ):
                raise

            delay = min(60, 5 * (2 ** (attempt - 1)))

            print(
                f"Temporary audio API error: {exc}",
                flush=True,
            )
            print(
                f"Retrying in {delay} seconds...",
                flush=True,
            )

            time.sleep(delay)

    raise RuntimeError(
        f"Audio chunk {chunk_number} failed after all retries."
    )


def combine_wav_files(part_paths, final_path):
    """Join WAV files while retaining one valid WAV header."""

    if not part_paths:
        raise ValueError("No audio chunks were generated.")

    reference_params = None
    total_frames = 0

    with wave.open(str(final_path), "wb") as output_wav:
        for index, part_path in enumerate(part_paths, start=1):
            with wave.open(str(part_path), "rb") as input_wav:
                params = input_wav.getparams()

                if reference_params is None:
                    reference_params = params

                    output_wav.setnchannels(params.nchannels)
                    output_wav.setsampwidth(params.sampwidth)
                    output_wav.setframerate(params.framerate)
                    output_wav.setcomptype(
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
                            f"Audio chunk {index} has incompatible "
                            "WAV settings and cannot be joined safely."
                        )

                frames = input_wav.readframes(
                    input_wav.getnframes()
                )

                output_wav.writeframes(frames)
                total_frames += params.nframes

    duration_seconds = (
        total_frames / reference_params.framerate
    )

    print(
        f"Combined audio duration: "
        f"{duration_seconds / 60:.1f} minutes",
        flush=True,
    )


def main():
    if not os.getenv("GEMINI_API_KEY"):
        raise RuntimeError(
            "GEMINI_API_KEY is missing from GitHub Actions Secrets."
        )

    if not NARRATION_FILE.exists():
        raise FileNotFoundError(
            f"Narration file not found: {NARRATION_FILE}. "
            "Run script generation and validation first."
        )

    narration = NARRATION_FILE.read_text(
        encoding="utf-8"
    ).strip()

    chunks = split_narration(narration)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 55, flush=True)
    print("PODCAST TEXT-TO-SPEECH GENERATION", flush=True)
    print("=" * 55, flush=True)
    print(f"TTS model: {TTS_MODEL}", flush=True)
    print(f"Voice: {VOICE}", flush=True)
    print(f"Narration characters: {len(narration)}", flush=True)
    print(f"Audio chunks required: {len(chunks)}", flush=True)

    client = genai.Client(
        api_key=os.environ["GEMINI_API_KEY"]
    )

    # Temporary files are removed automatically when processing ends.
    with tempfile.TemporaryDirectory(
        prefix="podcast_audio_"
    ) as temp_dir:
        part_paths = []

        for index, chunk in enumerate(chunks, start=1):
            audio_data = request_audio(
                client,
                chunk,
                index,
                len(chunks),
            )

            part_path = (
                Path(temp_dir) / f"chunk_{index:03d}.wav"
            )

            part_path.write_bytes(audio_data)
            part_paths.append(part_path)

            print(
                f"Saved temporary audio chunk "
                f"{index}/{len(chunks)}",
                flush=True,
            )

        combine_wav_files(
            part_paths,
            AUDIO_FILE,
        )

    if not AUDIO_FILE.exists() or AUDIO_FILE.stat().st_size == 0:
        raise RuntimeError(
            "The final podcast audio file was not created."
        )

    print("", flush=True)
    print("=" * 55, flush=True)
    print("PODCAST AUDIO GENERATION COMPLETE", flush=True)
    print(f"Audio file: {AUDIO_FILE}", flush=True)
    print(
        f"File size: {AUDIO_FILE.stat().st_size / (1024 * 1024):.2f} MB",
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
