// TEST ONLY: an intentionally non-speaking, deterministic stand-in for the
// Kome engine's WAV boundary. No model, recording, player, clock or network.
// Install exclusively under a temporary test directory as index.js.
const sampleRate = 24000;
const step = 2400; // 100 ms per Unicode code point at normal test speed
const sine = [0, 3135, 5793, 7568, 8192, 7568, 5793, 3135,
              0, -3135, -5793, -7568, -8192, -7568, -5793, -3135];
const units = text => Array.from(text);
const sentences = text => text.split('\n').map(s => s.trim()).filter(Boolean);
const reading = text => text; // fixture identity, NOT a phonetic reading

function say(text, {speed = 1, reading: read = text} = {}) {
    if (typeof text !== 'string' || typeof read !== 'string' ||
        typeof speed !== 'number' || !(speed >= .25 && speed <= 4))
        throw new Error('invalid test tone arguments');
    const chars = units(read);
    if (chars.length > 64 || chars.some(c => /[\p{Cc}\p{Cs}]/u.test(c)))
        throw new Error('invalid test tone text');
    const count = Math.round(step / speed);
    const pcm = new Float32Array(count * chars.length);
    chars.forEach((c, n) => {
        if (/\s/u.test(c)) return;
        for (let i = 0; i < count; i++) {
            // A quiet pulse for punctuation; otherwise a single non-musical
            // sine tone with deterministic phase from the code point.
            const value = /\p{P}/u.test(c) ? (i < 16 ? 4096 : 0)
                : sine[(i + c.codePointAt(0)) % sine.length];
            pcm[n * count + i] = value / 32768;
        }
    });
    return {pcm};
}

export async function load() {
    return {sampleRate, sentences, reading, say};
}

// The real engine owns this adapter. A minimal PCM writer is used only in
// this fixture to satisfy that existing interface; production code is unchanged.
export function wav(pcm) {
    const bytes = new Uint8Array(44 + pcm.length * 2);
    const view = new DataView(bytes.buffer);
    const tag = (at, s) => [...s].forEach((c, i) => bytes[at + i] = c.charCodeAt(0));
    const u16 = (at, n) => view.setUint16(at, n, true);
    const u32 = (at, n) => view.setUint32(at, n, true);
    tag(0, 'RIFF'); u32(4, bytes.length - 8); tag(8, 'WAVE');
    tag(12, 'fmt '); u32(16, 16); u16(20, 1); u16(22, 1);
    u32(24, sampleRate); u32(28, sampleRate * 2); u16(32, 2); u16(34, 16);
    tag(36, 'data'); u32(40, pcm.length * 2);
    pcm.forEach((value, i) => view.setInt16(44 + i * 2, Math.round(value * 32768), true));
    return bytes;
}
