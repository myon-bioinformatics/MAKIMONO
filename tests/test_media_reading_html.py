"""Saved HTML integration with the real optional BlueProbe content observer.

Place a reviewed BlueProbe checkout on PYTHONPATH. Missing BlueProbe is an
explicit skip; an installed provider with missing or broken capabilities fails.
"""
from __future__ import annotations

import copy, hashlib, importlib.util, unittest
from unittest.mock import patch

from makimono import make_snapshot, read_media


URL = "https://www.instagram.com/reel/AbCd_123-xy/"
HAS_BLUEPROBE = importlib.util.find_spec("blueprobe") is not None


@unittest.skipUnless(HAS_BLUEPROBE, "optional BlueProbe checkout is not available on PYTHONPATH")
class MediaHtmlProviderTests(unittest.TestCase):
    def setUp(self):
        import blueprobe

        self.probe = blueprobe
        for target in ("socket.socket.connect", "socket.create_connection"):
            blocked = patch(target, side_effect=AssertionError("saved HTML must remain offline"))
            blocked.start()
            self.addCleanup(blocked.stop)

    def test_body_and_image_alt_keep_distinct_kinds_and_original_source_hash(self):
        html = ('<head><title>題名</title></head><body><nav>共有ボタン</nav>'
                '<article><p>効果はありません。１０ mg、🧪。</p>'
                '<img src="picture.jpg" alt="投稿者が書いた代替説明">'
                '<p hidden>非表示の文字</p><script>fetch("/private")</script>'
                '</article><footer>サイト情報</footer></body>')
        snapshot = make_snapshot(html, URL, fetched_at="2026-12-12T18:00:00Z")
        original = copy.deepcopy(snapshot)
        report = read_media(URL, snapshot=snapshot)
        self.assertEqual(snapshot, original)
        self.assertEqual([(row["kind"], row["text"]) for row in report["records"]], [
            ("metadata", "題名"), ("post_text", "効果はありません。１０ mg、🧪。"),
            ("image_alt", "投稿者が書いた代替説明"),
        ])
        self.assertEqual(report["coverage"]["post_text"], "observed")
        self.assertEqual(report["coverage"]["image_alt"], "observed")
        for kind in ("image_text", "visual_observation", "transcript", "audio_observation"):
            self.assertEqual(report["coverage"][kind], "not_observed")
        digest = hashlib.sha256(html.encode("utf-8")).hexdigest()
        for row in report["records"]:
            self.assertEqual(row["references"][0]["snapshot_sha256"], digest)
        self.assertEqual(report["html_observation"]["source_sha256"], digest)
        self.assertEqual(report["html_observation"]["snapshot"]["content_sha256"], digest)
        self.assertEqual(report["html_observation"]["snapshot"]["fetched_at"], original["fetched_at"])
        self.assertFalse(report["model_inference_performed"])

    def test_metadata_without_body_is_partial_and_does_not_become_speech(self):
        html = ('<head><title>動画のタイトル</title>'
                '<meta property="og:description" content="内容の紹介"></head>'
                '<body><script>unobserved()</script></body>')
        report = read_media(URL, snapshot=make_snapshot(html, URL))
        self.assertEqual(report["status"], "partial")
        self.assertEqual(report["coverage"]["metadata"], "observed")
        self.assertTrue(all(row["kind"] == "metadata" for row in report["records"]))
        for kind in ("post_text", "transcript", "image_text", "visual_observation", "audio_observation"):
            self.assertEqual(report["coverage"][kind], "not_observed")
        self.assertFalse(report["html_observation"]["complete"])

    def test_track_declaration_remains_unread_and_does_not_claim_a_transcript(self):
        html = ('<article><video src="clip.mp4"><track kind="captions" src="clip.vtt" srclang="ja">'
                'このブラウザは未対応です</video></article>')
        report = read_media(URL, snapshot=make_snapshot(html, URL))
        self.assertEqual(report["status"], "not_observed")
        self.assertEqual(report["records"], [])
        self.assertEqual(report["reading_text"], "")
        self.assertEqual(set(report["coverage"].values()), {"not_observed"})
        media = report["html_observation"]["media"]
        self.assertEqual([row["tag"] for row in media], ["video", "track"])
        self.assertEqual(media[1]["media_kind"], "captions")
        self.assertEqual(media[1]["src"], "clip.vtt")
        self.assertTrue(all(row["status"] == "declared" for row in media))

    def test_one_parse_per_read_and_selector_changes_preserve_the_same_snapshot(self):
        html = '<main><section id="one"><p>一番目</p></section><section id="two"><p>二番目</p></section></main>'
        snapshot = make_snapshot(html, URL)
        reports = []
        original_tree = self.probe.HtmlTree
        for selector, text in (("#one", "一番目"), ("#two", "二番目")):
            with self.subTest(selector=selector), patch.object(self.probe, "HtmlTree", wraps=original_tree) as parser:
                report = read_media(URL, snapshot=snapshot, selector=selector)
                parser.assert_called_once_with(html)
                self.assertEqual([row["text"] for row in report["records"]], [text])
                self.assertEqual(report["html_observation"]["scope_strategy"], "selector")
                self.assertEqual(report["html_observation"]["scope_count"], 1)
                reports.append(report)
        self.assertEqual(reports[0]["html_observation"]["source_sha256"], reports[1]["html_observation"]["source_sha256"])
        self.assertNotEqual(reports[0]["request_sha256"], reports[1]["request_sha256"])

    def test_missing_selector_cannot_fall_back_to_unselected_content(self):
        snapshot = make_snapshot("<main><p>選択していない本文</p></main>", URL)
        report = read_media(URL, snapshot=snapshot, selector="#missing")
        self.assertEqual(report["status"], "not_observed")
        self.assertEqual(report["records"], [])
        self.assertEqual(report["html_observation"]["status"], "selector_missing")
        self.assertFalse(report["html_observation"]["complete"])
        with self.assertRaises(ValueError):
            read_media(URL, snapshot=snapshot, selector="p:hover")

    def test_exact_duplicates_from_multiple_scopes_keep_all_dom_references(self):
        html = '<article id="first"><p>同じ引用。</p></article><article id="second"><p>同じ引用。</p></article>'
        report = read_media(URL, snapshot=make_snapshot(html, URL))
        self.assertEqual(len(report["records"]), 1)
        row = report["records"][0]
        self.assertEqual((row["kind"], row["text"]), ("post_text", "同じ引用。"))
        self.assertEqual(len(row["references"]), 2)
        self.assertEqual(len({ref["node"] for ref in row["references"]}), 2)
        self.assertEqual(len({ref["scope"] for ref in row["references"]}), 2)
        self.assertEqual(len({ref["snapshot_sha256"] for ref in row["references"]}), 1)
        self.assertEqual(report["html_observation"]["scope_count"], 2)

    def test_supplied_text_and_saved_html_keep_both_provenance_routes(self):
        html = '<article><p>同じ本文。</p></article>'
        report = read_media(URL, snapshot=make_snapshot(html, URL),
                            items=[{"kind": "post_text", "text": "同じ本文。", "ref": "provided-caption"}])
        self.assertEqual(len(report["records"]), 1)
        refs = report["records"][0]["references"]
        self.assertEqual(refs[0], {"item": 0, "ref": "provided-caption"})
        self.assertEqual(refs[1]["snapshot_sha256"], hashlib.sha256(html.encode()).hexdigest())
        self.assertIn("node", refs[1])
        self.assertIn("scope", refs[1])

    def test_tampering_or_mismatched_url_fails_before_html_is_observed(self):
        snapshot = make_snapshot("<article>原文</article>", URL)
        changed = {**snapshot, "html": "<article>改変</article>"}
        wrong_url = make_snapshot(snapshot["html"], "https://example.test/different-post")
        with patch.object(self.probe.content, "observe", side_effect=AssertionError("invalid snapshot reached provider")):
            for invalid in (changed, wrong_url, {**snapshot, "schema": "unexpected/1"}):
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    read_media(URL, snapshot=invalid)

    def test_original_html_identity_changes_even_if_extracted_text_matches(self):
        first = read_media(URL, snapshot=make_snapshot("<article><p>原文</p></article>", URL))
        second = read_media(URL, snapshot=make_snapshot('<article id="changed"><p>原文</p></article>', URL))
        self.assertEqual(first["reading_text"], second["reading_text"])
        self.assertNotEqual(first["request_sha256"], second["request_sha256"])
        self.assertNotEqual(first["html_observation"]["source_sha256"], second["html_observation"]["source_sha256"])


if __name__ == "__main__":
    unittest.main()
