import tempfile
import unittest
from pathlib import Path
from collections import namedtuple
from unittest.mock import patch

from tools.free_model_brain import FreeModelBrain, MODEL_SPECS, ROLE_MODEL

class FreeModelBrainTests(unittest.TestCase):
    def test_three_pinned_q4_models_exist(self):
        self.assertEqual(set(MODEL_SPECS), {"qwen7", "qwen14", "deepseek7"})
        self.assertEqual(len(MODEL_SPECS["qwen7"]["files"]), 2)
        self.assertEqual(len(MODEL_SPECS["qwen14"]["files"]), 3)
        self.assertEqual(len(MODEL_SPECS["deepseek7"]["files"]), 1)
        self.assertTrue(all(len(x["revision"]) == 40 for x in MODEL_SPECS.values()))

    def test_models_have_distinct_specialist_roles(self):
        self.assertEqual(ROLE_MODEL["research_director"], "qwen7")
        self.assertEqual(ROLE_MODEL["claim_extractor"], "qwen7")
        self.assertEqual(ROLE_MODEL["self_improvement_engineer"], "qwen7")
        self.assertEqual(ROLE_MODEL["story_editor"], "qwen14")
        self.assertEqual(ROLE_MODEL["script_editor"], "qwen14")
        self.assertEqual(ROLE_MODEL["fact_checker"], "deepseek7")
        self.assertEqual(ROLE_MODEL["technical_director"], "deepseek7")
        self.assertEqual(ROLE_MODEL["topic_scout_backup"], "deepseek7")
        self.assertEqual(ROLE_MODEL["implementation_reviewer"], "qwen14")
        self.assertEqual(ROLE_MODEL["fact_checker_second_opinion"], "qwen7")
        self.assertEqual(ROLE_MODEL["brain_cycle_analyst"], "qwen7")
        self.assertEqual(ROLE_MODEL["brain_cycle_creative"], "qwen14")
        self.assertEqual(ROLE_MODEL["brain_cycle_critic"], "deepseek7")
        self.assertTrue(FreeModelBrain.supports_independent_review)
        self.assertEqual(set(ROLE_MODEL.values()), {"qwen7", "qwen14", "deepseek7"})

    def test_health_has_zero_paid_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            brain = FreeModelBrain(cache_root=Path(tmp) / "cache")
            health = brain.health()
            brain.close()
        self.assertEqual(health["cost_per_inference"], 0.0)
        self.assertFalse(health["api_key_required"])
        self.assertFalse(health["runpod_resource_required"])

    def test_deepseek_reasoning_text_can_precede_json(self):
        value = FreeModelBrain.parse_json("<think>reasoning</think>\n{\"verdict\":\"supported\"}")
        self.assertEqual(value["verdict"], "supported")

    def test_reasoning_prefix_with_example_object_uses_final_json(self):
        text = """<think>First consider an example {"draft": true}.
Now produce the final object.</think>
{"ok": true, "model": "deepseek"}"""
        self.assertEqual(
            FreeModelBrain.parse_json(text),
            {"ok": True, "model": "deepseek"},
        )

    def test_non_json_is_rejected(self):
        with self.assertRaises(ValueError):
            FreeModelBrain.parse_json("no structured response")

    def test_unknown_role_is_blocked_without_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            brain = FreeModelBrain(cache_root=Path(tmp) / "cache")
            result = brain.call_json("unknown_role", "task", {})
            brain.close()
        self.assertEqual(result.status, "blocked_unknown_role")

    def test_download_keeps_first_split_filename(self):
        usage = namedtuple("Usage", "total used free")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "cache"
            root.mkdir()
            seen = []
            def fake_download(repo_id, filename, revision, cache_dir):
                path = Path(cache_dir) / "models--test" / "snapshots" / revision / filename
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"test")
                seen.append(path)
                return str(path)
            brain = FreeModelBrain(cache_root=root)
            with patch("tools.free_model_brain.shutil.disk_usage", return_value=usage(30_000_000_000, 1_000_000_000, 29_000_000_000)), patch("tools.free_model_brain.hf_hub_download", side_effect=fake_download):
                first = brain._download_model("qwen7")
            self.assertEqual(first.name, MODEL_SPECS["qwen7"]["first_file"])
            self.assertIn("-00001-of-00002.gguf", first.name)
            self.assertEqual(len(seen), 2)
            brain.close()

    def test_14b_context_is_reduced_for_16gb_runner(self):
        self.assertEqual(MODEL_SPECS["qwen14"]["context"], 4096)

    def test_smoke_test_routes_through_all_three_models_sequentially(self):
        calls = []
        def fake_call(role, task, context, **kwargs):
            calls.append(role)
            return type("Result", (), {
                "status": "completed",
                "data": {"ok": True},
                "error": None,
                "usage": {"completion_tokens": 12, "tokens_per_second": 2.0},
                "enabled": True,
            })()
        with tempfile.TemporaryDirectory() as tmp:
            brain = FreeModelBrain(cache_root=Path(tmp) / "cache")
            with patch.object(brain, "call_json", side_effect=fake_call):
                report = brain.smoke_test()
            brain.close()
        self.assertEqual(calls, ["research_director", "story_editor", "fact_checker"])
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["models_tested"], 3)
        self.assertEqual(report["inference_cost_usd"], 0.0)

    def test_close_removes_temporary_model_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "cache"
            brain = FreeModelBrain(cache_root=root)
            root.joinpath("marker").write_text("remove me", encoding="utf-8")
            brain.close()
            self.assertFalse(root.exists())

if __name__ == "__main__":
    unittest.main()
