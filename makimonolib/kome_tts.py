"""🌾 Text to speech from a manuscript: Markdown goes in, a WAV file comes out (24 kHz, 16-bit, mono).

The engines, their models and their reading rules are their own, delivered unchanged as folders by the recipes `kome-tts`
(Japanese only, tiny) and `mame-tts` (Japanese and English; the teacher's voice "mio" in both). See docs/browser-modules.md.
This module says how a word is read: the ruby of the manuscript (`{辛|から}い`, `{Python|/ˈpaɪθən/}`, or a `readings` table in a
TOON fence, all read by the vendored markdown.py) is what the page shows and what the voice says. It only calls the
folder's own functions in Node through `entry_module` and `call_node`; no network is used. Credits and the voices' origin:
`<recipe>.LICENSE.txt` beside the folder.
"""
from __future__ import annotations

import base64, math, re, tempfile, unicodedata
from pathlib import Path

from .browser_entry import entry_module
from .esm import call_node
from .markdown_lib import load_markdown
from .vendor_support import json_structure

VOICES = {"min": "voice-16kb.lzma", "30k": "voice-30kb.lzma", "full": "voice.lzma"}    # kome-min.tts, kome-30k.tts, kome.tts
MAME_VOICES = ("mio", "yamato", "heart", "michael")

# 🔤 International Phonetic Alphabet → the English sounds mame-tts has (CMUdict's names; a sound of another language becomes a near one).
_SOUNDS = dict(pair.split("=") for pair in (
    "aɪ=AY aʊ=AW ɔɪ=OY eɪ=EY oʊ=OW əʊ=OW ɪə=IH,R eə=EH,R ɛə=EH,R ʊə=UH,R ər=ER ɜr=ER ɜ=ER ɝ=ER ɚ=ER ɑ=AA ɒ=AA a=AA æ=AE ʌ=AH ɐ=AH ə=AX ɔ=AO "
    "o=OW e=EH ɛ=EH ɪ=IH i=IY ʊ=UH u=UW ɯ=UW y=UW ø=ER œ=ER tʃ=CH ʧ=CH tɕ=CH dʒ=JH ʤ=JH dʑ=JH b=B d=D ð=DH f=F ɸ=F ɡ=G g=G ɣ=G h=HH x=HH "
    "c\u0327=HH k=K c=K l=L ɫ=L ʎ=L,Y m=M n=N ɲ=N,Y ŋ=NG p=P ɹ=R r=R ʁ=R ʀ=R ɾ=D s=S ʃ=SH ɕ=SH t=T θ=TH v=V β=V w=W j=Y z=Z ʒ=ZH ʑ=ZH \u0303=N").split())
_SILENT = "ːˑ.‿ʰʔ\u0329\u032f"      # length, syllable and release marks: the engine sets its own lengths
_SOUND = re.compile("|".join(sorted(map(re.escape, _SOUNDS), key=len, reverse=True)))
_VOWELS = {"AA": "ア", "AE": "ア", "AH": "ア", "AX": "ア", "AO": "オー", "AW": "アウ", "AY": "アイ", "EH": "エ", "ER": "アー", "EY": "エイ", "IH": "イ",
           "IY": "イー", "OW": "オー", "OY": "オイ", "UH": "ウ", "UW": "ウー"}
# A consonant with ア イ ウ エ オ, then without a vowel after it.
_KANA = {name: row.split() for name, row in {
    "B": "バ ビ ブ ベ ボ ブ", "CH": "チャ チ チュ チェ チョ チ", "D": "ダ ディ ドゥ デ ド ド", "DH": "ザ ジ ズ ゼ ゾ ズ", "F": "ファ フィ フ フェ フォ フ",
    "G": "ガ ギ グ ゲ ゴ グ", "HH": "ハ ヒ フ ヘ ホ フ", "JH": "ジャ ジ ジュ ジェ ジョ ジ", "K": "カ キ ク ケ コ ク", "L": "ラ リ ル レ ロ ル",
    "M": "マ ミ ム メ モ ム", "N": "ナ ニ ヌ ネ ノ ン", "NG": "ンガ ンギ ング ンゲ ンゴ ング", "P": "パ ピ プ ペ ポ プ", "R": "ラ リ ル レ ロ ア",
    "S": "サ シ ス セ ソ ス", "SH": "シャ シ シュ シェ ショ シュ", "T": "タ ティ トゥ テ ト ト", "TH": "サ シ ス セ ソ ス", "V": "ヴァ ヴィ ヴ ヴェ ヴォ ヴ",
    "W": "ワ ウィ ウ ウェ ウォ ウ", "Y": "ヤ イ ユ イェ ヨ イ", "Z": "ザ ジ ズ ゼ ゾ ズ", "ZH": "ジャ ジ ジュ ジェ ジョ ジュ"}.items()}


