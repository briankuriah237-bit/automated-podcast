from __future__ import annotations

import json
import os
import tempfile
import unittest
from unittest import mock

from tools import openai_research_engine as research


class _FakeResponse:
    def __init__(self, payload: dict):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def _response_payload(*, response_text: str | None = None):
    text = response_text or json.dumps({
        "resources": [{
            "area": "01_research",
            "query": "SEC filings",
            "title": "SEC filing",
            "url": "https://www.sec.gov/Archives/edgar/data/123/filing.htm",
            "summary": "An official filing.",
            "published": "2025-01-01",
            "why_relevant": "Primary record",
        }],
        "coverage_gaps": [],
        "important_disagreements": [],
    })
    return {
        "id": "resp_test_123",
        "output": [
            {
                "type": "web_search_call",
                "id": "ws_1",
                "action": {
                    "type": "search",
                    "queries": ["SEC filings"],
                    "sources": [{
                        "url": "https://www.sec.gov/Archives/edgar/data/123/filing.htm",
                        "title": "SEC filing",
                    }],
                },
            },
            {
                "type": "message",
                "content": [{
                    "type": "output_text",
                    "text": text,
                    "annotations": [{
                        "type": "url_citation",
                        "url": "https://www.sec.gov/Archives/edgar/data/123/filing.htm",
                        "title": "SEC filing",
                        "start_index": 0,
                        "end_index": 10,
                    }],
                }],
            },
        ],
        "usage": {"input_tokens": 1000, "output_tokens": 500},
    }


