import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.openai_thumbnail_generator import generate_thumbnail


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class OpenAIThumbnailGeneratorTests(unittest.TestCase):
    def make_concept(self, folder):
        path = Path(folder) / "thumbnail_concept_candidate.json"
        path.write_text(json.dumps({
            "recommended_concept_id": "c1",
            "concepts": [
                {"concept_id": "c1", "generation_prompt": "Original investigative newsroom-style image."},
                {"concept_id": "c2", "generation_prompt": "Unused alternate."},
            ],
        }), encoding="utf-8")
        return path

    def test_generation_requires_explicit_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            concept = self.make_concept(tmp)
            with patch("tools.openai_thumbnail_generator.urlopen") as send:
                result = generate_thumbnail(concept, Path(tmp) / "thumbnail.jpg",
                                             api_key="test", approved=False)
        self.assertEqual(result["status"], "blocked_approval_required")
        send.assert_not_called()

    def test_generation_requires_api_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            concept = self.make_concept(tmp)
            result = generate_thumbnail(concept, Path(tmp) / "thumbnail.jpg",
                                         api_key="", approved=True)
        self.assertEqual(result["status"], "blocked_missing_api_key")

    def test_generation_is_one_low_quality_landscape_jpeg(self):
        jpeg = b"\xff\xd8\xff" + b"jpeg-data"
        payload = {"id":"image_response_test","data":[{"b64_json":base64.b64encode(jpeg).decode()}],
                   "usage":{"input_tokens":100,"output_tokens":824}}
        with tempfile.TemporaryDirectory() as tmp:
            concept = self.make_concept(tmp)
            output = Path(tmp) / "thumbnail.jpg"
            with patch("tools.openai_thumbnail_generator.urlopen", return_value=FakeResponse(payload)) as send:
                result = generate_thumbnail(concept, output, api_key="test", approved=True, budget_usd=0.05)
            request = json.loads(send.call_args.args[0].data.decode())
            self.assertEqual(request["model"], "gpt-image-2.6-flare")
            self.assertEqual(request["n"], 1)
            self.assertEqual(request["size"], "1536x864")
            self.assertEqual(request["quality"], "low")
            self.assertEqual(request["output_format"], "jpeg")
            self.assertIn("Original investigative newsroom-style image.", request["prompt"])
            self.assertEqual(output.read_bytes(), jpeg)
            self.assertEqual(result["status"], "completed")
            self.assertTrue(output.with_suffix(".generation.json").is_file())

    def test_generation_budget_is_bounded_before_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            concept = self.make_concept(tmp)
            with patch("tools.openai_thumbnail_generator.urlopen") as send:
                result = generate_thumbnail(concept, Path(tmp) / "thumbnail.jpg",
                                             api_key="test", approved=True, budget_usd=0.08)
        self.assertEqual(result["status"], "blocked_image_budget")
        send.assert_not_called()


if __name__ == "__main__":
    unittest.main()
