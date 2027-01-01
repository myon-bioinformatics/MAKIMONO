"""🌾 Text to speech from a manuscript: Markdown goes in, a WAV file comes out (24 kHz, 16-bit, mono).

The engines, their models and their reading rules are their own, delivered unchanged as folders by the recipes `kome-tts`
(Japanese only, tiny) and `mame-tts` (Japanese and English; the teacher's voice "mio" in both). See docs/browser-modules.md.
What is here is how a word is read: the ruby of the manuscript (`{辛|から}い`, `{Python|/ˈpaɪθən/}`, or a `readings` table in a
TOON fence, all read by the vendored markdown.py) is what the page shows and what the voice says. `voice_module` is that, as one
ES module for a page and for Node alike; it opens an engine's folder on the first text that needs it. Credits and the voices'
origin: `<recipe>.LICENSE.txt` beside the folder.
"""
from __future__ import annotations

import base64, json, math, tempfile
from pathlib import Path

VOICES = {"min": "voice-16kb.lzma", "30k": "voice-30kb.lzma", "full": "voice.lzma"}    # kome-min.tts, kome-30k.tts, kome.tts
# The existing model ABI uses these ids. Kome's three files are size choices for Mio, not three speakers.
_MAME_VOICE_LANGUAGES = {"mio": ("ja", "en"), "yamato": ("ja", "en"), "heart": ("en",), "michael": ("en",)}
MAME_VOICES = tuple(_MAME_VOICE_LANGUAGES)


def speech_voice_catalogue() -> list[dict]:
    """Metadata of the adopted WAV-producing voices, without loading models.

    Languages describe the voices' training scope, not a promise of pronunciation quality.
    Read-aloud synthesis is not phoneme/score-driven singing or a transposition control.
    See the existing recipe notices and docs/browser-modules.md for usage conditions.
    ``credit`` and ``source_url`` let a consumer carry the attribution and the
    pinned upstream terms into finished-work metadata or a manuscript without
    inventing its own catalogue; they are not a promise that no other credit
    applies to a particular work.
    """
    return [dict(id=f"mame:{voice}", engine="mame", voice=voice, label=voice.title(),
                 languages=list(languages), speech=True, wav=True, singing=False, pitch=False,
                 license_file="mame-tts.LICENSE.txt",
                 credit="mame-tts (Apache-2.0); keep mame-tts.LICENSE.txt with the delivered folder",
                 source_url="https://github.com/shunmoridev/mame-tts/tree/f44c29d238e4d8ee122990a276c34e3d9fbbbfb8")
            for voice, languages in _MAME_VOICE_LANGUAGES.items()]


