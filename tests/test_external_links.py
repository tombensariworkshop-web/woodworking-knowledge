"""Protect the link audit from Markdown parsing and HEAD-only false failures."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_external_links as checker


class ExternalLinkTests(unittest.TestCase):
    def test_nested_llms_files_are_checked_without_build_copies(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("llms.txt", "integrations/site/llms.txt", "_site/llms.txt", "guide.md"):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("https://example.com")
            with patch.object(checker, "ROOT", root):
                self.assertEqual(
                    {p.relative_to(root).as_posix() for p in checker.source_files()},
                    {"llms.txt", "integrations/site/llms.txt", "guide.md"},
                )

    def test_backticks_do_not_become_part_of_urls(self):
        self.assertEqual(
            checker.URL_RE.findall("Read `https://example.com/sitemap.xml` and [the page](https://example.com/guide)."),
            ["https://example.com/sitemap.xml", "https://example.com/guide"],
        )

    def test_head_rejection_is_confirmed_with_get(self):
        with patch.object(checker, "request", side_effect=[HTTPError("https://example.com", 404, "HEAD rejected", {}, None), 200]) as request:
            self.assertEqual(checker.check("https://example.com", 1, 0), ("ok", "200"))
            self.assertEqual([call.args[1] for call in request.call_args_list], ["HEAD", "GET"])

    def test_get_recovers_from_inconclusive_head(self):
        for error in (HTTPError("https://example.com", 403, "Forbidden", {}, None),
                      HTTPError("https://example.com", 503, "Unavailable", {}, None),
                      TimeoutError("timed out")):
            with self.subTest(error=error), patch.object(checker, "request", side_effect=[error, 200]):
                self.assertEqual(checker.check("https://example.com", 1, 0), ("ok", "200"))

    def test_confirmed_missing_page_is_a_failure(self):
        error = HTTPError("https://example.com", 404, "Missing", {}, None)
        with patch.object(checker, "request", side_effect=[error, error]):
            self.assertEqual(checker.check("https://example.com", 1, 0), ("failed", "HTTP 404"))


if __name__ == "__main__":
    unittest.main()
