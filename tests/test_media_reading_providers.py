"""Optional real-provider integration for saved media observations.

Expose reviewed SSIS and TalkCompress checkouts on PYTHONPATH to run the
corresponding cases. Missing optional providers are explicit skips; an available
provider that cannot import or execute fails. No network, models or new vendor
files are needed. CCCC uses MAKIMONO's already adopted byte-storage provider.
"""
from __future__ import annotations

import copy, hashlib, importlib.util, json, random, string, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

from makimono import default_registry, read_media
from makimonolib._cacherecycle import BinaryCache, IntegrityError


URL = "https://www.youtube.com/shorts/AbCdEfGh_12"
HAS_SSIS = importlib.util.find_spec("ssislib") is not None
HAS_TALKCOMPRESS = importlib.util.find_spec("talkcompress") is not None


class OfflineProviderTest(unittest.TestCase):
    def setUp(self):
        for target in ("socket.socket.connect", "socket.create_connection"):
            blocked = patch(target, side_effect=AssertionError("saved media must remain offline"))
            blocked.start()
            self.addCleanup(blocked.stop)


@unittest.skipUnless(HAS_SSIS, "optional SSIS checkout is not available on PYTHONPATH")
class MediaWaveProviderTests(OfflineProviderTest):
    def test_real_stereo_selection_preserves_original_times_and_silent_visuals(self):
        # Downmixing these opposite-phase channels first would erase the signal.
        channel = [0.0] * 10 + [0.5] * 10 + [0.0] * 10 + [0.25] * 10
        wave = {"samples": [channel, [-value for value in channel]], "sample_rate": 10}
        items = [
            {"kind": "image_text", "text": "無音区間の注意書き", "start_s": 0, "end_s": 1},
            {"kind": "transcript", "text": "最初の字幕", "start_s": 1, "end_s": 2},
            {"kind": "visual_observation", "text": "無音区間で図が変わる", "start_s": 2, "end_s": 3},
            {"kind": "transcript", "text": "次の字幕", "start_s": 3, "end_s": 4},
        ]
        original_wave, original_items = copy.deepcopy(wave), copy.deepcopy(items)
        report = default_registry().invoke("media", "read", {
            "url": URL, "items": items, "wave": wave,
        })["data"]
        audio = report["audio"]
        self.assertEqual(audio["silence"], [
            {"start": 0, "end": 10, "start_s": 0.0, "end_s": 1.0},
            {"start": 20, "end": 30, "start_s": 2.0, "end_s": 3.0},
        ])
        self.assertEqual(audio["sounding"], [
            {"start": 10, "end": 20, "start_s": 1.0, "end_s": 2.0},
            {"start": 30, "end": 40, "start_s": 3.0, "end_s": 4.0},
        ])
        self.assertEqual((audio["sample_rate"], audio["frames"]), (10, 40))
        self.assertEqual((audio["selected_frames"], audio["selected_seconds"], audio["total_seconds"]),
                         (20, 2.0, 4.0))
        self.assertIs(audio["selection_only"], True)
        self.assertEqual([record["text"] for record in report["records"]],
                         [item["text"] for item in items])
        for item in items:
            self.assertIn(item["text"], report["reading_text"])
        self.assertEqual((wave, items), (original_wave, original_items))
        self.assertIs(report["model_inference_performed"], False)

    def test_complete_silence_does_not_claim_transcription_or_remove_image_text(self):
        report = read_media(URL, wave={"samples": [[0.0] * 20], "sample_rate": 10},
                            items=[{"kind": "image_text", "text": "字幕ではなく画面の文字"}])
        self.assertEqual(report["audio"]["sounding"], [])
        self.assertEqual(report["audio"]["selected_frames"], 0)
        self.assertEqual(report["audio"]["selected_seconds"], 0.0)
        self.assertEqual(report["audio"]["total_seconds"], 2.0)
        self.assertEqual(report["coverage"]["transcript"], "not_observed")
        self.assertEqual(report["coverage"]["image_text"], "observed")
        self.assertIn("字幕ではなく画面の文字", report["reading_text"])

    def test_wave_content_and_selection_options_bind_request_identity(self):
        wave = {"samples": [[0.0, 0.1, 0.2, 0.0]], "sample_rate": 10}
        original = read_media(URL, wave=wave)["request_sha256"]
        variants = [
            {**wave, "samples": [[0.0, 0.1, 0.3, 0.0]]},
            {**wave, "sample_rate": 20},
            {**wave, "threshold": -20.0},
            {**wave, "min_duration": 0.2},
        ]
        for changed in variants:
            with self.subTest(changed=changed):
                self.assertNotEqual(read_media(URL, wave=changed)["request_sha256"], original)
        self.assertEqual(read_media(URL, wave=copy.deepcopy(wave))["request_sha256"], original)

    def test_real_provider_invalid_samples_are_rejected(self):
        for samples in ([], [[0.0], []], [[float("nan")]], [[float("inf")]], [[True]], [[10 ** 400]]):
            with self.subTest(samples=samples), self.assertRaises((TypeError, ValueError)):
                read_media(URL, wave={"samples": samples, "sample_rate": 10})

    def test_many_short_intervals_are_bounded_even_for_small_pcm_inputs(self):
        with self.assertRaises(ValueError):
            read_media(URL, wave={"samples": [[0.0, 0.5] * 2001],
                                  "sample_rate": 10, "min_duration": 0})


