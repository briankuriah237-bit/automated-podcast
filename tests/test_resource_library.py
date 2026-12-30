from __future__ import annotations

import io
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools.resource_library import (
    _select_audio_segments,
    _transcribe_media,
    _make_r2_client,
    _build_assessment_contact_sheets,
    ingest_resource_library,
    public_resource_index,
    select_relevant_resources,
)


class FakeR2Client:
    def __init__(self, objects):
        self.objects = objects
        self.download_calls = []

    def list_objects_v2(self, Bucket, Prefix, MaxKeys, **kwargs):
        rows = []
        for key, data in self.objects.items():
            if key.startswith(Prefix):
                rows.append({
                    "Key": key,
                    "Size": len(data["body"]),
                    "ETag": data.get("etag", '"etag-1"'),
                    "LastModified": data.get("last_modified", datetime(2026, 12, 30, tzinfo=timezone.utc)),
                })
        return {"Contents": rows[:MaxKeys], "IsTruncated": False}

    def get_object(self, Bucket, Key):
        self.download_calls.append(Key)
        item = self.objects[Key]
        body = item["body"]
        return {
            "Body": io.BytesIO(body),
            "ContentLength": len(body),
            "ContentType": item.get("content_type", "text/plain"),
            "Metadata": item.get("metadata", {}),
            "ETag": item.get("etag", '"etag-1"'),
            "LastModified": item.get("last_modified", datetime(2026, 12, 30, tzinfo=timezone.utc)),
        }