def _sounds(ipa):
    """One pronunciation, `ˈpaɪθən`, as words of sounds: ["P", "AY1", "TH", "AX0", "N"]; 1 is the stressed vowel, 2 the second."""
    words = []
    for written in unicodedata.normalize("NFD", ipa).split():
        word, stress, at = [], 0, 0
        while at < len(written):
            if written[at] in "ˈ'ˌ":
                stress, at = 2 if written[at] == "ˌ" else 1, at + 1
            elif written[at] in _SILENT:
                at += 1
            elif found := _SOUND.match(written, at):
                for name in _SOUNDS[found[0]].split(","):
                    word.append(name + str(stress) if name in _VOWELS else name)
                    stress = 0 if name in _VOWELS else stress
                at = found.end()
            else:
                raise ValueError(f"no sound is known for {written[at]!r} in /{ipa}/")
        if not any(name[-1] in "12" for name in word):     # nothing marked: the first full vowel
            first = next((n for n, name in enumerate(word) if name[-1] == "0" and name != "AX0"), None)
            word = [name[:-1] + "1" if n == first else name for n, name in enumerate(word)]
        words.append(word)
    if not any(words):
        raise ValueError(f"no sound in /{ipa}/")
    return words


def _katakana(words):
    """The same sounds as a Japanese voice can say them: パイサン."""
    said = []
    for word in words:
        names, kana, at = [name.rstrip("012") for name in word], "", 0
        while at < len(names):
            lead, vowel, small = _KANA.get(names[at], "ア イ ウ エ オ".split()), at + (names[at] in _KANA), False
            if names[at] not in ("Y", "W") and names[vowel:vowel + 1] == ["Y"] and names[vowel + 1:vowel + 2] and names[vowel + 1] in _VOWELS:
                vowel, small = vowel + 1, True                                                  # music ミュージック
            if vowel >= len(names) or names[vowel] not in _VOWELS:                              # no vowel after it
                nasal = names[at] == "M" and names[at + 1:at + 2] in (["B"], ["P"]) or names[at] == "NG" and names[at + 1:at + 2] in (["K"], ["G"])
                kana, at = kana + ("ン" if nasal else lead[5]), at + 1
                continue
            row, rest = "アイウエオ".index((sound := _VOWELS[names[vowel]])[0]), names[vowel + 1:]
            kana += (lead[1] + "ャィュェョ"[row] if small else lead[row]) + sound[1:]
            at = vowel + 1
            if names[vowel] in ("AA", "AO") and rest[:1] == ["R"] and not (rest[1:] and rest[1] in _VOWELS):
                kana, at = kana.rstrip("ー") + "ー", at + 1                                      # car カー, more モー
            elif names[vowel] == "AO" and rest[:1] in (["N"], ["M"], ["NG"]):
                kana = kana.rstrip("ー")                                                         # on オン
            elif len(rest) == 1 and rest[0] in ("P", "T", "K", "D", "G", "CH", "JH") and names[vowel] in ("AE", "AH", "EH", "IH", "AA", "UH"):
                kana += "ッ"                                                                     # red レッド, book ブック
        said.append(kana)
    return " ".join(said)