class OpenAIResearchEngineTests(unittest.TestCase):
    def setUp(self):
        self.env = mock.patch.dict(os.environ, {
            "OPENAI_RESEARCH_ENABLED": "true",
            "OPENAI_PAID_SEARCH_APPROVED": "true",
            "OPENAI_DEEP_MODEL_APPROVED": "true",
            "OPENAI_RESEARCH_MODEL": "gpt-6-luna",
            "OPENAI_DEEP_RESEARCH_MODEL": "gpt-6.3-astra",
            "OPENAI_MAX_REQUEST_BUDGET_USD": "0.50",
            "OPENAI_RESEARCH_BUDGET_USD": "1.00",
        }, clear=False)
        self.tempdir = tempfile.TemporaryDirectory()
        self.cache_file = os.path.join(self.tempdir.name, "cache.json")
        self.cache_env = mock.patch.dict(os.environ, {"OPENAI_RESEARCH_CACHE_PATH": self.cache_file}, clear=False)
        self.env.start()
        self.cache_env.start()

    def tearDown(self):
        self.cache_env.stop()
        self.env.stop()
        self.tempdir.cleanup()

    def test_disabled_by_default_makes_no_request(self):
        with mock.patch.dict(os.environ, {"OPENAI_RESEARCH_ENABLED": "false"}, clear=False):
            engine = research.OpenAIResearchEngine(api_key="sk-test")
            with mock.patch.object(research, "urlopen") as call:
                result = engine.research("Search for documentary sources")
        self.assertEqual(result["status"], "blocked_disabled")
        call.assert_not_called()

    def test_missing_api_key_makes_no_request(self):
        with mock.patch.dict(os.environ, {"OPENAI_RESEARCH_ENABLED": "true"}, clear=False):
            engine = research.OpenAIResearchEngine(api_key="")
            with mock.patch.object(research, "urlopen") as call:
                result = engine.research("Search for documentary sources")
        self.assertEqual(result["status"], "blocked_missing_api_key")
        call.assert_not_called()

    def test_paid_search_requires_explicit_approval(self):
        with mock.patch.dict(os.environ, {"OPENAI_PAID_SEARCH_APPROVED": "false"}, clear=False):
            engine = research.OpenAIResearchEngine(api_key="sk-test")
            with mock.patch.object(research, "urlopen") as call:
                result = engine.research("Search for documentary sources")
        self.assertEqual(result["status"], "blocked_paid_search_approval_required")
        call.assert_not_called()

    def test_expensive_deep_model_requires_separate_approval(self):
        with mock.patch.dict(os.environ, {"OPENAI_DEEP_MODEL_APPROVED": "false"}, clear=False):
            engine = research.OpenAIResearchEngine(api_key="sk-test")
            with mock.patch.object(research, "urlopen") as call:
                result = engine.research("Investigate a complex case", depth="deep")
        self.assertEqual(result["status"], "blocked_deep_model_approval_required")
        call.assert_not_called()

    def test_gpt_62_sol_is_allowed_as_the_configured_standard_model(self):
        with mock.patch.dict(os.environ, {
            "OPENAI_RESEARCH_MODEL": "gpt-6.2-sol",
            "OPENAI_DEEP_MODEL_APPROVED": "false",
        }, clear=False):
            engine = research.OpenAIResearchEngine(api_key="sk-test")
            fake = _FakeResponse(_response_payload())
            with mock.patch.object(research, "urlopen", return_value=fake) as call:
                result = engine.research("Find documentary source leads")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["model"], "gpt-6.2-sol")
        self.assertEqual(call.call_count, 1)

    def test_nonstandard_model_override_requires_separate_approval(self):
        with mock.patch.dict(os.environ, {
            "OPENAI_RESEARCH_MODEL": "gpt-6.1-terra",
            "OPENAI_DEEP_MODEL_APPROVED": "false",
        }, clear=False):
            engine = research.OpenAIResearchEngine(api_key="sk-test")
            with mock.patch.object(research, "urlopen") as call:
                result = engine.research("Find documentary source leads")
        self.assertEqual(result["status"], "blocked_deep_model_approval_required")
        call.assert_not_called()

    def test_search_payload_uses_responses_web_search_and_standard_model(self):
        engine = research.OpenAIResearchEngine(api_key="sk-test")
        fake = _FakeResponse(_response_payload())
        with mock.patch.object(research, "urlopen", return_value=fake) as call:
            result = engine.research("Find official SEC filings", depth="standard")
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["model"], "gpt-6-luna")
        self.assertEqual(result["search_call_count"], 1)
        self.assertEqual(len(result["sources"]), 1)
        self.assertEqual(result["data"]["resources"][0]["title"], "SEC filing")
        request = call.call_args.args[0]
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["tools"][0]["type"], "web_search")
        self.assertEqual(payload["tool_choice"], "required")
        self.assertIn("web_search_call.action.sources", payload["include"])
        self.assertFalse(payload["store"])
        self.assertEqual(payload["max_tool_calls"], 2)
        self.assertEqual(payload["tools"][0]["search_context_size"], "low")

    def test_cached_research_is_reused_without_an_api_request(self):
        engine = research.OpenAIResearchEngine(api_key="sk-test")
        with mock.patch.object(research, "urlopen", return_value=_FakeResponse(_response_payload())) as first_call:
            first = engine.research("Find official SEC filings for cache test")
        self.assertFalse(first["cache_hit"])
        self.assertTrue(os.path.isfile(self.cache_file))
        cached_engine = research.OpenAIResearchEngine(api_key="")
        with mock.patch.dict(os.environ, {
            "OPENAI_RESEARCH_ENABLED": "false",
            "OPENAI_PAID_SEARCH_APPROVED": "false",
        }, clear=False):
            with mock.patch.object(research, "urlopen") as cached_call:
                second = cached_engine.research("Find official SEC filings for cache test")
        self.assertEqual(second["status"], "completed")
        self.assertTrue(second["cache_hit"])
        self.assertEqual(second["estimated_cost_usd"], 0.0)
        cached_call.assert_not_called()
        self.assertEqual(first_call.call_count, 1)

    def test_deep_research_routes_to_astra_with_high_reasoning(self):
        engine = research.OpenAIResearchEngine(api_key="sk-test")
        with mock.patch.object(research, "urlopen", return_value=_FakeResponse(_response_payload())) as call:
            result = engine.research("Investigate a complex corporate collapse", depth="deep")
        self.assertEqual(result["model"], "gpt-6.3-astra")
        payload = json.loads(call.call_args.args[0].data.decode("utf-8"))
        self.assertEqual(payload["reasoning"]["effort"], "high")
        self.assertEqual(payload["tools"][0]["search_context_size"], "high")

    def test_per_process_call_budget_blocks_next_request(self):
        engine = research.OpenAIResearchEngine(api_key="sk-test", max_calls=1)
        with mock.patch.object(research, "urlopen", return_value=_FakeResponse(_response_payload())) as call:
            first = engine.research("First search")
            second = engine.research("Second search")
        self.assertEqual(first["status"], "completed")
        self.assertEqual(second["status"], "blocked_call_budget")
        self.assertEqual(call.call_count, 1)

    def test_incomplete_responses_api_payload_is_not_marked_completed(self):
        payload = _response_payload()
        payload["status"] = "incomplete"
        engine = research.OpenAIResearchEngine(api_key="sk-test")
        with mock.patch.object(research, "urlopen", return_value=_FakeResponse(payload)):
            result = engine.research("Find official SEC filings")
        self.assertEqual(result["status"], "incomplete_response")
        self.assertEqual(result["sources"], [])

    def test_research_sources_fails_closed_when_model_does_not_return_json(self):
        payload = _response_payload(response_text="Here are some useful sources, but this is not the requested JSON.")
        engine = research.OpenAIResearchEngine(api_key="sk-test")
        with mock.patch.object(research, "urlopen", return_value=_FakeResponse(payload)):
            result = engine.research_sources({"01_research": ["official filings"]})
        self.assertEqual(result["status"], "blocked_invalid_json")
        self.assertEqual(result["resources"], [])
        self.assertEqual(result["estimated_cost_usd"] > 0, True)

    def test_sources_reject_model_invented_urls(self):
        payload = _response_payload(response_text=json.dumps({
            "resources": [
                {
                    "area": "01_research",
                    "query": "SEC filings",
                    "title": "SEC filing",
                    "url": "https://www.sec.gov/Archives/edgar/data/123/filing.htm",
                    "summary": "Real source",
                },
                {
                    "area": "01_research",
                    "query": "SEC filings",
                    "title": "Invented source",
                    "url": "https://invented.example.invalid/fake",
                    "summary": "Must be dropped",
                },
            ],
            "coverage_gaps": [],
            "important_disagreements": [],
        }))
        engine = research.OpenAIResearchEngine(api_key="sk-test")
        with mock.patch.object(research, "urlopen", return_value=_FakeResponse(payload)):
            result = engine.research_sources({"01_research": ["SEC filings"]})
        self.assertEqual(result["status"], "completed")
        self.assertEqual(len(result["resources"]), 1)
        self.assertTrue(result["resources"][0]["url"].startswith("https://www.sec.gov/"))
        self.assertEqual(result["resources"][0]["verification_status"], "unverified_lead")

    def test_standard_model_cost_estimate_includes_search_call(self):
        estimate = research._estimated_cost(
            "gpt-6-luna",
            {"input_tokens": 1_000_000, "output_tokens": 1_000_000},
            100,
        )
        self.assertEqual(estimate, 1.6)

    def test_source_url_validator_rejects_non_https_and_credentials(self):
        self.assertIsNone(research.canonical_public_url("http://example.com/source"))
        self.assertIsNone(research.canonical_public_url("https://user:pass@example.com/source"))
        self.assertEqual(
            research.url_key("https://www.sec.gov/path/?ref=1#fragment"),
            "sec.gov/path",
        )


if __name__ == "__main__":
    unittest.main()
