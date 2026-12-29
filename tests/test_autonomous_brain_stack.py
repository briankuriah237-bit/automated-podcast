import json
import os
import tempfile
import unittest
import zipfile
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.source_verification import (
    SourceFetchError, _ArticleParser, _normalise_date, fetch_source,
    validate_public_url, verify_claims_with_brain,
)
from tools.documentary_output_qc import (
    _timestamp, _parse_interval_events, inspect_subtitles, inspect_rights_ledger, inspect_media,
    run_documentary_qc,
)
from tools.autonomous_documentary_orchestrator import (
    safe_project_path, create_improvement_plan, run_project,
    create_project_research_plan, draft_project_artifacts, generate_missing_production_plans,
    _split_text, _merge_stage_reviews, _copy_handoff_artifact,
)
from tools.guarded_self_improvement import validate_patch, load_context, _read_recent_history, _compact_text_items, _compact_stage_assessments, patch_path_allowed
from tools.production_handoff import build_handoff
from tools.autonomous_topic_scout import score_candidate, _normalise_topic

class FakeResponse:
    def __init__(self, body, content_type="text/html; charset=utf-8", url="https://example.com/story"):
        self.body = body
        self.status = 200
        self._url = url
        self.headers = Message()
        self.headers["Content-Type"] = content_type
        self.headers["Content-Length"] = str(len(body))
    def __enter__(self): return self
    def __exit__(self, *args): return False
    def read(self, size=-1): return self.body[:size] if size >= 0 else self.body
    def geturl(self): return self._url

class FakeBrain:
    def __init__(self, data=None, status="completed", error=None):
        self.data, self.status, self.error = data or {}, status, error
    def call_json(self, *args, **kwargs):
        return SimpleNamespace(enabled=True, status=self.status, data=self.data,
                               error=self.error, usage={"input_tokens": 10, "output_tokens": 5})

