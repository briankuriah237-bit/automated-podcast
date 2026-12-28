from tools.free_research_watch import normalize_resource, normalize_video, add_snapshot_deltas

def test_normalize_resource_rejects_non_https_and_marks_unverified():
    assert normalize_resource("research_strategy", "verification", {"href":"http://example.com"}, "text") is None
    item = normalize_resource("research_strategy", "verification", {"href":"https://archives.gov/item", "title":"Evidence archive", "body":"Source provenance"}, "text")
    assert item["verification_status"] == "unverified_lead"
    assert item["implementation_status"] == "not_approved"
    assert item["authority_hint"] == 5

def test_normalize_video_keeps_only_public_metadata():
    item = normalize_video({"id":"abc123", "title":"Test documentary", "view_count":1000, "duration":600}, "documentary")
    assert item["video_id"] == "abc123"
    assert item["views"] == 1000
    assert item["data_scope"] == "public_metadata_only_no_media_download"

def test_snapshot_deltas_calculates_only_public_view_count_change():
    old = {"videos":[{"video_id":"abc", "views":100, "observed_at":"2026-12-27T00:00:00+00:00"}]}
    new = {"videos":[{"video_id":"abc", "views":160, "title":"T", "url":"https://youtube.com/watch?v=abc", "channel":"C", "observed_at":"2026-12-28T00:00:00+00:00"}]}
    result = add_snapshot_deltas(new, old)
    assert result["snapshot_deltas"][0]["views_delta"] == 60
    assert result["snapshot_deltas"][0]["snapshot_interval_hours"] == 24.0
