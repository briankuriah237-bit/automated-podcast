import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.continuous_improvement_engine import (
    ENGINE_VERSION, PIPELINE, STAGE_CAPABILITIES, STAGE_DIRS, _YtDlpCollectorLogger, _video_completeness_score, discover_resources, add_snapshot_deltas,
    audit_archive, build_technique_candidates, canonical_url, normalize_resource, repair_archive, research_health, scan_python_source,
    score_resource, write_reports, _normalise_jsonl_history, _append_jsonl,
)

class ContinuousImprovementEngineTests(unittest.TestCase):
    def test_engine_has_all_pipeline_areas(self):
        self.assertEqual(len(PIPELINE), 12)
        self.assertIn("07_editing", PIPELINE)
        self.assertIn("12_reliability_security", PIPELINE)
        self.assertEqual(ENGINE_VERSION, "2.0.0")

    def test_canonical_url_removes_trackers_but_keeps_meaningful_query(self):
        self.assertEqual(
            canonical_url("HTTPS://WWW.Example.com/path?utm_source=x&id=7#section"),
            "https://example.com/path?id=7",
        )

    def test_canonical_url_rejects_unsafe_schemes_and_credentials(self):
        self.assertIsNone(canonical_url("javascript:alert(1)"))
        self.assertIsNone(canonical_url("https://user:pass@example.com/"))
        self.assertIsNone(canonical_url("not a url"))

    def test_resource_scoring_prioritizes_primary_sources(self):
        official = score_resource(
            "https://www.sec.gov/edgar", "SEC filing database",
            "Company filings and official disclosure", "company SEC filing database",
        )
        blog = score_resource(
            "https://example.net/post", "Company filing database",
            "A blog about a company", "company SEC filing database",
        )
        self.assertGreater(official["score"], blog["score"])
        self.assertIn("components", official)
        self.assertIn("scoring_notice", official)

    def test_resource_score_does_not_claim_verification(self):
        row = normalize_resource(
            "01_research", "court filing evidence",
            {"href": "https://courtlistener.com/docket/1", "title": "Court filing", "body": "Original docket"},
            "text",
        )
        self.assertEqual(row["verification_status"], "unverified_lead")
        self.assertEqual(row["rights_status"], "unknown_requires_review")
        self.assertEqual(row["adoption_status"], "not_approved")

    def test_invalid_resource_url_is_rejected(self):
        self.assertIsNone(normalize_resource("01_research", "query", {"href": "file:///etc/passwd"}, "text"))

    def test_snapshot_delta_requires_valid_time_interval(self):
        old = {"videos": [{"video_id": "x", "views": 100, "observed_at": "2026-12-27T00:00:00+00:00"}]}
        new = {"videos": [{"video_id": "x", "views": 160, "title": "T",
                           "url": "https://youtube.com/watch?v=x", "channel": "C",
                           "observed_at": "2026-12-28T00:00:00+00:00"}]}
        result = add_snapshot_deltas(new, old)
        self.assertEqual(result["snapshot_deltas"][0]["views_delta"], 60)
        self.assertEqual(result["snapshot_deltas"][0]["interval_hours"], 24)
        self.assertEqual(result["snapshot_deltas"][0]["views_per_hour_observed"], 2.5)

    def test_snapshot_delta_does_not_divide_by_zero_or_guess_interval(self):
        old = {"videos": [{"video_id": "x", "views": 100, "observed_at": "bad"}]}
        new = {"videos": [{"video_id": "x", "views": 200, "observed_at": "bad"}]}
        result = add_snapshot_deltas(new, old)
        self.assertIsNone(result["snapshot_deltas"][0]["views_per_hour_observed"])

    def test_archive_audit_reports_corrupt_or_missing_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = audit_archive(Path(tmp) / "missing.zip")
            self.assertEqual(missing["status"], "needs_attention")
            self.assertEqual(missing["findings"][0]["code"], "archive_missing")
            path = Path(tmp) / "broken.zip"
            path.write_bytes(b"not a zip")
            broken = audit_archive(path)
            self.assertFalse(broken["valid_zip"])
            self.assertEqual(broken["findings"][0]["code"], "archive_unreadable")

    def test_archive_audit_checks_stage_coverage_and_zip_integrity(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "studio_v9.8.0.zip"
            with zipfile.ZipFile(path, "w") as z:
                for stage in STAGE_DIRS:
                    z.writestr(stage + "/README.md", "stage")
                for n in range(5):
                    z.writestr(f"tests/test_{n}.py", "assert True")
                z.writestr("scripts/main.py", "print('ok')")
            result = audit_archive(path)
            self.assertTrue(result["valid_zip"])
            self.assertEqual(result["file_count"], 18)
            self.assertEqual(result["test_file_count"], 5)
            self.assertTrue(all(value == 1 for value in result["stage_coverage"].values()))

    def test_repair_updates_only_stale_image_tag_in_test_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "US_Investigative_Documentary_Studio_v9.8.0.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("tests/test_pipeline.py", "assert 'documentary-studio:v9.5.8' in workflow")
                z.writestr("scripts/runtime.py", "IMAGE='documentary-studio:v9.5.8'")
            report = repair_archive(path)
            self.assertTrue(report["changed"])
            self.assertEqual(len(report["repairs"]), 1)
            with zipfile.ZipFile(path) as z:
                self.assertIn(b"documentary-studio:v9.8.0", z.read("tests/test_pipeline.py"))
                self.assertIn(b"documentary-studio:v9.5.8", z.read("scripts/runtime.py"))
                self.assertIsNone(z.testzip())

    def test_repair_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "US_Investigative_Documentary_Studio_v9.8.0.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("tests/test_pipeline.py", "assert 'documentary-studio:v9.8.0' in workflow")
            first = repair_archive(path)
            second = repair_archive(path)
            self.assertFalse(first["changed"])
            self.assertFalse(second["changed"])

    def test_repair_refuses_multiple_stale_versions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "studio_v9.8.0.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("tests/test_pipeline.py", "x='documentary-studio:v9.5.8'; y='documentary-studio:v9.6.0'")
            result = repair_archive(path)
            self.assertFalse(result["changed"])
            self.assertTrue(result["blocked"])

    def test_repair_never_changes_runtime_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "studio_v9.8.0.zip"
            original = b"image='documentary-studio:v9.5.8'"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("scripts/runtime.py", original)
            result = repair_archive(path)
            self.assertFalse(result["changed"])
            with zipfile.ZipFile(path) as z:
                self.assertEqual(z.read("scripts/runtime.py"), original)

    def test_reported_authority_is_only_heuristic(self):
        result = score_resource("https://sec.gov/test", "Test", "test", "test")
        self.assertIn("heuristic", result["scoring_notice"].lower())
        self.assertLessEqual(result["score"], 100)

    def test_stage_audit_detects_research_capabilities_from_package_material(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "studio_v9.8.0.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr(
                    "01_RESEARCH/primary_sources.md",
                    "Primary source strategy, court filings, source ledger, citations, evidence and fact-checking.",
                )
            result = audit_archive(path)
            checks = result["stage_capabilities"]["01_RESEARCH"]["checks"]
            self.assertTrue(checks["source_register"])
            self.assertTrue(checks["evidence_and_claim_verification"])
            self.assertTrue(checks["primary_record_strategy"])
            self.assertEqual(result["stage_capabilities"]["01_RESEARCH"]["assessment"],
                             "static_indicator_only_not_a_functional_test")

    def test_stage_capability_matrix_covers_all_production_stages(self):
        self.assertEqual(set(STAGE_CAPABILITIES), STAGE_DIRS)
        self.assertTrue(all(capabilities for capabilities in STAGE_CAPABILITIES.values()))

    def test_archive_audit_handles_single_root_folder_inside_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "studio_v9.8.0.zip"
            with zipfile.ZipFile(path, "w") as z:
                for stage in STAGE_DIRS:
                    z.writestr(f"US_Studio/{stage}/README.md", "stage")
                for n in range(5):
                    z.writestr(f"US_Studio/tests/test_{n}.py", "assert True")
            result = audit_archive(path)
            self.assertTrue(result["valid_zip"])
            self.assertTrue(all(value == 1 for value in result["stage_coverage"].values()))
            self.assertEqual(result["test_file_count"], 5)
            self.assertEqual(result["stage_file_samples"]["01_RESEARCH"], ["01_RESEARCH/README.md"])

    def test_youtube_diagnostic_logger_preserves_errors_and_warnings(self):
        logger = _YtDlpCollectorLogger()
        logger.debug("debug details ignored")
        logger.warning("rate limited")
        logger.error("sign in to confirm you are not a bot")
        self.assertEqual(logger.warnings, ["rate limited"])
        self.assertEqual(logger.errors, ["sign in to confirm you are not a bot"])

    def test_static_python_audit_detects_shell_and_tls_risks(self):
        source = """
import subprocess
import requests
subprocess.run("echo unsafe", shell=True)
requests.get("https://example.com", verify=False)
"""
        findings = scan_python_source("scripts/example.py", source)
        codes = {item["code"] for item in findings}
        self.assertIn("subprocess_shell_true", codes)
        self.assertIn("tls_verification_disabled", codes)
        self.assertTrue(all(item["severity"] == "high" for item in findings))

    def test_static_python_audit_reports_syntax_errors(self):
        findings = scan_python_source("scripts/broken.py", "def broken(:\\n")
        self.assertEqual(len(findings), 1)
        self.assertEqual(findings[0]["code"], "python_syntax_error")
        self.assertEqual(findings[0]["severity"], "high")

    def test_static_python_audit_flags_secret_patterns_without_echoing_secret(self):
        token = "ghp_" + ("A" * 40)
        findings = scan_python_source("scripts/config.py", f'TOKEN = "{token}"')
        self.assertEqual(findings[0]["code"], "possible_hardcoded_secret")
        self.assertEqual(findings[0]["severity"], "critical")
        self.assertNotIn(token, json.dumps(findings))

    def test_research_is_degraded_when_area_coverage_is_too_low(self):
        health = research_health(["01_research", "02_story_development"], 4, 0)
        self.assertEqual(health["status"], "degraded")
        self.assertEqual(health["coverage_area_count"], 2)
        self.assertEqual(health["required_area_count"], 6)

    def test_research_is_degraded_when_provider_failures_remain(self):
        health = research_health(list(PIPELINE), 50, 1)
        self.assertEqual(health["status"], "degraded")
        self.assertEqual(health["coverage_percent"], 100.0)

    def test_research_is_healthy_only_with_minimum_coverage_and_no_provider_errors(self):
        health = research_health(list(PIPELINE)[:6], 12, 0)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(health["coverage_percent"], 50.0)

    def test_research_with_zero_resources_is_failed(self):
        health = research_health([], 0, 0)
        self.assertEqual(health["status"], "failed")

    def test_jsonl_history_repairs_legacy_literal_newline_separators(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "legacy.jsonl"
            legacy = (
                '{"id": 1, "note": "contains \\\\n escaped text"}\\n'
                '{"id": 2, "note": "second record"}\\n'
            )
            path.write_text(legacy, encoding="utf-8")
            count = _normalise_jsonl_history(path)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(count, 2)
            self.assertEqual([json.loads(line)["id"] for line in lines], [1, 2])
            self.assertIn("contains \\n escaped text", json.loads(lines[0])["note"])

    def test_jsonl_append_normalises_previous_records_before_new_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "history.jsonl"
            path.write_text('{"id": 1}\\n', encoding="utf-8")
            _append_jsonl(path, [{"id": 2}])
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(line)["id"] for line in lines], [1, 2])

    def test_reports_keep_append_only_history_across_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "reports"
            for views, timestamp in [
                (1000, "2026-12-27T00:00:00+00:00"),
                (1300, "2026-12-28T00:00:00+00:00"),
            ]:
                resources = {
                    "generated_at": timestamp, "status": "ok", "resource_count": 1,
                    "coverage_area_count": 6, "coverage_percent": 50.0,
                    "areas_with_results": ["01_research", "02_story_development"],
                    "error_count": 0, "empty_query_count": 0,
                    "resources": [{
                        "url": "https://example.com/source", "title": "Open source editing method",
                        "area": "07_editing", "score": 80, "source_type": "secondary_or_unknown",
                        "search_backend": "bing", "published": None,
                        "observed_at": timestamp, "verification_status": "unverified_lead",
                        "rights_status": "unknown_requires_review",
                    }],
                }
                videos = {
                    "generated_at": timestamp, "status": "ok", "video_count": 1,
                    "errors": [], "videos": [{
                        "video_id": "abc", "url": "https://youtube.com/watch?v=abc",
                        "title": "Example documentary", "channel": "Example channel",
                        "views": views, "likes": 20, "comments": 2,
                        "duration_seconds": 900, "observed_at": timestamp,
                    }],
                }
                audit = {
                    "status": "healthy", "health_score": 100,
                    "stage_capability_coverage_percent": 80.0, "findings": [],
                }
                write_reports(out_dir, resources, videos, audit)

            history = out_dir / "history"
            research_lines = (history / "research_leads.jsonl").read_text(encoding="utf-8").splitlines()
            competitor_lines = (history / "competitor_snapshots.jsonl").read_text(encoding="utf-8").splitlines()
            run_lines = (history / "run_history.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(research_lines), 2)
            self.assertEqual(len(competitor_lines), 2)
            self.assertEqual(len(run_lines), 2)
            competitor_rows = [json.loads(line) for line in competitor_lines]
            self.assertEqual([row["views"] for row in competitor_rows], [1000, 1300])

    def test_research_engine_blocks_without_openai_and_never_falls_back(self):
        from unittest.mock import patch
        blocked = {
            "status": "blocked_missing_api_key",
            "reason": "OPENAI_API_KEY is not configured",
            "resources": [],
            "sources": [],
            "search_call_count": 0,
            "estimated_cost_usd": 0.0,
        }
        with patch("tools.openai_research_engine.OpenAIResearchEngine.research_sources", return_value=blocked):
            result = discover_resources()
        self.assertEqual(result["status"], "blocked_missing_api_key")
        self.assertEqual(result["resource_count"], 0)
        self.assertEqual(result["mode"], "openai_responses_web_search")
        self.assertEqual(result["estimated_cost_usd"], 0.0)

    def test_research_engine_accepts_only_openai_source_results(self):
        from unittest.mock import patch
        researched = {
            "status": "completed",
            "model": "gpt-6.2-sol",
            "resources": [{
                "area": "01_research",
                "query": "court filings",
                "title": "Official filing",
                "url": "https://www.sec.gov/Archives/edgar/data/123/filing.htm",
                "summary": "An original SEC document.",
                "published": "2025-01-01",
            }],
            "coverage_gaps": [],
            "important_disagreements": [],
            "search_call_count": 1,
            "usage": {"input_tokens": 100, "output_tokens": 50},
            "estimated_cost_usd": 0.0001,
        }
        with patch("tools.openai_research_engine.OpenAIResearchEngine.research_sources", return_value=researched):
            result = discover_resources()
        self.assertEqual(result["provider"], "openai")
        self.assertEqual(result["model"], "gpt-6.2-sol")
        self.assertEqual(result["resource_count"], 1)
        self.assertEqual(result["resources"][0]["search_backend"], "openai:gpt-6.2-sol")
        self.assertEqual(result["resources"][0]["verification_status"], "unverified_lead")

    def test_enriched_competitor_record_scores_higher_than_flat_result(self):
        flat = {"title": "Video", "channel": "Channel", "metadata_completeness": "search_result_only"}
        enriched = {
            "title": "Video", "channel": "Channel", "channel_url": "https://youtube.com/@channel",
            "published_at": "20261201", "duration_seconds": 900, "views": 1000,
            "likes": 20, "comments": 4, "thumbnail_url": "https://i.ytimg.com/x.jpg",
            "metadata_completeness": "detail_enriched",
        }
        self.assertGreater(_video_completeness_score(enriched), _video_completeness_score(flat))

    def test_technique_candidates_are_never_auto_approved(self):
        resources = {"resources": [
            {"url": "https://github.com/example/editor", "title": "Open source video editor",
             "summary": "Repository for a video editing tool and compositing framework",
             "area": "07_editing", "score": 87, "source_type": "code_repository",
             "published": "2026-12-01", "observed_at": "2026-12-28T00:00:00+00:00"},
            {"url": "https://arxiv.org/abs/1234", "title": "Benchmark for speech alignment",
             "summary": "Research paper with benchmark results and evaluation method",
             "area": "06_narration", "score": 79, "source_type": "institutional_or_research",
             "published": None, "observed_at": "2026-12-28T00:00:00+00:00"},
        ]}
        candidates = build_technique_candidates(resources)
        self.assertEqual(len(candidates), 2)
        self.assertIn("software_or_tool", candidates[0]["candidate_types"])
        self.assertFalse(any(item["adoption_approved"] for item in candidates))
        self.assertTrue(all(item["licence_status"] == "unknown_review_required" for item in candidates))
        self.assertTrue(all(item["benchmark_status"] == "not_run" for item in candidates))

    def test_technique_candidates_deduplicate_canonical_urls_and_apply_limit(self):
        resources = {"resources": [
            {"url": "https://example.com/tool?utm_source=a", "title": "Video tool", "area": "07_editing", "score": 8},
            {"url": "https://www.example.com/tool?utm_source=b", "title": "Video tool duplicate", "area": "07_editing", "score": 9},
            {"url": "https://example.org/paper", "title": "A study", "area": "01_research", "score": 7},
        ]}
        candidates = build_technique_candidates(resources, limit=1)
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["url"], "https://example.com/tool")

    def test_archive_audit_marks_missing_package_as_attention(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = audit_archive(Path(tmp) / "absent.zip")
            self.assertEqual(result["status"], "needs_attention")
            self.assertEqual(result["health_score"], 0)

    def test_allowlisted_repair_does_not_report_false_changes_when_tag_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "studio_v9.8.0.zip"
            with zipfile.ZipFile(path, "w") as z:
                z.writestr("tests/test_pipeline.py", "assert 'documentary-studio:v9.8.0' in workflow")
            result = repair_archive(path)
            self.assertFalse(result["changed"])
            self.assertFalse(result["repairs"])

if __name__ == "__main__":
    unittest.main()
