import json
import tempfile
import unittest
from pathlib import Path

from tools.research_inbox import (
    PageParser, _urls, canonical_url, parse_issue_body,
    github_attachment_url, extract_github_attachment_urls, sniff_attachment_kind, process_issue,
)


class ResearchInboxParsingTests(unittest.TestCase):
    def test_issue_form_sections_are_parsed_by_heading(self):
        fields = parse_issue_body(
            "<!-- research-inbox -->\n"
            "### Material type\nCompetitor YouTube channel\n"
            "### Public source URL(s)\nhttps://www.youtube.com/@sample\n"
            "### What caught your attention?\nStrong visual storytelling\n"
        )
        self.assertEqual(fields["material type"], "Competitor YouTube channel")
        self.assertIn("youtube.com/@sample", fields["public source url(s)"])
        self.assertEqual(fields["what caught your attention?"], "Strong visual storytelling")

    def test_url_collection_deduplicates_and_strips_tracking(self):
        fields = {
            "public source url(s)": "https://example.com/story?utm_source=test\nhttps://example.com/story",
            "competitor channel url": "https://www.youtube.com/@sample",
            "extra video or material urls": "",
        }
        urls = _urls(fields)
        self.assertEqual(len(urls), 2)
        self.assertTrue(all("utm_source" not in item for item in urls))

    def test_private_urls_credentials_and_custom_ports_are_rejected(self):
        for value in (
            "http://127.0.0.1/admin",
            "http://10.0.0.2/file",
            "https://user:pass@example.com/",
            "https://example.com:8443/private",
            "file:///etc/passwd",
        ):
            with self.subTest(value=value):
                self.assertIsNone(canonical_url(value))

    def test_public_http_and_https_urls_are_normalized(self):
        self.assertEqual(canonical_url("https://www.example.com/a?gclid=abc"), "https://example.com/a")
        self.assertEqual(canonical_url("http://example.com/a"), "http://example.com/a")

    def test_page_parser_ignores_script_and_extracts_title_and_text(self):
        parser = PageParser()
        parser.feed(
            '<html><head><title>Example Article</title>'
            '<meta property="article:published_time" content="2026-01-02"></head>'
            '<body><nav>Navigation</nav><p>First reported paragraph.</p>'
            '<script>ignore this fake text</script><p>Second paragraph.</p></body></html>'
        )
        self.assertIn("Example Article", " ".join(parser.title))
        self.assertEqual(parser.meta["article:published_time"], "2026-01-02")
        self.assertIn("First reported paragraph.", " ".join(parser.parts))
        self.assertNotIn("ignore this fake text", " ".join(parser.parts))


    def test_only_github_public_issue_attachment_urls_are_accepted(self):
        valid = "https://github.com/user-attachments/assets/ab12cd34-ef56"
        self.assertEqual(github_attachment_url(valid), valid)
        self.assertIsNone(github_attachment_url("https://example.com/private.pdf"))
        self.assertIsNone(github_attachment_url("http://github.com/user-attachments/assets/id"))
        self.assertIsNone(github_attachment_url("https://github.com/some-user/private.pdf"))
        self.assertIsNone(github_attachment_url("https://github.com:8443/user-attachments/assets/id"))
        self.assertIsNone(github_attachment_url("https://github.com/user-attachments/assets/../secret"))

    def test_only_repository_owner_comments_supply_attachment_urls(self):
        first = "https://github.com/user-attachments/assets/ab12cd34"
        second = "https://github.com/user-attachments/files/ef56/report.pdf"
        comments = [
            {"user": {"login": "briankuriah237-bit"},
             "body": f"![reference]({first})\n[PDF attachment]({second})"},
            {"user": {"login": "another-user"},
             "body": "https://github.com/user-attachments/assets/not-owner"},
            {"user": {"login": "github-actions[bot]"},
             "body": "https://github.com/user-attachments/assets/bot-upload"},
        ]
        self.assertEqual(extract_github_attachment_urls(comments, "briankuriah237-bit"), [first, second])
        self.assertEqual(extract_github_attachment_urls(comments, ""), [])

    def test_attachment_file_signatures_are_checked(self):
        self.assertEqual(sniff_attachment_kind(b"%PDF-1.7\n", "application/octet-stream", "scan.bin"), "pdf")
        self.assertEqual(sniff_attachment_kind(b"\x89PNG\r\n\x1a\nrest", "application/octet-stream", "upload.bin"), "image")
        self.assertEqual(sniff_attachment_kind(b"not a real image", "application/octet-stream", "fake.png"), "")


    def test_attachment_only_request_waits_without_calling_openai(self):
        with tempfile.TemporaryDirectory() as tmp:
            event_path = Path(tmp) / "event.json"
            event_path.write_text(json.dumps({
                "issue": {
                    "number": 47,
                    "body": "<!-- research-inbox -->\n### Material type\nPDF or image attachment (upload after submitting)\n### Public source URL(s)\n_No response_",
                },
                "comments": [],
                "repository_owner": "briankuriah237-bit",
            }), encoding="utf-8")
            result = process_issue(event_path, Path(tmp) / "reports")
            self.assertEqual(result["status"], "awaiting_attachment")
            self.assertIsNone(result["openai_usage"])
            report = (Path(tmp) / "reports" / "47" / "assessment.md").read_text(encoding="utf-8")
            self.assertIn("drag a PDF or image", report)


if __name__ == "__main__":
    unittest.main()
