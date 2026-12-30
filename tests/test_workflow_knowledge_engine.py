import unittest
from pathlib import Path
from types import SimpleNamespace

from tools.workflow_knowledge_engine import (
    build_workflow_knowledge_inputs,
    review_workflow_knowledge,
)


class FakeBrain:
    def __init__(self):
        self.calls = []

    def call_json(self, role, task, context, **kwargs):
        self.calls.append((role, task, context, kwargs))
        return SimpleNamespace(
            status="completed",
            data={
                "workflow_insights": [
                    {
                        "resource_id": "r2:valid",
                        "stage": "07_editing",
                        "reusable_method": "Use scene-level render checkpoints.",
                        "adaptation_to_current_studio": "Add resumable render state and verify outputs before advancing.",
                        "implementation_target": "tools/render_pipeline.py",
                        "measurable_test": "Interrupt and resume a synthetic render without duplicate work.",
                        "confidence": 0.88,
                        "verification_needed": True,
                    },
                    {
                        "resource_id": "r2:unknown",
                        "stage": "07_editing",
                        "reusable_method": "Unknown reference.",
                        "adaptation_to_current_studio": "Must be discarded.",
                    },
                    {
                        "resource_id": "r2:valid",
                        "stage": "made_up_story_stage",
                        "reusable_method": "Invalid stage.",
                        "adaptation_to_current_studio": "Must be discarded.",
                    },
                ],
                "rejected_methods": [{"resource_id": "r2:valid", "reason": "not compatible"}],
                "cross_resource_patterns": ["Prefer reproducible, checkpointed jobs."],
                "workflow_gaps": ["Render-resume verification."],
            },
            error=None,
            usage={"total_tokens": 123},
        )


class WorkflowKnowledgeEngineTests(unittest.TestCase):
    def test_context_excludes_private_filenames_and_object_keys(self):
        library = {
            "status": "completed",
            "resources": [{
                "resource_id": "r2:valid",
                "filename": "private-client-story-material.mp4",
                "object_key": "studio-resources/projects/private-film/private-client-story-material.mp4",
                "media_type": "video",
                "status": "video_frames_only",
                "text_excerpt": "A workflow checklist.",
                "transcript_text": "",
                "media_metadata": {"duration_seconds": 120, "codec_name": "ignored"},
                "editorial_note": "Notes about editing.",
            }],
            "image_data_urls": ["data:image/jpeg;base64,ZmFrZQ=="],
        }
        payload = build_workflow_knowledge_inputs(library)
        serialized = str(payload)
        self.assertNotIn("private-client-story-material", serialized)
        self.assertNotIn("object_key", serialized)
        self.assertNotIn("studio-resources/projects", serialized)
        self.assertNotIn("codec_name", serialized)
        self.assertIn("A workflow checklist.", serialized)
        self.assertEqual(payload["resource_count"], 1)
        self.assertEqual(len(payload["image_data_urls"]), 1)

    def test_uploaded_knowledge_is_normalised_for_workflow_only(self):
        library = {
            "status": "completed",
            "resources": [{
                "resource_id": "r2:valid",
                "filename": "workflow.pdf",
                "object_key": "studio-resources/shared/workflow.pdf",
                "media_type": "pdf",
                "status": "text_extracted",
                "text_excerpt": "Use resumable jobs for editing.",
            }],
            "image_data_urls": [],
            "transcription_usage": {"minutes_transcribed": 0, "estimated_cost_usd": 0},
        }
        brain = FakeBrain()
        result = review_workflow_knowledge(library, brain)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["resources_reviewed"], 1)
        self.assertEqual(result["insight_count"], 1)
        self.assertEqual(result["context_for_improver"]["purpose"],
                         "workflow_improvement_only_not_documentary_story_research")
        self.assertEqual(result["context_for_improver"]["insights"][0]["stage"], "07_editing")
        self.assertEqual(brain.calls[0][0], "workflow_knowledge_analyst")
        self.assertIn("Do not research or develop any documentary story", brain.calls[0][1])
        self.assertEqual(brain.calls[0][3]["image_data_urls"], [])

    def test_empty_library_does_not_call_openai(self):
        brain = FakeBrain()
        result = review_workflow_knowledge({"status": "not_configured", "resources": []}, brain)
        self.assertEqual(result["status"], "not_configured")
        self.assertEqual(result["insight_count"], 0)
        self.assertEqual(brain.calls, [])

    def test_documentary_orchestrator_has_no_r2_library_connection(self):
        source = Path("tools/autonomous_documentary_orchestrator.py").read_text(encoding="utf-8")
        self.assertNotIn("resource_library", source)
        self.assertNotIn("Cloudflare R2", source)
        self.assertNotIn("selected_resource", source)
        self.assertNotIn("user_uploaded_resource", source)
        self.assertNotIn("resource_image_data", source)


if __name__ == "__main__":
    unittest.main()
