import unittest

from tools.research_inbox import ArticleParser, _field, _urls, canonical_url, parse_issue_body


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
        parser = ArticleParser()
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


if __name__ == "__main__":
    unittest.main()
