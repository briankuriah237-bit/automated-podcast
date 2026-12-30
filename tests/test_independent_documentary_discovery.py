from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.autonomous_documentary_orchestrator import (
    create_project_research_plan,
    discover_project_sources,
    discover_visual_asset_sources,
)
from tools.openai_research_engine import OpenAIResearchEngine
from tools.openai_studio_brain import OpenAIStudioBrain
from tools.production_handoff import OPTIONAL


class FakeResearchEngine:
    def __init__(self):
        self.calls = []

    def research_sources(self, queries_by_area, **kwargs):
        self.calls.append((queries_by_area, kwargs))
        is_visual = "visual_image_and_footage_candidates" in queries_by_area
        url = (
            "https://www.loc.gov/resource/example-photo/"
            if is_visual else "https://www.sec.gov/Archives/edgar/data/123/filing.htm"
        )
        return {
            "status": "completed",
            "model": "gpt-6.2-sol",
            "resources": [{
                "area": "visual_image_and_footage_candidates" if is_visual else "project_primary_and_independent_sources",
                "query": "archive image" if is_visual else "official records",
                "title": "Candidate source page",
                "url": url,
                "summary": "A potentially useful source page.",
                "published": None,
                "why_relevant": "Matches one of the search queries.",
            }],
            "relevant_user_references": [
                {
                    "url": "https://user.example/useful-reference",
                    "relevance_score": 0.91,
                    "reason": "It directly supports the documentary subject.",
                }
            ],
            "search_call_count": 1,
            "estimated_cost_usd": 0.012,
            "usage": {},
            "coverage_gaps": [],
            "important_disagreements": [],
        }


class FakeHTTPResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


class IndependentDocumentaryDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()


    def test_resource_library_is_assessed_before_independent_gap_search(self):
        class FakeBrain:
            def __init__(self):
                self.context = None
                self.images = None

            def call_json(self, role, task, context, **kwargs):
                self.context = context
                self.images = kwargs.get("image_data_urls")
                return type("Result", (), {
                    "status": "completed",
                    "data": {
                        "research_queries": ["subject official records"],
                        "resource_research_queries": ["subject missing counter-evidence"],
                        "resource_assessment": {
                            "useful_resources": [{
                                "resource_id": "r2:valuable",
                                "relevance_score": 0.92,
                                "added_value": "Contains original documents.",
                                "recommended_use": "Develop research questions.",
                                "independent_verification_needed": True,
                            }],
                            "ignored_resources": [{"resource_id": "r2:irrelevant", "reason": "Unrelated."}],
                            "coverage_gaps": ["Independent counter-evidence"],
                            "independent_research_required": True,
                        },
                    },
                    "error": None,
                    "usage": {"model": "gpt-6.2-sol"},
                })()

        brain = FakeBrain()
        image = "data:image/jpeg;base64,anBlZy1kYXRh"
        library = {
            "status": "completed",
            "context": [
                {"resource_id": "r2:valuable", "media_type": "pdf", "text_excerpt": "Relevant filing excerpt."},
                {"resource_id": "r2:irrelevant", "media_type": "image"},
            ],
            "image_data_urls": [image],
        }
        plan = create_project_research_plan(
            {"title": "A US corporate investigation"},
            brain,
            resource_library=library,
        )
        self.assertEqual(plan["resource_assessment"]["useful_resources"][0]["resource_id"], "r2:valuable")
        self.assertEqual(brain.images, [image])
        self.assertEqual(len(brain.context["user_resource_library"]), 2)
        engine = FakeResearchEngine()
        with patch("tools.source_verification.validate_public_url", side_effect=lambda value: value):
            discovery = discover_project_sources(
                plan,
                [],
                research_engine=engine,
            )
        searched_queries = engine.calls[0][0]["project_primary_and_independent_sources"]
        self.assertIn("subject missing counter-evidence", searched_queries)
        self.assertTrue(discovery["independent_research_performed"])
        self.assertTrue(plan["resource_assessment"]["independent_research_required"])


    def test_project_runs_independent_search_even_with_cached_sources(self):
        engine = FakeResearchEngine()
        cached = [
            {"url": f"https://cached{i}.example/source", "title": f"Cached {i}"}
            for i in range(4)
        ]
        with patch("tools.source_verification.validate_public_url", side_effect=lambda value: value):
            result = discover_project_sources(
                {"topic": "A US corporate investigation", "research_queries": ["official filings"]},
                [],
                cached_discovery=cached,
                research_engine=engine,
            )

        self.assertEqual(len(engine.calls), 1)
        self.assertTrue(result["independent_research_performed"])
        self.assertEqual(result["search_result_count"], 1)
        self.assertGreaterEqual(result["cached_supplement_count"], 4)
        self.assertIn(
            "https://www.sec.gov/Archives/edgar/data/123/filing.htm",
            result["urls"],
        )

    def test_only_relevance_approved_user_references_are_added(self):
        engine = FakeResearchEngine()
        supplied = [
            "https://user.example/useful-reference",
            "https://user.example/unrelated",
        ]
        with patch("tools.source_verification.validate_public_url", side_effect=lambda value: value):
            result = discover_project_sources(
                {"topic": "A US corporate investigation", "research_queries": ["official filings"]},
                supplied,
                research_engine=engine,
            )

        self.assertEqual(engine.calls[0][1]["reference_urls"], supplied)
        self.assertIn("https://user.example/useful-reference", result["urls"])
        self.assertNotIn("https://user.example/unrelated", result["urls"])
        self.assertEqual(result["relevant_user_reference_count"], 1)

    def test_visual_discovery_keeps_rights_unverified(self):
        engine = FakeResearchEngine()
        with patch("tools.source_verification.validate_public_url", side_effect=lambda value: value):
            result = discover_visual_asset_sources(
                "A US historical investigation",
                {"scenes": []},
                ["https://user.example/useful-reference"],
                engine,
            )

        self.assertEqual(len(engine.calls), 1)
        self.assertGreaterEqual(result["candidate_count"], 1)
        candidate = result["candidates"][0]
        self.assertEqual(candidate["rights_status"], "not_verified_requires_item_level_review")
        self.assertEqual(candidate["commercial_youtube_use"], "not_established")
        self.assertIn("https://www.loc.gov/resource/example-photo/", candidate["source_page_url"])
        self.assertEqual(
            result["relevant_user_supplied_visual_references"][0]["source_page_url"],
            "https://user.example/useful-reference",
        )
        self.assertIn("visual_asset_discovery.json", OPTIONAL)

    def test_research_engine_assesses_optional_references_and_includes_standing_instructions(self):
        useful = "https://user.example/useful-reference"
        unrelated = "https://user.example/unrelated"
        source = "https://www.sec.gov/Archives/edgar/data/123/filing.htm"
        response_text = json.dumps({
            "resources": [{
                "area": "research",
                "query": "official filings",
                "title": "SEC filing",
                "url": source,
                "summary": "An official filing.",
                "published": None,
                "why_relevant": "Primary record.",
            }],
            "relevant_user_references": [
                {"url": useful, "relevant": True, "relevance_score": 0.9, "reason": "Directly related."},
                {"url": unrelated, "relevant": False, "relevance_score": 0.99, "reason": "Unrelated."},
            ],
            "coverage_gaps": [],
            "important_disagreements": [],
        })
        payload = {
            "id": "response_test",
            "status": "completed",
            "output": [
                {
                    "type": "web_search_call",
                    "action": {
                        "type": "search",
                        "sources": [{"url": source, "title": "SEC filing"}],
                    },
                },
                {
                    "type": "message",
                    "content": [{
                        "type": "output_text",
                        "text": response_text,
                        "annotations": [],
                    }],
                },
            ],
            "usage": {"input_tokens": 1200, "output_tokens": 650},
        }
        instruction_file = self.root / "instructions.md"
        instruction_file.write_text("Always investigate counter-evidence independently.", encoding="utf-8")
        cache_file = self.root / "research-cache.json"
        with patch.dict(os.environ, {
            "OPENAI_STUDIO_INSTRUCTIONS_PATH": str(instruction_file),
            "OPENAI_RESEARCH_ENABLED": "true",
            "OPENAI_PAID_SEARCH_APPROVED": "true",
            "OPENAI_RESEARCH_MODEL": "gpt-6.2-sol",
            "OPENAI_MAX_SEARCH_TOOL_CALLS": "1",
            "OPENAI_MAX_REQUEST_BUDGET_USD": "0.09",
            "OPENAI_RESEARCH_BUDGET_USD": "0.15",
            "OPENAI_RESEARCH_CACHE_PATH": str(cache_file),
        }, clear=False):
            engine = OpenAIResearchEngine(api_key="test")
            with patch("tools.openai_research_engine.urlopen", return_value=FakeHTTPResponse(payload)) as send:
                result = engine.research_sources(
                    {"research": ["official filings"]},
                    reference_urls=[useful, unrelated],
                )

        self.assertEqual(result["status"], "completed")
        self.assertEqual([item["url"] for item in result["relevant_user_references"]], [useful])
        request_body = json.loads(send.call_args.args[0].data.decode("utf-8"))
        self.assertIn("Always investigate counter-evidence independently.", request_body["instructions"])
        self.assertIn("independently", request_body["instructions"].lower())

    def test_openai_reasoning_roles_receive_standing_instructions(self):
        instruction_file = self.root / "instructions.md"
        instruction_file.write_text("Use plain-language standing operator directives.", encoding="utf-8")
        cache_file = self.root / "brain-cache.json"
        response = {
            "id": "brain_response",
            "status": "completed",
            "output": [{
                "type": "message",
                "content": [{
                    "type": "output_text",
                    "text": json.dumps({"decision": "ok"}),
                    "annotations": [],
                }],
            }],
            "usage": {"input_tokens": 1500, "output_tokens": 30},
        }
        with patch.dict(os.environ, {
            "OPENAI_STUDIO_INSTRUCTIONS_PATH": str(instruction_file),
            "OPENAI_STUDIO_BRAIN_ENABLED": "true",
            "OPENAI_STUDIO_BRAIN_MODEL": "gpt-6.2-sol",
            "OPENAI_STUDIO_BRAIN_CACHE_PATH": str(cache_file),
            "OPENAI_STUDIO_BRAIN_REQUEST_BUDGET_USD": "0.09",
            "OPENAI_STUDIO_BRAIN_BUDGET_USD": "0.15",
        }, clear=False):
            brain = OpenAIStudioBrain(api_key="test")
            with patch("tools.openai_studio_brain.urlopen", return_value=FakeHTTPResponse(response)) as send:
                result = brain.call_json("story_editor", "Assess the opening.", {"script": "Test."})
        self.assertEqual(result.status, "completed")
        request_body = json.loads(send.call_args.args[0].data.decode("utf-8"))
        self.assertIn("Use plain-language standing operator directives.", request_body["instructions"])


if __name__ == "__main__":
    unittest.main()