class SourceTests(unittest.TestCase):
    def test_local_or_private_urls_rejected(self):
        for url in ("http://127.0.0.1/", "file:///etc/passwd", "https://user:pass@example.com/"):
            with self.assertRaises(SourceFetchError):
                validate_public_url(url)

    def test_dns_private_ip_rejected(self):
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("10.0.0.5", 443))]):
            with self.assertRaises(SourceFetchError):
                validate_public_url("https://internal.example/")

    def test_public_url_normalized(self):
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]):
            self.assertEqual(validate_public_url("HTTPS://Example.com/path#part"), "https://example.com/path")

    def test_html_parser_extracts_visible_text_not_scripts_or_nav(self):
        parser = _ArticleParser()
        parser.feed("<title>Report</title><meta name='author' content='Agency'><nav>menu</nav><main><p>Factual text.</p></main><script>ignore me</script>")
        self.assertEqual(" ".join(parser.title_parts), "Report")
        self.assertIn("Factual text.", parser.text_parts)
        self.assertNotIn("menu", parser.text_parts)
        self.assertNotIn("ignore me", parser.text_parts)

    def test_fetch_source_extracts_metadata_and_marks_unverified(self):
        body = b"<html><head><title>Official report</title><meta name='author' content='Agency'><meta name='date' content='2025-01-02'></head><body><main><p>Original public record.</p></main></body></html>"
        fake = FakeResponse(body)
        with patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]), \
             patch("urllib.request.build_opener", return_value=SimpleNamespace(open=lambda *a, **k: fake)):
            source = fetch_source("https://example.com/report")
        self.assertEqual(source["title"], "Official report")
        self.assertEqual(source["author"], "Agency")
        self.assertEqual(source["publication_date"][:10], "2025-01-02")
        self.assertEqual(source["retrieval_status"], "retrieved_not_fact_verified")
        self.assertEqual(len(source["content_sha256"]), 64)

    def test_claim_verifier_discards_invented_source_references(self):
        brain = FakeBrain({"claim_reviews": [{
            "claim_id": "c1", "verdict": "supported", "confidence": 0.9,
            "evidence": [
                {"source_id": "src1", "exact_excerpt": "The filing was made in 2022."},
                {"source_id": "fake", "exact_excerpt": "Invented source."},
            ]}], "unresolved_questions": []})
        result = verify_claims_with_brain(
            [{"claim_id": "c1", "text": "The filing was made in 2022."}],
            [{"source_id": "src1", "text": "The filing was made in 2022."}], brain
        )
        self.assertEqual(result["status"], "needs_revision")
        self.assertEqual(result["invalid_model_source_ids"], ["fake"])
        self.assertEqual(len(result["claim_reviews"][0]["evidence"]), 1)

    def test_high_risk_claim_requires_primary_source_and_two_hosts(self):
        sources = [
            {"source_id": "primary", "canonical_url": "https://sec.gov/filing",
             "publisher_host": "sec.gov", "source_type_hint": "primary_or_official_candidate",
             "text": "The regulator filing states the company was accused of fraud."},
            {"source_id": "news_a", "canonical_url": "https://news-a.example/story",
             "publisher_host": "news-a.example", "source_type_hint": "secondary_or_unknown",
             "text": "An investigation reported that the company was accused of fraud."},
            {"source_id": "news_b", "canonical_url": "https://news-b.example/story",
             "publisher_host": "news-b.example", "source_type_hint": "secondary_or_unknown",
             "text": "A separate report says the company was accused of fraud."},
        ]
        brain = FakeBrain({"claim_reviews": [{
            "claim_id": "c-high", "verdict": "supported", "confidence": 0.92,
            "evidence": [
                {"source_id": "primary", "exact_excerpt": "The regulator filing states the company was accused of fraud."},
                {"source_id": "news_a", "exact_excerpt": "An investigation reported that the company was accused of fraud."},
                {"source_id": "news_b", "exact_excerpt": "A separate report says the company was accused of fraud."},
            ]}]})
        result = verify_claims_with_brain(
            [{"claim_id": "c-high", "text": "The company was accused of fraud.",
              "risk_level": "high", "source_ids": ["primary", "news_a", "news_b"]}],
            sources, brain,
        )
        self.assertEqual(result["status"], "reviewed_with_support")
        self.assertEqual(result["claim_reviews"][0]["corroboration_status"], "primary_and_independent")
        self.assertEqual(result["claim_reviews"][0]["primary_or_official_candidate_count"], 1)
        self.assertEqual(result["claim_reviews"][0]["publisher_count"], 3)

    def test_high_risk_claim_is_blocked_without_primary_and_independent_sources(self):
        sources = [
            {"source_id": "a", "publisher_host": "news-a.example",
             "source_type_hint": "secondary_or_unknown", "text": "The firm was accused of fraud."},
            {"source_id": "b", "publisher_host": "news-b.example",
             "source_type_hint": "secondary_or_unknown", "text": "The firm was accused of fraud."},
        ]
        brain = FakeBrain({"claim_reviews": [{
            "claim_id": "c-high", "verdict": "supported", "confidence": 0.99,
            "evidence": [
                {"source_id": "a", "exact_excerpt": "The firm was accused of fraud."},
                {"source_id": "b", "exact_excerpt": "The firm was accused of fraud."},
            ]}]})
        result = verify_claims_with_brain(
            [{"claim_id": "c-high", "text": "The firm was accused of fraud.",
              "risk_level": "critical", "source_ids": ["a", "b"]}],
            sources, brain,
        )
        self.assertEqual(result["status"], "needs_revision")
        self.assertEqual(result["claim_reviews"][0]["verdict"], "insufficient")

    def test_claim_verifier_rejects_invented_exact_quote_from_valid_source(self):
        brain = FakeBrain({"claim_reviews": [{
            "claim_id": "c1", "verdict": "supported", "confidence": 0.95,
            "evidence": [{
                "source_id": "src1", "stance": "supports",
                "exact_excerpt": "The company secretly transferred billions on Friday.",
                "locator": "page 2", "rationale": "Allegedly supports the claim."
            }]
        }]})
        result = verify_claims_with_brain(
            [{"claim_id": "c1", "text": "The company transferred funds."}],
            [{"source_id": "src1", "text": "The annual report was published on Friday."}],
            brain
        )
        self.assertEqual(result["status"], "needs_revision")
        self.assertEqual(result["claim_reviews"][0]["verdict"], "insufficient")
        self.assertEqual(result["invalid_model_excerpts"][0]["reason"],
                         "excerpt_not_found_in_retrieved_source")

    def test_three_model_fact_check_requires_independent_qwen_agreement(self):
        class EnsembleBrain(FakeBrain):
            supports_independent_review = True
            def call_json(self, role, task, context, **kwargs):
                if role == "fact_checker":
                    data = {"claim_reviews": [{
                        "claim_id": "c-consensus", "verdict": "supported", "confidence": 0.92,
                        "evidence": [
                            {"source_id": "primary", "exact_excerpt": "The filing records the agreement in 2022."},
                            {"source_id": "news", "exact_excerpt": "The company disclosed the agreement in its 2022 filing."},
                        ],
                        "chronology_notes": [], "missing_evidence": [],
                    }]}
                else:
                    data = {"independent_reviews": [{
                        "claim_id": "c-consensus", "verdict": "supported", "confidence": 0.84,
                        "disagreement_reason": "The excerpts support the date and event.",
                        "issues": [],
                    }]}
                return SimpleNamespace(enabled=True, status="completed", data=data, error=None,
                                       usage={"prompt_tokens": 100, "completion_tokens": 50})
        sources = [
            {"source_id": "primary", "publisher_host": "sec.gov",
             "source_type_hint": "primary_or_official_candidate",
             "text": "The filing records the agreement in 2022."},
            {"source_id": "news", "publisher_host": "example-news.com",
             "source_type_hint": "secondary_or_unknown",
             "text": "The company disclosed the agreement in its 2022 filing."},
        ]
        result = verify_claims_with_brain(
            [{"claim_id": "c-consensus", "text": "The company disclosed the agreement in 2022.",
              "source_ids": ["primary", "news"]}],
            sources, EnsembleBrain(),
        )
        review = result["claim_reviews"][0]
        self.assertEqual(result["status"], "reviewed_with_support")
        self.assertEqual(review["verdict"], "supported")
        self.assertEqual(review["model_consensus"], "agreement")
        self.assertEqual(review["second_model_verdict"], "supported")
        self.assertAlmostEqual(review["confidence"], 0.84)
        self.assertEqual(result["models_in_verification"], ["deepseek7", "qwen7"])

    def test_three_model_fact_check_downgrades_model_disagreement(self):
        class EnsembleBrain(FakeBrain):
            supports_independent_review = True
            def call_json(self, role, task, context, **kwargs):
                if role == "fact_checker":
                    data = {"claim_reviews": [{
                        "claim_id": "c-conflict", "verdict": "supported", "confidence": 0.95,
                        "evidence": [
                            {"source_id": "primary", "exact_excerpt": "The filing records the agreement in 2022."},
                            {"source_id": "news", "exact_excerpt": "The company disclosed the agreement in its 2022 filing."},
                        ],
                    }]}
                else:
                    data = {"independent_reviews": [{
                        "claim_id": "c-conflict", "verdict": "contradicted", "confidence": 0.7,
                        "disagreement_reason": "The cited documents refer to a different event.",
                        "issues": ["Potential event mismatch."],
                    }]}
                return SimpleNamespace(enabled=True, status="completed", data=data, error=None, usage=None)
        sources = [
            {"source_id": "primary", "publisher_host": "sec.gov",
             "source_type_hint": "primary_or_official_candidate",
             "text": "The filing records the agreement in 2022."},
            {"source_id": "news", "publisher_host": "example-news.com",
             "source_type_hint": "secondary_or_unknown",
             "text": "The company disclosed the agreement in its 2022 filing."},
        ]
        result = verify_claims_with_brain(
            [{"claim_id": "c-conflict", "text": "The company disclosed the agreement in 2022.",
              "source_ids": ["primary", "news"]}],
            sources, EnsembleBrain(),
        )
        review = result["claim_reviews"][0]
        self.assertEqual(result["status"], "needs_revision")
        self.assertEqual(review["verdict"], "mixed")
        self.assertEqual(review["model_consensus"], "verdict_conflict")
        self.assertIn("Independent model review disagreed", " ".join(review["missing_evidence"]))

    def test_three_model_fact_check_blocks_claim_when_second_model_unavailable(self):
        class EnsembleBrain(FakeBrain):
            supports_independent_review = True
            def call_json(self, role, task, context, **kwargs):
                if role == "fact_checker":
                    return SimpleNamespace(enabled=True, status="completed", data={"claim_reviews": [{
                        "claim_id": "c-down", "verdict": "supported", "confidence": 0.9,
                        "evidence": [
                            {"source_id": "primary", "exact_excerpt": "The filing records the agreement in 2022."},
                            {"source_id": "news", "exact_excerpt": "The company disclosed the agreement in its 2022 filing."},
                        ],
                    }]}, error=None, usage=None)
                return SimpleNamespace(enabled=False, status="local_model_unavailable", data=None,
                                       error="model download unavailable", usage=None)
        sources = [
            {"source_id": "primary", "publisher_host": "sec.gov",
             "source_type_hint": "primary_or_official_candidate",
             "text": "The filing records the agreement in 2022."},
            {"source_id": "news", "publisher_host": "example-news.com",
             "source_type_hint": "secondary_or_unknown",
             "text": "The company disclosed the agreement in its 2022 filing."},
        ]
        result = verify_claims_with_brain(
            [{"claim_id": "c-down", "text": "The company disclosed the agreement in 2022.",
              "source_ids": ["primary", "news"]}],
            sources, EnsembleBrain(),
        )
        self.assertEqual(result["status"], "needs_revision")
        self.assertEqual(result["claim_reviews"][0]["verdict"], "insufficient")
        self.assertEqual(result["claim_reviews"][0]["model_consensus"], "second_opinion_unavailable")
        self.assertEqual(len(result["independent_second_opinion_failures"]), 1)

    def test_brain_unavailable_never_marks_claims_supported(self):
        result = verify_claims_with_brain(
            [{"claim_id": "c1", "text": "A statement."}],
            [{"source_id": "s1", "text": "Evidence."}],
            FakeBrain(status="disabled_no_api_key", error="No API key")
        )
        self.assertEqual(result["status"], "ai_verification_unavailable")
        self.assertFalse(result["claim_reviews"])

    def test_iso_date_parser(self):
        self.assertEqual(_normalise_date("2025-01-02")[:10], "2025-01-02")
        self.assertIsNone(_normalise_date("not a date"))

