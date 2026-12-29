import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from tools.ai_brain_learning_cycle import build_brain_context, run_brain_cycle

class FakeThreeModelBrain:
    def __init__(self, fail_role=None):
        self.fail_role = fail_role
        self.calls = []
        self.closed = False

    def call_json(self, role, task, context, **kwargs):
        self.calls.append(role)
        if role == self.fail_role:
            return SimpleNamespace(enabled=False, status="local_model_unavailable",
                                   data=None, error="model unavailable", usage=None)
        data = {
            "brain_cycle_analyst": {
                "executive_assessment": "Systematic review.",
                "stage_assessments": [
                    {"stage": "01_research", "priority": "P1",
                     "strengths": ["source coverage"], "gaps": ["independent verification"],
                     "measurable_target": "100% material claims mapped",
                     "benchmark_or_test": "claim-source coverage report"},
                    {"stage": "invented_stage", "priority": "P0", "gaps": ["not real"]},
                ],
                "candidate_evaluations": [
                    {"url": "https://example.com/tool", "area": "07_editing",
                     "decision": "benchmark", "reason": "promising",
                     "required_benchmark": "compare render speed",
                     "rights_and_security_checks": ["check licence"]},
                    {"url": "https://evil.example/tool", "area": "07_editing",
                     "decision": "install", "reason": "unknown URL"},
                ],
                "priority_findings": ["Verify sources"],
                "experiment_hypotheses": [],
                "roadmap": ["Build claim ledger"],
                "unresolved_questions": [],
            },
            "brain_cycle_creative": {
                "creative_assessment": "Craft review.",
                "stage_assessments": [
                    {"stage": "05_thumbnail_title", "priority": "P2",
                     "story_or_craft_risks": ["unclear focal point"],
                     "top_tier_standard": "one dominant idea",
                     "measurable_qc": "mobile preview"},
                ],
                "story_and_retention_recommendations": ["clarify story question"],
                "visual_direction_recommendations": [],
                "editing_and_sound_recommendations": [],
                "packaging_recommendations": [],
                "audience_learning_recommendations": [],
                "unsupported_assumptions": [],
            },
            "brain_cycle_critic": {
                "review_status": "accepted_with_changes",
                "critical_corrections": ["Do not infer CTR from public views."],
                "model_disagreements": [],
                "final_priority_findings": ["Validate audience data"],
                "final_experiments": [],
                "stage_risk_register": [],
                "final_roadmap": ["Collect channel retention"],
                "reasons_to_hold": [],
            },
        }[role]
        return SimpleNamespace(enabled=True, status="completed", data=data,
                               error=None, usage={"completion_tokens": 100, "tokens_per_second": 4})

    def close(self):
        self.closed = True

class AIBrainLearningCycleTests(unittest.TestCase):
    def _reports(self, root):
        root.mkdir(parents=True, exist_ok=True)
        (root / "public_resources.json").write_text(json.dumps({
            "status": "ok", "resource_count": 1,
            "areas_with_results": ["07_editing"], "coverage_area_count": 1,
            "coverage_percent": 8.3, "errors": [],
            "resources": [{
                "title": "Editing framework", "url": "https://example.com/resource",
                "area": "07_editing", "score": 80, "source_type": "code_repository",
                "verification_status": "unverified_lead", "search_backend": "bing",
            }],
        }), encoding="utf-8")
        (root / "competitor_videos.json").write_text(json.dumps({
            "status": "ok", "video_count": 1, "videos": [],
            "query_outcomes": [], "limitations": [],
        }), encoding="utf-8")
        (root / "studio_package_audit.json").write_text(json.dumps({
            "status": "healthy", "health_score": 100, "file_count": 277,
            "python_file_count": 107, "test_file_count": 34,
            "stage_coverage": {}, "stage_capability_coverage_percent": 80,
            "python_static_scan": {"files_checked": 107, "finding_count": 0},
            "findings": [],
        }), encoding="utf-8")
        (root / "improvement_backlog.json").write_text("[]", encoding="utf-8")
        (root / "technique_candidates.json").write_text(json.dumps([
            {"title": "Editing tool", "url": "https://example.com/tool",
             "area": "07_editing", "candidate_types": ["software_or_tool"],
             "discovery_score": 80, "evaluation_state": "candidate_only_not_verified",
             "licence_status": "unknown_review_required"},
        ]), encoding="utf-8")

    def test_all_three_models_cooperate_and_candidate_urls_are_allowlisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / "reports"
            self._reports(reports)
            output = root / "brain.json"
            brain = FakeThreeModelBrain()
            result = run_brain_cycle(reports, output, brain=brain)
            saved = json.loads(output.read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["all_models_completed"])
        self.assertEqual(brain.calls, [
            "brain_cycle_analyst", "brain_cycle_creative", "brain_cycle_critic"
        ])
        self.assertFalse(brain.closed, "Injected brain should remain caller-owned.")
        self.assertEqual(
            [item["url"] for item in saved["normalised_strategy"]["candidate_evaluations"]],
            ["https://example.com/tool"],
        )
        self.assertEqual(
            [item["stage"] for item in saved["normalised_strategy"]["stage_assessments"]],
            ["01_research"],
        )
        self.assertEqual(result["runtime"]["api_cost_estimate_usd"], 0.0)
        self.assertFalse(result["publishable_code_changes"])

    def test_any_missing_model_marks_brain_cycle_degraded(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reports = root / "reports"
            self._reports(reports)
            brain = FakeThreeModelBrain(fail_role="brain_cycle_creative")
            result = run_brain_cycle(reports, root / "brain.json", brain=brain)
        self.assertEqual(result["status"], "partial_or_degraded")
        self.assertFalse(result["all_models_completed"])
        self.assertEqual(brain.calls, [
            "brain_cycle_analyst", "brain_cycle_creative", "brain_cycle_critic"
        ])
        self.assertFalse(brain.closed)

    def test_empty_research_reports_still_produce_brain_context_without_inventing_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            context = build_brain_context(root)
        self.assertEqual(context["research_run"]["resource_count"], 0)
        self.assertEqual(context["technique_candidates"], [])
        self.assertEqual(len(context["stage_quality_standard"]["must_clear"]), 12)

if __name__ == "__main__":
    unittest.main()