_VOICE = r"""
// 🔤 International Phonetic Alphabet → the English sounds mame-tts has (CMUdict's names; a sound of another language becomes a near one).
const SOUNDS = Object.fromEntries(('aɪ=AY aʊ=AW ɔɪ=OY eɪ=EY oʊ=OW əʊ=OW ɪə=IH,R eə=EH,R ɛə=EH,R ʊə=UH,R ər=ER ɜr=ER ɜ=ER ɝ=ER ɚ=ER ɑ=AA ɒ=AA a=AA æ=AE ʌ=AH ɐ=AH ə=AX ɔ=AO '
    + 'o=OW e=EH ɛ=EH ɪ=IH i=IY ʊ=UH u=UW ɯ=UW y=UW ø=ER œ=ER tʃ=CH ʧ=CH tɕ=CH dʒ=JH ʤ=JH dʑ=JH b=B d=D ð=DH f=F ɸ=F ɡ=G g=G ɣ=G h=HH x=HH '
    + 'c\u0327=HH k=K c=K l=L ɫ=L ʎ=L,Y m=M n=N ɲ=N,Y ŋ=NG p=P ɹ=R r=R ʁ=R ʀ=R ɾ=D s=S ʃ=SH ɕ=SH t=T θ=TH v=V β=V w=W j=Y z=Z ʒ=ZH ʑ=ZH \u0303=N')
    .split(' ').map(pair => [pair.split('=')[0], pair.split('=')[1].split(',')]));
const SILENT = 'ːˑ.‿ʰʔ\u0329\u032f';      // length, syllable and release marks: the engine sets its own lengths
const SOUND = new RegExp(Object.keys(SOUNDS).sort((a, b) => b.length - a.length).join('|'), 'y');
const VOWELS = {AA: 'ア', AE: 'ア', AH: 'ア', AX: 'ア', AO: 'オー', AW: 'アウ', AY: 'アイ', EH: 'エ', ER: 'アー', EY: 'エイ', IH: 'イ', IY: 'イー', OW: 'オー', OY: 'オイ', UH: 'ウ', UW: 'ウー'};
// A consonant with ア イ ウ エ オ, then without a vowel after it.
const KANA = Object.fromEntries(`B バ ビ ブ ベ ボ ブ|CH チャ チ チュ チェ チョ チ|D ダ ディ ドゥ デ ド ド|DH ザ ジ ズ ゼ ゾ ズ|F ファ フィ フ フェ フォ フ|G ガ ギ グ ゲ ゴ グ|HH ハ ヒ フ ヘ ホ フ
|JH ジャ ジ ジュ ジェ ジョ ジ|K カ キ ク ケ コ ク|L ラ リ ル レ ロ ル|M マ ミ ム メ モ ム|N ナ ニ ヌ ネ ノ ン|NG ンガ ンギ ング ンゲ ンゴ ング|P パ ピ プ ペ ポ プ|R ラ リ ル レ ロ ア|S サ シ ス セ ソ ス
|SH シャ シ シュ シェ ショ シュ|T タ ティ トゥ テ ト ト|TH サ シ ス セ ソ ス|V ヴァ ヴィ ヴ ヴェ ヴォ ヴ|W ワ ウィ ウ ウェ ウォ ウ|Y ヤ イ ユ イェ ヨ イ|Z ザ ジ ズ ゼ ゾ ズ|ZH ジャ ジ ジュ ジェ ジョ ジュ`
    .split(/\s*\|/).map(row => [row.split(' ')[0], row.split(' ').slice(1)]));

/** One pronunciation, ˈpaɪθən, as words of sounds: ['P', 'AY1', 'TH', 'AX0', 'N']; 1 is the stressed vowel, 2 the second. */
export function sounds(ipa) {
    const words = ipa.normalize('NFD').split(/\s+/).filter(Boolean).map(written => {
        const word = [];
        for (let at = 0, stress = 0; at < written.length;) {
            if ("ˈ'ˌ".includes(written[at])) { stress = written[at++] === 'ˌ' ? 2 : 1; continue; }
            if (SILENT.includes(written[at])) { at++; continue; }
            SOUND.lastIndex = at;
            const found = SOUND.exec(written);
            if (!found) throw new Error(`no sound is known for ${written[at]} in /${ipa}/`);
            for (const name of SOUNDS[found[0]]) { word.push(name in VOWELS ? name + stress : name); if (name in VOWELS) stress = 0; }
            at = SOUND.lastIndex;
        }
        if (!word.some(name => /[12]$/.test(name))) {       // nothing marked: the first full vowel
            const first = word.findIndex(name => name.endsWith('0') && name !== 'AX0');
            if (first >= 0) word[first] = word[first].slice(0, -1) + '1';
        }
        return word;
    });
    if (!words.some(word => word.length)) throw new Error(`no sound in /${ipa}/`);
    return words;
}

/** The same sounds as a Japanese voice can say them: パイサン. */
export function katakana(words) {
    return words.map(word => {
        const names = word.map(name => name.replace(/\d$/, '')), is = (at, ...few) => few.includes(names[at]);
        let kana = '';
        for (let at = 0; at < names.length;) {
            const lead = KANA[names[at]] ?? [...'アイウエオ'];
            let vowel = at + (names[at] in KANA), small = false;
            if (!is(at, 'Y', 'W') && is(vowel, 'Y') && names[vowel + 1] in VOWELS) { vowel++; small = true; }       // music ミュージック
            if (!(names[vowel] in VOWELS)) {                                                                        // no vowel after it
                kana += is(at, 'M') && is(at + 1, 'B', 'P') || is(at, 'NG') && is(at + 1, 'K', 'G') ? 'ン' : lead[5]; at++; continue;
            }
            const sound = VOWELS[names[vowel]], row = 'アイウエオ'.indexOf(sound[0]);
            kana += (small ? lead[1] + 'ャィュェョ'[row] : lead[row]) + sound.slice(1);
            at = vowel + 1;
            if (is(vowel, 'AA', 'AO') && is(at, 'R') && !(names[at + 1] in VOWELS)) { kana = kana.replace(/ー+$/, '') + 'ー'; at++; }  // car カー, more モー
            else if (is(vowel, 'AO') && is(at, 'N', 'M', 'NG')) kana = kana.replace(/ー+$/, '');                    // on オン
            else if (at === names.length - 1 && is(at, 'P', 'T', 'K', 'D', 'G', 'CH', 'JH') && is(vowel, 'AE', 'AH', 'EH', 'IH', 'AA', 'UH')) kana += 'ッ';  // red レッド
        }
        return kana;
    }).join(' ');
}

const pronounced = reading => /^\/[^/]+\/$/.test(reading ?? '');
/** One paragraph, [[words, reading or null], …], as pieces: [as written, as read], or {words, ipa} where the engine has English sounds. */
export function pieces(runs, english) {
    const made = [['', '']];
    for (const [written, reading] of runs) {
        const words = pronounced(reading) ? sounds(reading.slice(1, -1)) : null;
        if (words && english) made.push({words, ipa: reading}, ['', '']);
        else { made.at(-1)[0] += written; made.at(-1)[1] += words ? katakana(words) : reading ?? written; }
    }
    return made.filter(piece => piece.words || piece[0] || piece[1]);
}

// Where the engine already reads the words as the ruby does, what is written stays, with the pitch it knows for them.
const same = (a, b) => a.replace(/['/_]/g, '') === b.replace(/['/_]/g, '');
const beside = path => new URL(path, import.meta.url);
async function bytes(url) {
    if (url.protocol === 'file:') { const fs = 'node:fs/promises'; return new Uint8Array(await (await import(fs)).readFile(url)); }
    const answer = await fetch(url);
    if (!answer.ok) throw new Error(`${url}: ${answer.status}`);
    return new Uint8Array(await answer.arrayBuffer());
}
const opened = {};      // each engine once, on the first text that needs it; one that did not load is tried again
const once = (key, open) => opened[key] ??= open().catch(error => { delete opened[key]; throw error; });
const joined = (parts, gap) => {
    const pcm = new Float32Array(parts.reduce((length, part) => length + part.length + gap, parts.length ? -gap : 0));
    let at = 0;
    for (const part of parts) { pcm.set(part, at); at += part.length + gap; }
    return pcm;
};

async function kome(paragraphs, {voice, speed, reading, skip}) {
    const [{wav}, engine] = await once('kome ' + voice, async () => {
        const module = await import(beside(KOME + 'index.js'));
        return [module, await module.load({voice: await bytes(beside(KOME + VOICES[voice]))})];
    });
    const read = text => engine.sentences(text).map(engine.reading).join('');
    const text = paragraphs.map(([[written, said]]) => written !== said && same(read(written), read(said)) ? written : said).join('\n');
    const parts = [], readings = [];
    let skipped = 0;
    for (const sentence of reading === null ? engine.sentences(text) : [text]) {
        try {
            const said = reading ?? engine.reading(sentence);
            parts.push(engine.say(sentence, {speed, reading: said}).pcm);
            readings.push(said);
        } catch (error) {
            if (!skip || error.constructor !== Error) throw error;
            skipped++;
        }
    }
    return {pcm: joined(parts, 4800), wav, sampleRate: engine.sampleRate, readings, skipped};     // 0.2 s between sentences, as kome-tts's own speak()
}

// One sentence is one run of the voice, so a pronounced word is spoken in the flow of the Japanese around it. Symbols of the
// voice: 1 and 2 are the ends of a sentence, 3 a word break, 5 a pause, 6 ? and 7 !; English sounds follow the Japanese ones.
async function mame(paragraphs, {voice: name, speed}) {
    const [{wav}, engine, Voice, English, voice] = await once('mame', async () => {
        const [module, {default: Voice}, {default: English}] = await Promise.all(
            ['index.js', 'chibi-tts-looped-cnn.js', 'english.js'].map(file => import(beside(MAME + 'src/' + file))));
        return [module, await module.load(), Voice, English, Voice.load(await bytes(beside(MAME + 'models/chibi-tts-looped-cnn.bin')))];
    });
    const sentences = [], readings = [];
    let ids = [], pitch = [], said = '';
    const add = (id, tone = 0) => { ids.push(id); pitch.push(tone); };
    const gap = id => { if (!ids.length) return; if (ids.at(-1) === 3) { ids.pop(); pitch.pop(); } if (!(ids.at(-1) >= 5 && ids.at(-1) <= 7)) add(id); };
    const stop = (mark = 5) => {
        if (ids.length) { gap(mark); sentences.push({ids: [1, ...ids, 2], pitch: [0, ...pitch, 0]}); readings.push(said.trim()); }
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
            const [written, read] = piece, text = written !== read && same(engine.kana(written), engine.kana(read)) ? written : read;
            const [lead] = text.match(/^[\s\p{P}\p{S}]*/u);
            if (/[。．！!？?]/.test(lead)) stop(mark(lead)); else if (/[、，,]/.test(lead)) gap(5);
            const plans = engine.plan(text);
            plans.forEach((plan, n) => {
                const open = n === plans.length - 1 && at < paragraph.length - 1 && !/[。．！!？?][」』）)\s]*$/.test(text), pause = /[、，,]\s*$/.test(text);
                if (open && !plan.en) plan.end = pause ? '_' : '';
                const one = Voice.encode(plan);
                one.ids.slice(1, -1).forEach((id, i) => add(id, one.pitch[i + 1]));
                said += plan.en ? plan.text : engine.kana(plan.text);
                if (!open) stop(); else if (plan.en && !pause) { ids.pop(); pitch.pop(); add(3); }
            });
        });
        stop();
    }
    const random = Math.random;     // the breath in the voice is noise from Math.random: seeded here, so a text always gives the same bytes
    let seed = 1;
    Math.random = () => { seed = Math.imul(seed ^ seed >>> 15, 0x2c1b3c6d) + 0x6d2b79f5 | 0; return ((seed ^ seed >>> 14) >>> 0) / 2 ** 32; };
    try {
        const pcm = joined(sentences.map(one => voice.synth(one, {voice: engine.voices.indexOf(name), speed})), 0);
        const peak = pcm.reduce((most, x) => Math.max(most, Math.abs(x)), 0);
        if (peak > .99) for (let i = 0; i < pcm.length; i++) pcm[i] *= .99 / peak;
        return {pcm, wav, sampleRate: engine.sampleRate, readings, skipped: 0};
    } finally { Math.random = random; }
}

/** Paragraphs of runs, [[words, reading or null], …], as {wav: the bytes of a WAV file, seconds, readings, skipped}, or {refused: why}
 *  for a text the engine cannot read. An engine that does not load, or crashes, rejects. engine: 'kome' or 'mame'; without one, a text
 *  with a pronunciation is mame-tts's, any other kome-tts's (the same voice). skip: leave out a sentence that cannot be read. */
export async function speak(paragraphs, {engine, voice, speed = 1, reading = null, skip = false} = {}) {
    engine ??= paragraphs.flat().some(([, reading]) => pronounced(reading)) ? 'mame' : 'kome';
    if (!['kome', 'mame'].includes(engine)) return {refused: 'unknown speech engine'};
    const choices = engine === 'mame' ? CATALOGUE.map(row => row.voice) : Object.keys(VOICES);
    if (voice != null && !choices.includes(voice)) return {refused: 'unknown voice for speech engine'};
    if (!Number.isFinite(speed) || speed < .25 || speed > 4) return {refused: 'speed must be from 0.25 to 4'};
    let made;
    try { made = paragraphs.map(runs => pieces(runs, engine === 'mame')).filter(paragraph => paragraph.length); }
    catch (error) { return {refused: error.message}; }
    let spoken;
    try { spoken = await (engine === 'mame' ? mame(made, {voice: voice ?? 'mio', speed}) : kome(made, {voice: voice ?? 'full', speed, reading, skip})); }
    catch (error) {
        if (error.constructor !== Error || !Object.keys(opened).some(key => key.startsWith(engine))) throw error;
        return {refused: error.message};
    }
    const {pcm, wav, sampleRate, readings, skipped} = spoken;
    return pcm.length ? {wav: wav(pcm), seconds: pcm.length / sampleRate, readings, skipped} : {refused: 'nothing to read'};
}
"""