class OutputQCTests(unittest.TestCase):
    def test_ffmpeg_freeze_and_silence_intervals_pair_separate_log_lines(self):
        logs = (
            "[silencedetect] silence_start: 2.000\\n"
            "[silencedetect] silence_end: 11.500 | silence_duration: 9.500\\n"
            "[freezedetect] freeze_start: 20.000\\n"
            "[freezedetect] freeze_end: 26.000 | freeze_duration: 6.000"
        )
        silence = _parse_interval_events(logs, "silence_start", "silence_end", "silence_duration", fallback_end=60)
        freeze = _parse_interval_events(logs, "freeze_start", "freeze_end", "freeze_duration", fallback_end=60)
        self.assertEqual(silence[0]["silence_duration"], 9.5)
        self.assertEqual(freeze[0]["freeze_duration"], 6.0)
        self.assertTrue(silence[0]["interval_closed"])
        self.assertTrue(freeze[0]["interval_closed"])

    def test_subtitle_timestamp_parser(self):
        self.assertEqual(_timestamp("00:01:02,500"), 62.5)
        self.assertIsNone(_timestamp("bad"))

    def test_subtitle_overlaps_are_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "captions.srt"
            path.write_text("1\n00:00:01,000 --> 00:00:03,000\nFirst\n\n2\n00:00:02,500 --> 00:00:04,000\nSecond\n")
            result = inspect_subtitles([path], 10)
        self.assertEqual(result["error_count"], 1)
        self.assertEqual(result["status"], "needs_attention")

    def test_subtitle_reading_speed_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "captions.srt"
            path.write_text("1\n00:00:01,000 --> 00:00:01,500\n" + ("Very long subtitle " * 8) + "\n")
            result = inspect_subtitles([path], 10)
        self.assertTrue(any("Fast subtitle" in item for item in result["warnings"]))

    def test_rights_ledger_passes_only_complete_cleared_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rights.csv"
            path.write_text("source_url,creator,license,rights_status\nhttps://archives.gov/a,US Archives,Public Domain,cleared\n")
            result = inspect_rights_ledger(path)
        self.assertEqual(result["status"], "cleared")

    def test_unknown_asset_rights_are_blocked(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rights.csv"
            path.write_text("source_url,creator,license,rights_status\nhttps://example.com/a,unknown,,unknown\n")
            result = inspect_rights_ledger(path)
        self.assertEqual(result["status"], "blocked")

    def test_missing_media_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = inspect_media(Path(tmp) / "missing.mp4", run_deep_analysis=False)
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["findings"][0]["code"], "media_missing")

    def test_release_qc_blocks_missing_subtitles_rights_and_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            rights = Path(tmp) / "rights.csv"
            rights.write_text("source_url,creator,license,rights_status\n")
            with patch("tools.documentary_output_qc.inspect_media", return_value={"status": "pass", "duration_seconds": 1000, "findings": []}):
                report = run_documentary_qc(
                    Path(tmp) / "video.mp4", subtitle_paths=[], rights_ledger=rights,
                    source_verification_path=None, require_subtitles=True, deep_analysis=False
                )
        codes = {item["code"] for item in report["findings"]}
        self.assertEqual(report["status"], "blocked")
        self.assertFalse(report["publishable"])
        self.assertTrue({"subtitles_missing", "asset_rights_not_cleared", "factual_evidence_not_cleared"} <= codes)

