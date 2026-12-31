"""Non-speaking offline tone fixture through the actual common voice facade."""
import base64
import hashlib
import io
from pathlib import Path
import shutil
import tempfile
import unittest
import wave

from makimonolib.esm import call_node
from makimonolib.kome_tts import VOICES, voice_module


class TestToneSpeechFixture(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="makimono-test-tone-")
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        engine = root / "fixture-tone"
        engine.mkdir()
        shutil.copyfile(Path(__file__).with_name("fixtures") / "tone_speech_engine.mjs", engine / "index.js")
        (engine / "package.json").write_text('{"type":"module"}', encoding="utf-8")
        for filename in VOICES.values():
            (engine / filename).write_bytes(b"TEST TONE ONLY; no voice model")
        self.module = root / "voice.mjs"
        self.module.write_text(voice_module(kome="./fixture-tone/") + """
export async function speakJson(...args) {
    const result = await speak(...args);
    return result.wav ? {...result, wav: Buffer.from(result.wav).toString('base64')} : result;
}
""", encoding="utf-8")

    def speak(self, paragraphs, **options):
        return call_node(self.module, "speakJson", [paragraphs, {"engine": "kome", "speed": 1, **options}])

    @staticmethod
    def pcm(result):
        data = base64.b64decode(result["wav"], validate=True)
        with wave.open(io.BytesIO(data)) as reader:
            assert (reader.getframerate(), reader.getsampwidth(), reader.getnchannels()) == (24000, 2, 1)
            assert result["seconds"] == reader.getnframes() / 24000
            pcm = reader.readframes(reader.getnframes())
        assert len(data) == 44 + len(pcm)
        return data, pcm

    def test_repeat_and_select_segments(self):
        a, b = [["あ 。", None]], [["A😀", None]]
        full = self.speak([a, b])
        original, pcm = self.pcm(full)
        first, second = self.pcm(self.speak([a]))[1], self.pcm(self.speak([b]))[1]
        self.assertEqual(len(first), 3 * 2400 * 2)
        self.assertEqual(len(second), 2 * 2400 * 2)
        self.assertEqual(pcm, first + bytes(4800 * 2) + second)
        self.assertEqual(first[2400 * 2:4800 * 2], bytes(2400 * 2))
        self.assertTrue(any(first[:4800]))
        self.assertTrue(any(first[9600:9632]))
        self.assertEqual(first[9632:], bytes(len(first) - 9632))
        self.assertEqual(full["skipped"], 0)
        self.assertEqual(full["readings"], ["あ 。", "A😀"])  # identity only
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         "f9618f72266896a45cf3785a6dc5ed50a81050a849b3b6cd4e7635d49fc9cdb7")
        self.assertEqual(hashlib.sha256(original).hexdigest(),
                         hashlib.sha256(self.pcm(self.speak([a, b]))[0]).hexdigest())
        self.assertNotEqual(original, self.pcm(self.speak([[["い 。", None]], b]))[0])

    def test_speed_and_empty_invalid(self):
        segment = [[["ABC", None]]]
        for speed, expected in ((.25, 1.2), (1, .3), (2, .15), (4, .075)):
            with self.subTest(speed=speed):
                result = self.speak(segment, speed=speed)
                self.pcm(result)
                self.assertEqual(result["seconds"], expected)
        for paragraphs in ([], [[["   ", None]]], [[[chr(0), None]]], [[["x" * 65, None]]]):
            with self.subTest(paragraphs=paragraphs):
                self.assertIn("refused", self.speak(paragraphs))
        refused = self.speak([[["x" * 65, None]], [["A", None]]], skip=True)
        self.assertEqual(refused["skipped"], 1)
        self.assertEqual(self.pcm(refused)[1], self.pcm(self.speak([[["A", None]]]))[1])
        self.assertIn("refused", self.speak(segment, engine="remote"))
        for wrong in (True, 0.1, 5):
            with self.subTest(speed=wrong):
                self.assertIn("refused", self.speak(segment, speed=wrong))