@unittest.skipUnless(HAS_TALKCOMPRESS, "optional TalkCompress checkout is not available on PYTHONPATH")
class MediaTransportProviderTests(OfflineProviderTest):
    def test_small_result_uses_raw_fallback_and_preserves_evidence(self):
        report = read_media(URL, items=[{"kind": "post_text", "text": "10 mg ではない。"}], pack=True)
        transport = report["transport"]
        raw = json.dumps({key: value for key, value in report.items() if key != "transport"},
                         sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
        self.assertEqual(transport["raw_bytes"], len(raw))
        self.assertEqual(transport["raw_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(transport["report"]["status"], "no_saving")
        self.assertIsNone(transport["packet"])
        self.assertEqual(report["records"][0]["text"], "10 mg ではない。")

    def test_complete_packet_roundtrip_through_existing_verified_storage(self):
        import talkcompress

        # Repeat a full lexical value beyond DEFLATE's window. This exercises a
        # profitable real packet, not a mocked claim that every post compresses.
        rng = random.Random(42)
        alphabet = string.ascii_letters + string.digits
        shared = "共通🙂~0;" + "".join(rng.choices(alphabet, k=8000))
        fillers = ["".join(rng.choices(alphabet, k=35000)) for _ in range(3)]
        items = [
            {"kind": "post_text", "text": shared},
            {"kind": "transcript", "text": fillers[0]},
            {"kind": "image_text", "text": shared},
            {"kind": "visual_observation", "text": fillers[1]},
            {"kind": "audio_observation", "text": shared},
            {"kind": "metadata", "text": fillers[2]},
            {"kind": "transcript", "text": shared},
        ]
        report = read_media(URL, items=items, max_chars=30, pack=True)
        transport = report["transport"]
        self.assertEqual(transport["report"]["status"], "verified_packet")
        packet = transport["packet"].encode("utf-8")
        raw = json.dumps({key: value for key, value in report.items() if key != "transport"},
                         sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
        self.assertEqual(transport["packet_bytes"], len(packet))
        self.assertLess(len(packet), len(raw))
        self.assertEqual(transport["raw_bytes"], len(raw))
        self.assertEqual(transport["raw_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertEqual(talkcompress.unpack_json(packet), raw)

        # The digest is observed from the actual packet before storage, rather
        # than accepted from a mutable cache header on restoration.
        digest = hashlib.sha256(packet).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            cache = BinaryCache(directory)
            cache[report["request_sha256"]] = packet
            restored = cache.restore_verified(report["request_sha256"], sha256=digest, size=len(packet))
            self.assertEqual(talkcompress.unpack_json(restored), raw)
            path = Path(directory) / (report["request_sha256"] + ".ccz")
            path.write_bytes(path.read_bytes()[:-1])
            with self.assertRaises(IntegrityError):
                cache.restore_verified(report["request_sha256"], sha256=digest, size=len(packet))


class MediaStoredEvidenceTests(OfflineProviderTest):
    def test_verified_raw_result_can_be_reused_without_optional_providers(self):
        items = [{"kind": "transcript", "text": "値は 100、10 ではない。", "start_s": 1, "end_s": 2}]
        report = read_media(URL, items=items)
        raw = json.dumps(report, sort_keys=True, ensure_ascii=False, separators=(",", ":"),
                         allow_nan=False).encode("utf-8")
        digest = hashlib.sha256(raw).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            cache = BinaryCache(directory)
            cache[report["request_sha256"]] = raw
            self.assertEqual(json.loads(cache.restore_verified(
                report["request_sha256"], sha256=digest, size=len(raw))), report)
            with self.assertRaises(IntegrityError):
                cache.restore_verified(report["request_sha256"], sha256="0" * 64, size=len(raw))
            changed = read_media(URL, items=[{**items[0], "text": "値は 10、100 ではない。"}])
            self.assertNotEqual(changed["request_sha256"], report["request_sha256"])
            self.assertNotIn(changed["request_sha256"], cache)


if __name__ == "__main__":
    unittest.main()
