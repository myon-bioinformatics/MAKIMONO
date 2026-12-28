"""🌾 Japanese text to speech with kome-tts: a text goes in, a WAV file comes out (24 kHz, 16-bit, mono, the voice "mio").

The engine, its models and its reading rules are kome-tts's own, delivered unchanged as one folder by the `kome-tts` recipe
(docs/browser-modules.md). This module only calls that folder's `load` / `wav` in Node through `entry_module` and
`call_node`; no network is used. Credits and the voice's origin: `kome-tts.LICENSE.txt` beside the folder.
"""
from __future__ import annotations

import base64, math, tempfile
from pathlib import Path

from .browser_entry import entry_module
from .esm import call_node

VOICES = {"min": "voice-16kb.lzma", "30k": "voice-30kb.lzma", "full": "voice.lzma"}    # kome-min.tts, kome-30k.tts, kome.tts
# A text the engine refuses is an answer (`refused`); a crash of the engine stays a failure of the call.
_SPEAK = """
export async function speak(text, speed, reading) {
    const kome = await load({voice: new Uint8Array(await readFile(new URL(input)))});
    try {
        const readings = reading === null ? kome.sentences(text).map(kome.reading) : [reading];
        const pcm = reading === null ? kome.speak(text, {speed}) : kome.say(text, {speed, reading}).pcm;
        if (!pcm.length) return {refused: 'nothing to read'};
        return {wav: Buffer.from(wav(pcm)).toString('base64'), seconds: pcm.length / kome.sampleRate, readings};
    } catch (error) {
        if (error instanceof WebAssembly.RuntimeError) throw error;
        return {refused: error.message};
    }
}
"""


def _speech(text, folder, voice="min", speed=1.0, reading=None, node=None, timeout=60, max_output_bytes=64 * 1024 * 1024):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text is a nonempty string")
    if reading is not None and (not isinstance(reading, str) or not reading.strip()):
        raise ValueError("reading is katakana such as \"シノノメサンデ'ス\", or None")
    if voice not in VOICES:
        raise ValueError("voice is one of " + ", ".join(VOICES))
    if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not (math.isfinite(speed) and 0.25 <= speed <= 4):
        raise ValueError("speed is a number from 0.25 to 4")
    folder = Path(folder).resolve(strict=True)
    entry = entry_module({(folder / "index.js").as_uri(): ("load", "wav"), "node:fs/promises": ("readFile",)}, _SPEAK,
                         data=(folder / VOICES[voice]).as_uri())
    with tempfile.TemporaryDirectory(prefix="makimono-kome-tts-") as directory:
        module = Path(directory) / "speak.mjs"
        module.write_text(entry, encoding="utf-8")
        result = call_node(module, "speak", [text, speed, reading], node=node, timeout=timeout,
                           max_output_bytes=max_output_bytes)
    if "refused" in result:
        raise ValueError("kome-tts cannot read this text: " + result["refused"])
    return base64.b64decode(result["wav"], validate=True), result["seconds"], result["readings"]


def japanese_speech_wav(text, folder, **options) -> bytes:
    """The WAV file of a Japanese text, read by the kome-tts folder the recipe delivered.

    Options: voice "min" (15.8 KB), "30k" or "full" (58.9 KB); speed 0.25 to 4; reading, the whole text's katakana with
    ' where the pitch falls, / between phrases and _ for a pause, to correct a misread name; node; timeout in seconds.
    Raises ValueError for a text without anything to read, with letters it has no reading for, or with a sentence
    too long for the engine (end sentences with 。).
    """
    return _speech(text, folder, **options)[0]


def save_japanese_speech(text, folder, target, **options) -> dict:
    """Write that WAV file to `target` and return plain data (Node: py_launch.cjs `call()`): path, bytes, seconds, readings."""
    wav, seconds, readings = _speech(text, folder, **options)
    target = Path(target)
    target.write_bytes(wav)
    return {"path": str(target), "bytes": len(wav), "seconds": seconds, "readings": readings}