class AutonomousTopicScoutTests(unittest.TestCase):
    def setUp(self):
        self.discovered = [
            {"url": "https://www.sec.gov/Archives/edgar/data/1", "host": "www.sec.gov",
             "source_type_hint": "primary_or_official_candidate", "title": "Official filing", "snippet": "Filing details"},
            {"url": "https://www.reuters.com/example/story", "host": "www.reuters.com",
             "source_type_hint": "secondary_or_unknown", "title": "Independent report", "snippet": "Reporting details"},
            {"url": "https://www.nytimes.com/example/story", "host": "www.nytimes.com",
             "source_type_hint": "secondary_or_unknown", "title": "Historical analysis", "snippet": "Analysis details"},
            {"url": "https://www.wsj.com/example/story", "host": "www.wsj.com",
             "source_type_hint": "secondary_or_unknown", "title": "Business report", "snippet": "Business details"},
        ]
        self.candidate = {
            "working_title": "The Hidden Decisions Behind an American Business Collapse",
            "topic": "The rise and fall of a major American industrial company",
            "central_question": "Which documented decisions led to the company's collapse?",
            "defensible_angle": "Trace the decisions against the original regulatory and court records.",
            "time_period": "1990 to 2010",
            "known_people_or_entities": ["Example Company"],
            "source_urls": [item["url"] for item in self.discovered],
            "scores": {
                "originality": 85, "audience_demand": 80,
                "evidence_feasibility": 90, "visual_feasibility": 75,
                "differentiation": 80,
            },
        }

    def _score(self, candidate, discovered=None, previous=None):
        with patch("tools.autonomous_topic_scout.validate_public_url", side_effect=lambda value: value):
            return score_candidate(candidate, discovered or self.discovered, previous or [])

    def test_topic_candidate_passes_only_with_multiple_discovered_sources_and_official_record(self):
        candidate, reason = self._score(self.candidate)
        self.assertIsNotNone(candidate, reason)
        self.assertGreaterEqual(candidate["overall_score"], 70)
        self.assertIn("www.sec.gov", candidate["official_source_hosts"])
        self.assertEqual(len(candidate["source_urls"]), 4)
        self.assertEqual(candidate["status"], "candidate_requires_project_source_verification")

    def test_topic_candidate_rejects_model_invented_or_unknown_source_urls(self):
        data = dict(self.candidate)
        data["source_urls"] = self.candidate["source_urls"][:3] + ["https://invented.example/fake"]
        candidate, reason = self._score(data)
        self.assertIsNone(candidate)
        self.assertIn("four discovered URLs", reason)

    def test_topic_candidate_rejects_four_urls_concentrated_on_only_two_hosts(self):
        two_host_results = [
            {"url": "https://www.sec.gov/a", "host": "www.sec.gov",
             "source_type_hint": "primary_or_official_candidate", "title": "SEC record", "snippet": "Record A"},
            {"url": "https://www.sec.gov/b", "host": "www.sec.gov",
             "source_type_hint": "primary_or_official_candidate", "title": "SEC filing", "snippet": "Record B"},
            {"url": "https://www.reuters.com/a", "host": "www.reuters.com",
             "source_type_hint": "secondary_or_unknown", "title": "Report A", "snippet": "Report A"},
            {"url": "https://www.reuters.com/b", "host": "www.reuters.com",
             "source_type_hint": "secondary_or_unknown", "title": "Report B", "snippet": "Report B"},
        ]
        data = dict(self.candidate, source_urls=[item["url"] for item in two_host_results])
        candidate, reason = self._score(data, discovered=two_host_results)
        self.assertIsNone(candidate)
        self.assertIn("three different hosts", reason)

    def test_topic_candidate_rejects_missing_official_primary_source(self):
        secondary = [dict(item, source_type_hint="secondary_or_unknown") for item in self.discovered]
        candidate, reason = self._score(self.candidate, discovered=secondary)
        self.assertIsNone(candidate)
        self.assertIn("official/primary-source", reason)

    def test_topic_candidate_rejects_duplicate_previous_topic(self):
        candidate, reason = self._score(
            self.candidate,
            previous=[{"topic": "THE RISE AND FALL OF A MAJOR AMERICAN INDUSTRIAL COMPANY"}],
        )
        self.assertIsNone(candidate)
        self.assertIn("duplicates", reason)

    def test_topic_candidate_rejects_low_evidence_feasibility_even_with_high_demand(self):
        data = dict(self.candidate)
        data["scores"] = dict(self.candidate["scores"], evidence_feasibility=45, audience_demand=100)
        candidate, reason = self._score(data)
        self.assertIsNone(candidate)
        self.assertIn("quality threshold", reason)

    def test_topic_normalization_ignores_punctuation_and_case(self):
        self.assertEqual(
            _normalise_topic("Rise & Fall: Example Company!"),
            _normalise_topic("rise fall example company"),
        )