class ResourceLibraryTests(unittest.TestCase):
    def test_missing_r2_credentials_is_a_safe_noop(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = ingest_resource_library(Path(tmp) / "cache", env={})
        self.assertEqual(result["status"], "not_configured")
        self.assertEqual(result["resources"], [])
        self.assertEqual(result["image_data_urls"], [])

    def test_reads_shared_and_current_project_objects_but_not_other_projects(self):
        client = FakeR2Client({
            "studio-resources/shared/research-notes.txt": {
                "body": b"Primary filing leads and timeline notes.",
                "content_type": "text/plain",
                "metadata": {"note": "Shared public-record research notes"},
            },
            "studio-resources/projects/corporate-case/reference.md": {
                "body": b"Project-specific archival reference.",
                "content_type": "text/markdown",
            },
            "studio-resources/projects/another-case/private-notes.txt": {
                "body": b"Must not be pulled into this project.",
                "content_type": "text/plain",
            },
        })
        env = {
            "CLOUDFLARE_R2_BUCKET": "studio-test",
            "CLOUDFLARE_R2_PREFIX": "studio-resources/",
            "R2_MAX_OBJECTS_PER_PROJECT": "24",
            "OPENAI_API_KEY": "",
        }
        with tempfile.TemporaryDirectory() as tmp:
            result = ingest_resource_library(Path(tmp) / "cache", project_id="corporate-case",
                                             env=env, client=client)
        keys = {item["object_key"] for item in result["resources"]}
        self.assertIn("studio-resources/shared/research-notes.txt", keys)
        self.assertIn("studio-resources/projects/corporate-case/reference.md", keys)
        self.assertNotIn("studio-resources/projects/another-case/private-notes.txt", keys)
        note = next(item for item in result["context"] if item["filename"] == "research-notes.txt")
        self.assertIn("Primary filing leads", note["text_excerpt"])

    def test_workflow_scope_reads_only_root_shared_and_workflow_resources(self):
        client = FakeR2Client({
            "studio-resources/root-guide.md": {
                "body": b"Root workflow guide.", "content_type": "text/markdown",
            },
            "studio-resources/shared/editing-notes.txt": {
                "body": b"Shared workflow methods.", "content_type": "text/plain",
            },
            "studio-resources/workflow/qc-checklist.md": {
                "body": b"Workflow QC checklist.", "content_type": "text/markdown",
            },
            "studio-resources/projects/current-film/story-evidence.txt": {
                "body": b"Story evidence must never enter workflow learning.", "content_type": "text/plain",
            },
        })
        with tempfile.TemporaryDirectory() as tmp:
            result = ingest_resource_library(
                Path(tmp) / "cache", project_id="studio-workflow", scope="workflow",
                env={"CLOUDFLARE_R2_BUCKET": "studio-test"}, client=client,
            )
        keys = {item["object_key"] for item in result["resources"]}
        self.assertIn("studio-resources/root-guide.md", keys)
        self.assertIn("studio-resources/shared/editing-notes.txt", keys)
        self.assertIn("studio-resources/workflow/qc-checklist.md", keys)
        self.assertNotIn("studio-resources/projects/current-film/story-evidence.txt", keys)

    def test_invalid_resource_scope_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                ingest_resource_library(Path(tmp) / "cache", scope="story", env={})

    def test_unchanged_resource_is_reused_from_local_cache(self):
        client = FakeR2Client({
            "studio-resources/shared/research.txt": {
                "body": b"Same file across runs.",
                "content_type": "text/plain",
            },
        })
        env = {
            "CLOUDFLARE_R2_BUCKET": "studio-test",
            "CLOUDFLARE_R2_PREFIX": "studio-resources/",
        }
        with tempfile.TemporaryDirectory() as tmp:
            cache = Path(tmp) / "cache"
            first = ingest_resource_library(cache, project_id="project-a", env=env, client=client)
            first_downloads = len(client.download_calls)
            second = ingest_resource_library(cache, project_id="project-a", env=env, client=client)
        self.assertEqual(first_downloads, 1)
        self.assertEqual(len(client.download_calls), 1)
        self.assertEqual(first["resources"][0]["cache_status"], "miss")
        self.assertEqual(second["resources"][0]["cache_status"], "hit")
        self.assertEqual(second["context"][0]["text_excerpt"], "Same file across runs.")

    def test_public_index_omits_extracted_text_and_private_object_keys(self):
        resource_library = {
            "status": "completed",
            "bucket": "private-bucket",
            "prefix": "studio-resources/",
            "objects_discovered": 1,
            "objects_processed": 1,
            "transcription_usage": {},
            "resources": [{
                "resource_id": "r2:123",
                "object_key": "studio-resources/shared/private-case/video.mp4",
                "filename": "private-case-confidential-interview-video.mp4",
                "text_excerpt": "Confidential extraction text",
                "transcript_text": "Confidential speech transcript",
                "image_data_url": "data:image/jpeg;base64,ZmFrZQ==",
                "media_type": "video",
                "status": "processed",
            }],
        }
        public = public_resource_index(resource_library)
        serialized = str(public)
        self.assertNotIn("Confidential extraction text", serialized)
        self.assertNotIn("Confidential speech transcript", serialized)
        self.assertNotIn("private-case", serialized)
        self.assertNotIn("private-bucket", serialized)
        self.assertNotIn("private-case-confidential-interview-video.mp4", serialized)

    def test_only_high_relevance_items_are_selected(self):
        resource_library = {
            "context": [
                {"resource_id": "r2:useful", "media_type": "pdf", "text_excerpt": "Useful filing"},
                {"resource_id": "r2:irrelevant", "media_type": "image"},
            ],
            "resources": [
                {"resource_id": "r2:useful", "image_data_url": None,
                 "text_excerpt": "Full useful filing excerpt", "transcript_text": "Full related interview transcript"},
                {"resource_id": "r2:irrelevant", "image_data_url": "data:image/jpeg;base64,ZmFrZQ=="},
            ],
        }
        assessment = {
            "useful_resources": [{"resource_id": "r2:useful", "relevance_score": 0.91}],
            "ignored_resources": [{"resource_id": "r2:irrelevant", "reason": "Unrelated."}],
        }
        selected, images = select_relevant_resources(resource_library, assessment)
        self.assertEqual([item["resource_id"] for item in selected], ["r2:useful"])
        self.assertEqual(selected[0]["text_excerpt"], "Full useful filing excerpt")
        self.assertEqual(selected[0]["transcript_text"], "Full related interview transcript")
        self.assertEqual(images, [])

    def test_audio_segment_selection_never_exceeds_transcription_budget(self):
        segments = _select_audio_segments(5400, 5.0)
        self.assertTrue(segments)
        self.assertLessEqual(sum(length for _, length in segments), 5.0 * 60.0)
        self.assertLessEqual(len(segments), 1)


    def test_short_audio_budget_samples_the_middle_of_a_long_clip(self):
        segments = _select_audio_segments(3600, 1.25)
        self.assertEqual(len(segments), 1)
        start, duration = segments[0]
        self.assertAlmostEqual(start, (3600 - 75) / 2)
        self.assertEqual(duration, 75)


    def test_image_resources_are_not_required_for_text_only_library(self):
        client = FakeR2Client({
            "studio-resources/shared/notes.txt": {
                "body": b"Only text resources in this bucket.",
                "content_type": "text/plain",
            }
        })
        with tempfile.TemporaryDirectory() as tmp:
            result = ingest_resource_library(
                Path(tmp) / "cache",
                project_id="project-a",
                env={"CLOUDFLARE_R2_BUCKET": "studio-test"},
                client=client,
            )
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["image_data_urls"], [])
        self.assertEqual(result["resources"][0]["media_type"], "text")


    def test_audio_transcription_is_disabled_without_explicit_approval(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = _transcribe_media(
                Path(tmp) / "unused.mp4",
                3600,
                Path(tmp),
                "test-key",
                {"approved": False, "max_minutes": 30, "max_usd": 0.15,
                 "used_minutes": 0, "spent_usd": 0},
            )
        self.assertEqual(result["status"], "skipped_not_approved")
        self.assertEqual(result["segments"], [])
        self.assertEqual(result["text"], "")

    def test_r2_endpoint_validation_rejects_non_cloudflare_hosts(self):
        client, bucket, endpoint, status = _make_r2_client({
            "CLOUDFLARE_R2_ACCOUNT_ID": "abc123456789",
            "CLOUDFLARE_R2_ACCESS_KEY_ID": "test",
            "CLOUDFLARE_R2_SECRET_ACCESS_KEY": "secret",
            "CLOUDFLARE_R2_BUCKET": "studio-test",
            "CLOUDFLARE_R2_ENDPOINT": "https://attacker.example",
        })
        self.assertIsNone(client)
        self.assertIsNone(bucket)
        self.assertEqual(status, "invalid_endpoint")

    def test_all_resource_stills_are_packed_into_labeled_assessment_sheets(self):
        from PIL import Image
        import base64
        import io
        buffer = io.BytesIO()
        Image.new("RGB", (80, 60), "red").save(buffer, format="JPEG")
        data_url = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
        resources = [
            {"resource_id": f"r2:{index}", "filename": f"image-{index}.jpg", "image_data_url": data_url}
            for index in range(7)
        ]
        sheets = _build_assessment_contact_sheets(resources)
        self.assertEqual(len(sheets), 2)
        self.assertEqual([item["visual_assessment_group"] for item in resources], [1, 1, 1, 1, 2, 2, 2])


if __name__ == "__main__":
    unittest.main()