# A text the engine refuses is an answer (`refused`); a crash of the engine stays a failure of the call. Each paragraph is its
# words in order: [as written, as the ruby reads it], or the sounds of a pronunciation. Where the engine already reads the
# words so, what is written stays, with the pitch it knows for them.
_SAME = r"""
const same = (a, b) => a.replace(/['/_]/g, '') === b.replace(/['/_]/g, '');
"""
_KOME = _SAME + r"""
export async function speak(paragraphs, speed, reading) {
    const kome = await load({voice: new Uint8Array(await readFile(new URL(input)))});
    try {
        const read = text => kome.sentences(text).map(kome.reading).join('');
        const text = paragraphs.map(([[written, said]]) => written !== said && same(read(written), read(said)) ? written : said).join('\n');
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
# One sentence is one run of the voice, so a pronounced word is spoken in the flow of the Japanese around it. Symbols of the
# voice: 1 and 2 are the ends of a sentence, 3 a word break, 5 a pause, 6 ? and 7 !; English sounds follow the Japanese ones.
_MAME = _SAME + r"""
export async function speak(paragraphs, speed, name) {
    const mame = await load(), voice = Voice.load(await readFile(new URL(input)));
    const sentences = [], readings = [];
    let ids = [], pitch = [], said = '';
    const add = (id, tone = 0) => { ids.push(id); pitch.push(tone); };
    const gap = id => { if (!ids.length) return; if (ids.at(-1) === 3) { ids.pop(); pitch.pop(); } if (!(ids.at(-1) >= 5 && ids.at(-1) <= 7)) add(id); };
    const stop = (mark = 5) => {
        if (ids.length) { gap(mark); sentences.push({ids: [1, ...ids, 2], pitch: [0, ...pitch, 0]}); readings.push(said); }
        ids = []; pitch = []; said = '';
    };
    const mark = text => /[?？]/.test(text) ? 6 : /[!！]/.test(text) ? 7 : 5;
    for (const paragraph of paragraphs) {
        paragraph.forEach((piece, at) => {
            if (piece.words) {
                for (const word of piece.words) {
                    gap(3);
                    for (const sound of word) { const vowel = /\d$/.test(sound); add(Voice.SYM.length + English.SYM.indexOf('en_' + sound.replace(/\d$/, '')), vowel ? [1, 3, 2][sound.at(-1)] : 1); }
                }
                said += (said && ' ') + piece.ipa + ' '; add(3); return;
            }
            const [written, read] = piece, text = written !== read && same(mame.kana(written), mame.kana(read)) ? written : read;
            const [lead] = text.match(/^[\s\p{P}\p{S}]*/u);
            if (/[。．！!？?]/.test(lead)) stop(mark(lead)); else if (/[、，,]/.test(lead)) gap(5);
            const plans = mame.plan(text);
            plans.forEach((plan, n) => {
                const open = n === plans.length - 1 && at < paragraph.length - 1 && !/[。．！!？?][」』）)\s]*$/.test(text), pause = /[、，,]\s*$/.test(text);
                if (open && !plan.en) plan.end = pause ? '_' : '';
                const one = Voice.encode(plan);
                one.ids.slice(1, -1).forEach((id, i) => add(id, one.pitch[i + 1]));
                said += plan.en ? plan.text : mame.kana(plan.text);
                if (!open) stop(); else if (plan.en && !pause) { ids.pop(); pitch.pop(); add(3); }
            });
        });
        stop();
    }
    if (!sentences.length) return {refused: 'nothing to read'};
    let seed = 1;       // the breath in the voice is noise from Math.random: this process seeds it, so a text always gives the same bytes
    Math.random = () => { seed = Math.imul(seed ^ seed >>> 15, 0x2c1b3c6d) + 0x6d2b79f5 | 0; return ((seed ^ seed >>> 14) >>> 0) / 2 ** 32; };
    const parts = sentences.map(one => voice.synth(one, {voice: mame.voices.indexOf(name), speed}));
    const pcm = new Float32Array(parts.reduce((length, part) => length + part.length, 0));
    let at = 0, peak = 0;
    for (const part of parts) { pcm.set(part, at); at += part.length; }
    for (const x of pcm) peak = Math.max(peak, Math.abs(x));
    if (peak > .99) for (let i = 0; i < pcm.length; i++) pcm[i] *= .99 / peak;
    return {wav: Buffer.from(wav(pcm)).toString('base64'), seconds: pcm.length / mame.sampleRate, readings: readings.map(x => x.trim())};
}
"""


def _pieces(text, english):
    """The manuscript as paragraphs of pieces for the engine, the pronounced words as sounds (`english`) or as katakana."""
    if (markdown := load_markdown()) is None:
        raise FileNotFoundError("vendor/markdown.py is required to read a manuscript aloud")
    paragraphs = []
    for runs in markdown.markdown_to_spoken(text, ruby=markdown.markdown_readings(text, json_structure()._toon())):
        pieces = [["", ""]]
        for written, reading in runs:
            ipa = reading[1:-1] if reading and re.fullmatch(r"/[^/]+/", reading) else None
            words = _sounds(ipa) if ipa else None
            if words and english:
                pieces += [{"words": words, "ipa": reading}, ["", ""]]
            else:
                pieces[-1][0] += written
                pieces[-1][1] += _katakana(words) if words else reading or written
        paragraphs.append([piece for piece in pieces if piece != ["", ""]])
    return paragraphs


def _speech(text, folder, voice=None, speed=1.0, reading=None, node=None, timeout=60, max_output_bytes=64 * 1024 * 1024):
    if not isinstance(text, str) or not text.strip():
        raise ValueError("text is a nonempty string")
    if reading is not None and (not isinstance(reading, str) or not reading.strip()):
        raise ValueError("reading is katakana such as \"シノノメサンデ'ス\", or None")
    if isinstance(speed, bool) or not isinstance(speed, (int, float)) or not (math.isfinite(speed) and 0.25 <= speed <= 4):
        raise ValueError("speed is a number from 0.25 to 4")
    if voice not in (None, *VOICES, *MAME_VOICES):
        raise ValueError("voice is one of " + ", ".join((*VOICES, *MAME_VOICES)))
    folder = Path(folder).resolve(strict=True)
    mame = (folder / "src/english.js").is_file()
    voices = MAME_VOICES if mame else tuple(VOICES)
    voice = voice or voices[0]
    if voice not in voices:
        raise ValueError("this folder's voice is one of " + ", ".join(voices))
    if mame and reading is not None:
        raise ValueError("reading is kome-tts's; write {word|reading} in the text")
    paragraphs = [[[text, text]]] if reading is not None else _pieces(text, english=mame)
    if not paragraphs:
        raise ValueError("nothing to read")
    modules = {"node:fs/promises": ("readFile",)} | ({
        (folder / "src/index.js").as_uri(): ("load", "wav"), (folder / "src/english.js").as_uri(): {"default": "English"},
        (folder / "src/chibi-tts-looped-cnn.js").as_uri(): {"default": "Voice"}} if mame else {(folder / "index.js").as_uri(): ("load", "wav")})
    data = folder / ("models/chibi-tts-looped-cnn.bin" if mame else VOICES[voice])
    with tempfile.TemporaryDirectory(prefix="makimono-tts-") as directory:
        module = Path(directory) / "speak.mjs"
        module.write_text(entry_module(modules, _MAME if mame else _KOME, data=data.as_uri()), encoding="utf-8")
        result = call_node(module, "speak", [paragraphs, speed, voice if mame else reading], node=node, timeout=timeout,
                           max_output_bytes=max_output_bytes)
    if "refused" in result:
        raise ValueError(f"{'mame' if mame else 'kome'}-tts cannot read this text: " + result["refused"])
    return base64.b64decode(result["wav"], validate=True), result["seconds"], result["readings"]


def japanese_speech_wav(text, folder, **options) -> bytes:
    """The WAV file of a Markdown text, read by the kome-tts or mame-tts folder its recipe delivered.

    A word is read as its ruby says: kana (`{辛|から}い`), or a pronunciation between slashes (`{Python|/ˈpaɪθən/}`), written in
    the sentence or once in a `readings[n]{text,reading}:` TOON fence. mame-tts says a pronunciation with English sounds;
    kome-tts, which has none, says the nearest katakana.

    Options: voice, for kome-tts "min" (15.8 KB, the default), "30k" or "full" (58.9 KB), for mame-tts "mio" (the default),
    "yamato", "heart" or "michael"; speed 0.25 to 4; reading (kome-tts), the whole text's katakana with ' where the pitch
    falls, / between phrases and _ for a pause; node; timeout in seconds. Raises ValueError for a text without anything to
    read, with letters it has no reading for, with a sign no sound is known for, or with a sentence too long for the engine
    (end sentences with 。).
    """
    return _speech(text, folder, **options)[0]


def save_japanese_speech(text, folder, target, **options) -> dict:
    """Write that WAV file to `target` and return plain data (Node: py_launch.cjs `call()`): path, bytes, seconds, readings."""
    wav, seconds, readings = _speech(text, folder, **options)
    target = Path(target)
    target.write_bytes(wav)
    return {"path": str(target), "bytes": len(wav), "seconds": seconds, "readings": readings}