class OrchestrationAndSelfImprovementTests(unittest.TestCase):
    def test_existing_script_gets_missing_outline_visual_and_audio_plans(self):
        class PlanBrain:
            def call_json(self, role, task, context, **kwargs):
                if role == "story_editor":
                    data = {"sections": [{"section_id": "s1", "title": "Opening", "purpose": "Set the case",
                                          "narrative_turn": "Introduce the central question", "source_ids": []}]}
                elif role == "visual_director":
                    data = {"scenes": [{"scene_id": "v1", "shot_description": "Verified document close-up"}]}
                elif role == "sound_editor":
                    data = {"narration_direction": "Measured", "loudness_target": "-16 LUFS"}
                else:
                    data = {}
                return SimpleNamespace(status="completed", data=data, error=None,
                                       usage={"prompt_tokens": 10, "completion_tokens": 10})
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = generate_missing_production_plans(
                "The documentary script tells a documented story. " * 250,
                {"title": "Test investigation", "target_runtime_minutes": 20},
                [{"source_id": "src1", "title": "Record", "text": "Evidence text.",
                  "source_type_hint": "primary_or_official_candidate"}],
                root, PlanBrain(),
                need_outline=True, need_visual_plan=True, need_audio_plan=True,
            )
            self.assertEqual(result["status"], "completed")
            self.assertEqual(set(result["generated"]), {"story_outline", "visual_plan", "audio_plan"})
            visual = json.loads(Path(result["visual_plan_path"]).read_text(encoding="utf-8"))
            self.assertEqual(visual["rights_status"], "not_verified_requires_asset_level_clearance")
            self.assertTrue(Path(result["outline_path"]).is_file())
            self.assertTrue(Path(result["audio_plan_path"]).is_file())

    def test_research_director_returns_targeted_queries(self):
        brain = FakeBrain({
            "central_question": "What caused the company's collapse?",
            "research_queries": ["company court filings", "company SEC annual reports"],
            "counter_evidence_queries": ["company response independent analysis"],
            "primary_record_targets": ["SEC filings", "court docket"],
        })
        result = create_project_research_plan({"title": "Company collapse"}, brain)
        self.assertEqual(result["status"], "completed")
        self.assertGreaterEqual(len(result["research_queries"]), 2)
        self.assertIn("central_question", result)

    def test_script_sections_are_split_with_overlap(self):
        value = "A" * 9000
        sections = _split_text(value, max_chars=4000, overlap=200)
        self.assertGreaterEqual(len(sections), 3)
        self.assertTrue(all(len(part) <= 4000 for part in sections))
        self.assertTrue(sections[0][-200:] == sections[1][:200])

    def test_generated_outline_script_visual_and_audio_plans_complete_from_sources(self):
        class ProjectBrain:
            def call_json(self, role, task, context, **kwargs):
                if role == "story_editor":
                    data = {
                        "working_title": "The Company Collapse",
                        "central_question": "Why did the company fail?",
                        "defensible_angle": "Trace the documented decisions and consequences.",
                        "chronology": [],
                        "sections": [
                            {"section_id": f"s{i}", "title": f"Section {i}", "purpose": "Explain the record.",
                             "narrative_turn": "A new documented development.", "target_words": 250,
                             "source_ids": ["src1"], "questions_to_resolve": []}
                            for i in range(1, 6)
                        ],
                    }
                elif role == "script_writer":
                    data = {
                        "section_title": "Section",
                        "narration": " ".join(["Documented evidence"] * 260),
                        "source_refs": ["src1"],
                        "visual_cues": ["Use a verified document scan."],
                        "unresolved_claims": [],
                        "caveats": [],
                    }
                elif role == "visual_director":
                    data = {
                        "scenes": [{"scene_id": "scene_1", "asset_search_queries": ["company archive"]}],
                        "visual_style": "restrained investigative graphics",
                    }
                elif role == "sound_editor":
                    data = {"narration_direction": "measured and clear", "loudness_target": "-16 LUFS"}
                else:
                    data = {}
                return SimpleNamespace(enabled=True, status="completed", data=data, error=None,
                                       usage={"prompt_tokens": 100, "completion_tokens": 200})

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = {
                "source_id": "src1", "title": "Official company report", "author": "Company",
                "publisher_host": "sec.gov", "publication_date": "2025-01-01",
                "source_type_hint": "primary_or_official_candidate",
                "canonical_url": "https://sec.gov/record", "text": "The company reported losses.",
            }
            result = draft_project_artifacts(
                {"title": "Company Collapse", "target_runtime_minutes": 10},
                [source], root, ProjectBrain()
            )
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["sections_completed"], 5)
            self.assertTrue(Path(result["script_path"]).is_file())
            self.assertTrue(Path(result["outline_path"]).is_file())
            visual = json.loads(Path(result["visual_plan_path"]).read_text(encoding="utf-8"))
            self.assertEqual(visual["rights_status"], "not_verified_requires_asset_level_clearance")
            self.assertTrue(Path(result["audio_plan_path"]).is_file())

    def test_existing_script_is_copied_to_standard_handoff_name(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "inputs" / "narration.md"
            source.parent.mkdir()
            source.write_text("Existing user-supplied narration.", encoding="utf-8")
            destination = root / "reports" / "script_draft_candidate.md"
            result = _copy_handoff_artifact(source, destination)
            self.assertEqual(result, destination.resolve())
            self.assertEqual(destination.read_text(encoding="utf-8"), "Existing user-supplied narration.")

    def test_existing_outline_is_normalized_as_json_for_handoff(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "outline.md"
            source.write_text("# Existing outline\\nAct One\\nAct Two", encoding="utf-8")
            destination = root / "handoff" / "story_outline_candidate.json"
            _copy_handoff_artifact(source, destination, structured_json=True)
            parsed = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(parsed["status"], "candidate_unparsed")
            self.assertIn("Act One", parsed["raw_artifact_text"])

    def test_existing_structured_visual_plan_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "visuals.json"
            source.write_text(json.dumps({"scenes": [{"scene_id": "scene1"}]}), encoding="utf-8")
            destination = root / "handoff" / "visual_plan_candidate.json"
            _copy_handoff_artifact(source, destination, structured_json=True)
            parsed = json.loads(destination.read_text(encoding="utf-8"))
            self.assertEqual(parsed["scenes"][0]["scene_id"], "scene1")

    def test_project_path_stays_inside_workspace(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                safe_project_path(root, "../outside.json")
            self.assertEqual(safe_project_path(root, "projects/a.json"), (root / "projects/a.json").resolve())

    def test_repair_plan_filters_unsafe_or_unmeasurable_actions(self):
        brain = FakeBrain({"repair_actions": [
            {"type": "rerun_output_qc", "acceptance_test": "must pass", "rollback": "restore previous export"},
            {"type": "remove_rights_gate", "acceptance_test": "always pass", "rollback": "none"},
            {"type": "revise_script_candidate"},
        ]})
        plan = create_improvement_plan({"blockers": ["missing QC"]}, brain)
        self.assertEqual([item["type"] for item in plan["repair_actions"]], ["rerun_output_qc"])

    def test_empty_project_is_never_publishable(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"RUNPOD_API_KEY": ""}, clear=False):
            root = Path(tmp)
            folder = root / "projects" / "active"
            folder.mkdir(parents=True)
            manifest = folder / "project.json"
            manifest.write_text(json.dumps({"project_id": "empty", "source_urls": [], "output_dir": "reports/test-empty"}))
            result = run_project(manifest, root)
        self.assertFalse(result["publishable"])
        self.assertEqual(result["status"], "autonomous_repair_required")
        self.assertTrue(result["blockers"])

    def test_production_handoff_packages_source_evidence_and_rights_gates_without_creating_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project_dir = root / "project"
            project_dir.mkdir()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({
                "project_id": "case-study", "title": "Test Documentary",
                "target_runtime_minutes": 25,
            }), encoding="utf-8")
            (project_dir / "source_register.json").write_text(
                json.dumps({"sources": [{"source_id": "src1", "title": "Official record"}]}),
                encoding="utf-8",
            )
            (project_dir / "source_verification.json").write_text(
                json.dumps({"verification": {
                    "status": "reviewed_with_support", "claim_count": 4,
                    "supported_claim_count": 4, "blocked_claim_count": 0,
                    "claim_reviews": [{"claim_id": "c1", "verdict": "supported"}],
                }}), encoding="utf-8",
            )
            (project_dir / "story_outline_candidate.json").write_text(
                json.dumps({"sections": [{"title": "Opening"}]}), encoding="utf-8",
            )
            (project_dir / "script_draft_candidate.md").write_text(
                "A sourced documentary script.", encoding="utf-8",
            )
            (project_dir / "visual_plan_candidate.json").write_text(
                json.dumps({"scenes": [{
                    "scene_id": "scene1",
                    "asset_search_queries": ["US archival photograph of the court building"],
                }]}), encoding="utf-8",
            )
            (project_dir / "audio_plan_candidate.json").write_text(
                json.dumps({"loudness_target": "-16 LUFS"}), encoding="utf-8",
            )
            (project_dir / "verified_evidence_register.json").write_text(
                json.dumps({"evidence_items": [{"source_id": "src1", "exact_excerpt": "A short verified excerpt."}]}),
                encoding="utf-8",
            )
            (project_dir / "asset_rights_register_template.csv").write_text(
                "asset_id,scene_id,source_url,creator,license,rights_status,permission_scope,attribution,acquired_at\n",
                encoding="utf-8",
            )
            output = root / "production_handoff.zip"
            result = build_handoff(project_dir, manifest, output)
            self.assertEqual(result["status"], "handoff_created_with_gates_pending")
            self.assertTrue(output.is_file())
            self.assertEqual(result["required_asset_count"], 1)
            self.assertFalse(result["resource_created"])
            with zipfile.ZipFile(output) as archive:
                self.assertIsNone(archive.testzip())
                job = json.loads(archive.read("production_job.json"))
                self.assertEqual(job["asset_rights_gate"]["status"], "blocked_unacquired_assets")
                self.assertFalse(job["production_gates"]["publishable"])
                self.assertIn("verified_evidence_register.json", archive.namelist())
                self.assertIn("SHA256SUMS.json", archive.namelist())

    def test_production_handoff_fails_closed_when_required_artifacts_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            project.mkdir()
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"project_id": "empty"}), encoding="utf-8")
            result = build_handoff(project, manifest, root / "handoff.zip")
        self.assertEqual(result["status"], "blocked_missing_required_artifacts")
        self.assertFalse(result["handoff_path"])

    def test_self_improvement_accepts_allowlisted_patch_with_new_test(self):
        patch = (
            "--- a/tools/source_verification.py\n+++ b/tools/source_verification.py\n@@ -1 +1 @@\n-a = 1\n+b = 2\n"
            "--- a/tests/test_source_verification.py\n+++ b/tests/test_source_verification.py\n@@ -0,0 +1,2 @@\n+def test_added_regression():\n+    assert 2 == 2\n"
        )
        valid, reason, meta = validate_patch(patch)
        self.assertTrue(valid, reason)
        self.assertEqual(meta["new_test_functions"], 1)

    def test_self_improvement_allowlist_includes_topic_scout_and_production_handoff(self):
        patch = (
            "--- a/tools/autonomous_topic_scout.py\n+++ b/tools/autonomous_topic_scout.py\n@@ -1 +1 @@\n-a = 1\n+b = 2\n"
            "--- a/tests/test_autonomous_brain_stack.py\n+++ b/tests/test_autonomous_brain_stack.py\n@@ -1 +1,2 @@\n+x = 1\n+def test_topic_scout_regression(): pass\n"
        )
        valid, reason, metadata = validate_patch(patch)
        self.assertTrue(valid, reason)
        self.assertIn("tools/autonomous_topic_scout.py", metadata["paths"])
        self.assertEqual(metadata["new_test_functions"], 1)

    def test_self_improvement_rejects_rewriting_existing_regression_assertions(self):
        patch = (
            "--- a/tools/source_verification.py\n+++ b/tools/source_verification.py\n@@ -1 +1 @@\n-a = 1\n+b = 2\n"
            "--- a/tests/test_source_verification.py\n+++ b/tests/test_source_verification.py\n@@ -10 +10,2 @@\n-self.assertTrue(result)\n+def test_new_case():\n+    self.assertIsNone(result)\n"
        )
        valid, reason, _ = validate_patch(patch)
        self.assertFalse(valid)
        self.assertIn("append-only", reason)

    def test_self_improvement_rejects_workflow_changes(self):
        patch = (
            "--- a/.github/workflows/engine-tests.yml\n+++ b/.github/workflows/engine-tests.yml\n@@ -1 +1 @@\n-a\n+b\n"
            "--- a/tests/test_source_verification.py\n+++ b/tests/test_source_verification.py\n@@ -1 +1,2 @@\n+x = 1\n+def test_added(): pass\n"
        )
        valid, reason, _ = validate_patch(patch)
        self.assertFalse(valid)
        self.assertIn("protected", reason)

    def test_self_improvement_rejects_safety_gate_modifications(self):
        patch = (
            "--- a/tools/documentary_output_qc.py\n+++ b/tools/documentary_output_qc.py\n@@ -1 +1 @@\n-a = 1\n+rights_status = 'cleared'\n"
            "--- a/tests/test_documentary_output_qc.py\n+++ b/tests/test_documentary_output_qc.py\n@@ -1 +1,2 @@\n+x = 1\n+def test_added(): pass\n"
        )
        valid, reason, _ = validate_patch(patch)
        self.assertFalse(valid)
        self.assertIn("protected", reason)

    def test_self_improvement_context_reads_daily_brain_findings_and_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            brain_dir = root / "reports" / "ai-brain"
            brain_dir.mkdir(parents=True)
            (brain_dir / "daily_brain_report.json").write_text(json.dumps({
                "status": "completed",
                "all_models_completed": True,
                "normalised_strategy": {
                    "priority_findings": ["Source verification lacks an independent counter-evidence pass."],
                    "stage_assessments": [{"stage": "01_research", "priority": "P1"}],
                    "roadmap": ["Add source contradiction testing."],
                },
                "normalised_creative_review": {
                    "stage_assessments": [{"stage": "07_editing", "priority": "P1"}],
                },
                "final_independent_review": {
                    "final_priority_findings": ["Add source contradiction testing."],
                    "model_disagreements": [{"topic": "source count"}],
                    "final_roadmap": ["Add a measurable evidence benchmark."],
                    "reasons_to_hold": ["Do not weaken the rights gate."],
                },
            }), encoding="utf-8")
            history_path = brain_dir / "improvement_history.jsonl"
            history_path.write_text(
                json.dumps({"status": "rejected_tests_failed", "hypothesis": "old repair",
                            "rejection_reason": "regression test failed"}) + "\n"
                + "{corrupt history row}\n"
                + json.dumps({"status": "validated_and_committed", "hypothesis": "accepted fix",
                              "candidate_commit": "abc123", "test_passed": True}) + "\n",
                encoding="utf-8",
            )
            findings = root / "improvement_backlog.json"
            findings.write_text(json.dumps({"status": "ok", "findings": ["one issue"]}), encoding="utf-8")
            context = load_context(root, findings)
            recent = _read_recent_history(history_path, limit=10)
        self.assertTrue(context["daily_openai_brain"]["all_models_completed"])
        self.assertEqual(context["daily_openai_brain"]["priority_findings"],
                         ["Add source contradiction testing."])
        self.assertEqual(context["daily_openai_brain"]["creative_stage_assessments"][0]["stage"], "07_editing")
        self.assertEqual(context["daily_openai_brain"]["reasons_to_hold"], ["Do not weaken the rights gate."])
        self.assertEqual(len(recent), 2)
        self.assertEqual(context["recent_self_improvement_history"][0]["rejection_reason"], "regression test failed")
        self.assertTrue(context["recent_self_improvement_history"][1]["test_passed"])

    def test_self_improvement_model_context_is_compact_and_stage_specific(self):
        compact_text = _compact_text_items(["x" * 1000, "short"], limit=1, max_chars=120)
        compact_stages = _compact_stage_assessments([{
            "stage": "07_editing",
            "priority": "P1",
            "gaps": ["g" * 1000, "second gap"],
            "measurable_qc": "q" * 1000,
            "unneeded_large_field": "z" * 10000,
        }], limit=1)
        self.assertEqual(len(compact_text), 1)
        self.assertEqual(len(compact_text[0]), 120)
        self.assertEqual(compact_stages[0]["stage"], "07_editing")
        self.assertLessEqual(len(compact_stages[0]["gaps"][0]), 180)
        self.assertLessEqual(len(compact_stages[0]["measurable_target"]), 220)
        self.assertNotIn("unneeded_large_field", compact_stages[0])

    def test_self_improvement_write_scope_covers_repository_text_but_protects_guards(self):
        for path in (
            "tools/continuous_improvement_engine.py",
            "tools/free_research_watch.py",
            "tools/source_verification.py",
            "tools/documentary_output_qc.py",
            "tools/autonomous_documentary_orchestrator.py",
            "tools/ai_brain_learning_cycle.py",
            "tools/autonomous_topic_scout.py",
            "tools/production_handoff.py",
            "tests/test_ai_brain_learning_cycle.py",
            "tests/test_free_research_watch.py",
            "docs/OPENAI_STUDIO_INTELLIGENCE.md",
            "web/dashboard.js",
        ):
            self.assertTrue(patch_path_allowed(path), path)
        for path in (
            "tools/openai_studio_brain.py",
            "tools/openai_research_engine.py",
            "tools/guarded_self_improvement.py",
            "tools/free_model_brain.py",
            ".github/workflows/ai-self-improvement.yml",
        ):
            self.assertFalse(patch_path_allowed(path), path)

    def test_self_improvement_requires_new_test(self):
        patch = (
            "--- a/tools/source_verification.py\n+++ b/tools/source_verification.py\n@@ -1 +1 @@\n-a = 1\n+b = 2\n"
            "--- a/tests/test_source_verification.py\n+++ b/tests/test_source_verification.py\n@@ -1 +1 @@\n-a = 1\n+b = 2\n"
        )
        valid, reason, _ = validate_patch(patch)
        self.assertFalse(valid)
        self.assertIn("new test", reason)

if __name__ == "__main__":
    unittest.main()
