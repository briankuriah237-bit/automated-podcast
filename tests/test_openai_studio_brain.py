import json
import os
import tempfile
import unittest
from unittest.mock import patch

from tools.openai_studio_brain import OpenAIStudioBrain


class FakeHTTPResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class OpenAIStudioBrainTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.env = patch.dict(os.environ, {
            "OPENAI_STUDIO_BRAIN_ENABLED": "true",
            "OPENAI_STUDIO_BRAIN_MODEL": "gpt-6.2-sol",
            "OPENAI_STUDIO_EXPERT_MODEL": "gpt-6.3-astra",
            "OPENAI_STUDIO_BRAIN_CACHE_PATH": self.temp.name + "/cache.json",
            "OPENAI_STUDIO_BRAIN_REQUEST_BUDGET_USD": "0.05",
            "OPENAI_STUDIO_BRAIN_BUDGET_USD": "0.10",
        }, clear=False)
        self.env.start()

    def tearDown(self):
        self.env.stop()
        self.temp.cleanup()

    def test_missing_key_blocks_without_api_request(self):
        brain = OpenAIStudioBrain(api_key="")
        result = brain.call_json("brain_cycle_analyst", "Assess", {})
        self.assertEqual(result.status, "disabled_no_api_key")

    def test_disabled_switch_blocks_without_api_request(self):
        with patch.dict(os.environ, {"OPENAI_STUDIO_BRAIN_ENABLED": "false"}):
            result = OpenAIStudioBrain(api_key="test").call_json("brain_cycle_analyst", "Assess", {})
        self.assertEqual(result.status, "blocked_disabled")

    def test_default_model_is_gpt_62_sol_and_success_is_cached(self):
        payload = {
            "id": "resp_test",
            "status": "completed",
            "output": [{
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": json.dumps({"decision": "ok"}), "annotations": []}],
            }],
            "usage": {"input_tokens": 100, "output_tokens": 20},
        }
        with patch("tools.openai_studio_brain.urlopen", return_value=FakeHTTPResponse(payload)) as send:
            brain = OpenAIStudioBrain(api_key="test")
            result = brain.call_json("brain_cycle_analyst", "Assess the system", {"finding": "test"})
            self.assertEqual(result.status, "completed")
            self.assertEqual(result.data, {"decision": "ok"})
            self.assertEqual(result.usage["model"], "gpt-6.2-sol")
            cached = brain.call_json("brain_cycle_analyst", "Assess the system", {"finding": "test"})
        self.assertEqual(cached.status, "completed")
        self.assertTrue(cached.usage["cache_hit"])
        self.assertEqual(send.call_count, 1)

    def test_astra_requires_explicit_approval(self):
        with patch.dict(os.environ, {"OPENAI_DEEP_MODEL_APPROVED": "false"}):
            brain = OpenAIStudioBrain(api_key="test")
            self.assertEqual(brain._model_for_role("self_improvement_engineer"), "gpt-6.2-sol")
        with patch.dict(os.environ, {"OPENAI_DEEP_MODEL_APPROVED": "true"}):
            brain = OpenAIStudioBrain(api_key="test")
            self.assertEqual(brain._model_for_role("self_improvement_engineer"), "gpt-6.3-astra")

    def test_estimated_cost_is_bounded(self):
        with patch.dict(os.environ, {"OPENAI_STUDIO_BRAIN_REQUEST_BUDGET_USD": "0.001"}):
            brain = OpenAIStudioBrain(api_key="test")
            result = brain.call_json("brain_cycle_analyst", "A" * 10000, {"data": "B" * 10000})
        self.assertEqual(result.status, "blocked_cost_budget")


    def test_thumbnail_images_are_sent_as_low_detail_vision_inputs_and_cached(self):
        payload = {
            "id": "resp_image_test",
            "status": "completed",
            "output": [{
                "type": "message", "role": "assistant",
                "content": [{"type": "output_text", "text": json.dumps({"decision": "completed"}), "annotations": []}],
            }],
            "usage": {"input_tokens": 500, "output_tokens": 30},
        }
        thumbnail = "https://i.ytimg.com/vi/example/hqdefault.jpg"
        uploaded_image = "https://github.com/user-attachments/assets/ab12cd34"
        with patch("tools.openai_studio_brain.urlopen", return_value=FakeHTTPResponse(payload)) as send:
            brain = OpenAIStudioBrain(api_key="test")
            result = brain.call_json(
                "competitor_channel_analyst", "Study competitor packaging", {"videos": []},
                image_urls=[thumbnail, uploaded_image, "https://attacker.example/image.jpg"],
            )
        self.assertEqual(result.status, "completed")
        request_body = json.loads(send.call_args.args[0].data.decode("utf-8"))
        content = request_body["input"][0]["content"]
        image_parts = [part for part in content if part["type"] == "input_image"]
        self.assertEqual(len(image_parts), 2)
        self.assertEqual(image_parts[0]["image_url"], thumbnail)
        self.assertEqual(image_parts[1]["image_url"], uploaded_image)
        self.assertEqual(image_parts[0]["detail"], "low")
        self.assertEqual(image_parts[1]["detail"], "low")


    def test_inline_image_data_urls_from_private_resource_library_are_sent_to_vision(self):
        payload = {
            "id": "resp_r2_image_test",
            "status": "completed",
            "output": [{
                "type": "message",
                "content": [{"type": "output_text", "text": json.dumps({"decision": "completed"}), "annotations": []}],
            }],
            "usage": {"input_tokens": 500, "output_tokens": 30},
        }
        image_data_url = "data:image/jpeg;base64,anBlZy1kYXRh"
        with patch("tools.openai_studio_brain.urlopen", return_value=FakeHTTPResponse(payload)) as send:
            brain = OpenAIStudioBrain(api_key="test")
            result = brain.call_json(
                "research_director",
                "Assess locally extracted R2 visual material",
                {"resource_id": "r2:abc"},
                image_data_urls=[image_data_url, "data:text/plain;base64,dGVzdA=="],
            )
        self.assertEqual(result.status, "completed")
        request_body = json.loads(send.call_args.args[0].data.decode("utf-8"))
        content = request_body["input"][0]["content"]
        images = [part for part in content if part["type"] == "input_image"]
        self.assertEqual(len(images), 1)
        self.assertEqual(images[0]["image_url"], image_data_url)
        self.assertEqual(images[0]["detail"], "low")


    def test_health_exposes_openai_readiness_and_compatibility_usage(self):
        brain = OpenAIStudioBrain(api_key="test")
        health = brain.health()
        self.assertEqual(health["provider"], "openai")
        self.assertTrue(health["available"])
        self.assertIs(brain.usage, brain.usage_records)


if __name__ == "__main__":
    unittest.main()