def voice_module(kome="./kome-tts/", mame="./mame-tts/") -> str:
    """The ES module that reads aloud, for a page (or Node) that serves the recipes' folders at these addresses, relative to the
    module itself. Nothing is fetched before the first `speak(paragraphs)`; a paragraph is markdown.py's `markdown_to_spoken`
    runs, which a page can also read from its own `<ruby>`: `[["辛", "から"], ["い", null]]`. A text with a pronunciation opens
    mame-tts, any other kome-tts."""
    if any(not isinstance(folder, str) or not folder.endswith("/") for folder in (kome, mame)):
        raise ValueError("kome and mame are the addresses of the delivered folders, ending in /")
    return "".join(f"const {name} = {json.dumps(value)};\n" for name, value in (
        ("KOME", kome), ("MAME", mame), ("VOICES", VOICES), ("CATALOGUE", speech_voice_catalogue()),
    )) + "export const voiceCatalogue = () => CATALOGUE.map(row => ({...row, languages: [...row.languages]}));\n" + _VOICE.lstrip()


def _runs(text):
    """The manuscript's paragraphs, each word with the reading its ruby gives."""
    from .markdown_lib import load_markdown
    from .vendor_support import json_structure
    if (markdown := load_markdown()) is None:
        raise FileNotFoundError("vendor/markdown.py is required to read a manuscript aloud")
    return markdown.markdown_to_spoken(text, ruby=markdown.markdown_readings(text, json_structure()._toon()))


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
    from .esm import call_node
    paragraphs = [[[text, None]]] if reading is not None else _runs(text)
    if not paragraphs:
        raise ValueError("nothing to read")
    engine = "mame" if mame else "kome"
    with tempfile.TemporaryDirectory(prefix="makimono-tts-") as directory:
        module = Path(directory) / "speak.mjs"
        module.write_text(voice_module(**{engine: folder.as_uri() + "/"}) + """
export async function speakJson(...args) {
    const spoken = await speak(...args);
    return spoken.wav ? {...spoken, wav: Buffer.from(spoken.wav).toString('base64')} : spoken;
}
""", encoding="utf-8")
        result = call_node(module, "speakJson", [paragraphs, {"engine": engine, "voice": voice, "speed": speed, "reading": reading}],
                           node=node, timeout=timeout, max_output_bytes=max_output_bytes)
    if "refused" in result:
        raise ValueError(f"{engine}-tts cannot read this text: " + result["refused"])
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
