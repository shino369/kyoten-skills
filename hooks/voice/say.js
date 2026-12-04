#!/usr/bin/env node
/**
 * Speak one reply (design §6): tag the requests, make each one with the engine,
 * check the take, and play it. One playback at a time: a new say.js stops the
 * previous one first, so the newest reply wins.
 *
 * Usage: node say.js <job.json>   ({ requests: string[], reply?: string, harness: string })
 * With `reply` and a long reply, the spoken version is said instead (design §5.4).
 */
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadConfig } from './config.js';
import { stopRecorded } from './proc.js';
import { needsSpoken, spokenParts } from './spoken.js';
import { pickTags, rulesTag } from './tag.js';
import { wavFile } from './voice.js';

export const MIN_SECONDS = 0.3;
export const MAX_CHARS_PER_SECOND = 8;
export const MAX_RETRIES = 2;
export const SAY_NAMES = { say: ['say.js'], player: ['ffplay'] };

const DIR = path.dirname(fileURLToPath(import.meta.url));
export const STATE_DIR = path.join(DIR, 'state');

/**
 * Whether a take looks cut off: under MIN_SECONDS, or more characters per second
 * than speech can carry (text was dropped). The style tag is not counted.
 *
 * @param {number} bytes 16-bit mono PCM length
 * @param {number} rate samples per second
 * @param {string} input the request as sent
 */
export function looksCut(bytes, rate, input) {
  const seconds = bytes / 2 / rate;
  return seconds < MIN_SECONDS || spokenWeight(input) / seconds > MAX_CHARS_PER_SECOND;
}

/**
 * How much speech a request holds: kana, kanji, and digits count 1, Latin
 * letters 1/2 (`Haiku` is three morae, not five); tags, punctuation, and
 * spaces are not spoken and count 0.
 *
 * @param {string} input
 */
function spokenWeight(input) {
  const text = input.replace(/\[[^\]\n]*\]/g, '');
  const full = text.match(/[\p{Script=Hiragana}\p{Script=Katakana}\p{Script=Han}ー\p{N}]/gu)?.length ?? 0;
  const latin = text.match(/[A-Za-z]/g)?.length ?? 0;
  return full + latin / 2;
}

/** A request that ends without one of these gets 。: without it Drama runs into what follows. */
const SENTENCE_END = /[。！？!?…、，」』）)】]$/;

/** @param {string} text */
const ended = (text) => (SENTENCE_END.test(text) ? text : `${text}。`);

/**
 * Join short requests to a neighbour (design §5.2): a short take plays before
 * the next one is made, so each short request left alone leaves a pause. Only
 * requests with the same tag (or none) are joined, so no take changes tone
 * midway, and every sentence ends with a stop (a dropped ♡ leaves none).
 * `minChars` 0 turns joining off.
 *
 * @param {import('./spoken.js').Part} part
 * @param {number} minChars a request shorter than this is joined
 * @param {number} maxChars a joined request stays within this
 * @returns {import('./spoken.js').Part}
 */
export function packPart(part, minChars, maxChars) {
  /** @type {import('./spoken.js').Part} */
  const out = { requests: [], tags: [] };
  part.requests.forEach((raw, i) => {
    const text = ended(raw);
    const last = out.requests.length - 1;
    const tag = part.tags[i];
    if (
      minChars > 0 &&
      last >= 0 &&
      (tag === null || tag === out.tags[last]) &&
      (out.requests[last].length < minChars || text.length < minChars) &&
      out.requests[last].length + text.length <= maxChars
    ) {
      out.requests[last] += text;
      return;
    }
    out.requests.push(text);
    out.tags.push(tag);
  });
  return out;
}

/**
 * The player argv for raw PCM on stdin; `{rate}` in config.player is replaced.
 *
 * @param {string[] | null} custom
 * @param {number} rate
 * @returns {[string, string[]]}
 */
export function playerArgs(custom, rate) {
  if (custom?.length) {
    const filled = custom.map((a) => a.replaceAll('{rate}', String(rate)));
    return [filled[0], filled.slice(1)];
  }
  return [
    'ffplay',
    ['-loglevel', 'error', '-nodisp', '-autoexit', '-f', 's16le', '-ar', String(rate), '-ch_layout', 'mono', '-i', '-'],
  ];
}

/** @param {number} ms */
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** @param {number} rate @param {number} ms */
const silencePcm = (rate, ms) => Buffer.alloc(2 * Math.round((rate * ms) / 1000));

/**
 * Speak requests in order. Request 1 waits at most `firstWaitMs` for the
 * tagger; any request whose tag is not ready uses `fallback`. Each take is
 * buffered and checked, and retried with another seed when cut.
 *
 * @param {string[]} requests
 * @param {{
 *   tags: Promise<{ tags: (string | null)[] }>,
 *   fallback: (i: number) => string | null,
 *   firstWaitMs: number,
 *   synth: (input: string, seed?: number) => Promise<{ pcm: Buffer, rate: number }>,
 *   play: (pcm: Buffer, rate: number) => void,
 *   gapMs: number,
 *   verifyTakes: boolean,
 *   transcribe?: (pcm: Buffer, rate: number) => Promise<string | null>,
 *   log?: (line: string) => void,
 * }} deps
 */
export async function speakAll(requests, deps) {
  const log = deps.log ?? (() => {});
  /** @type {(string | null)[] | null} */
  let tags = null;
  const settled = deps.tags.then(
    (r) => {
      tags = r.tags;
    },
    (error) => log(`tagger failed: ${error instanceof Error ? error.message : error}`)
  );
  await Promise.race([settled, sleep(deps.firstWaitMs)]);
  for (let i = 0; i < requests.length; i++) {
    const ready = /** @type {(string | null)[] | null} */ (tags);
    const tag = ready && ready[i] !== undefined ? ready[i] : deps.fallback(i);
    await speakOne(tag ? `${tag}${requests[i]}` : requests[i], deps, log);
  }
}

/** Katakana folded to hiragana, long-vowel marks dropped: the ASR writes either. */
const fold = (/** @type {string} */ text) =>
  text.replace(/[\u30a1-\u30f6]/g, (ch) => String.fromCharCode(ch.charCodeAt(0) - 0x60)).replace(/ー/g, '');

/**
 * Whether a transcript holds every sentence of the request: the last two kana
 * of each sentence must appear, in order. Endings are compared because the
 * ASR may write the words in kanji, but a sentence's end is nearly always
 * kana (〜たよ, 〜てね); a dropped take ends early ("…形と型の" for "…書き方を直したよ").
 * Sentences that do not end in two kana are not checked.
 *
 * @param {string} input the request as sent (tags allowed)
 * @param {string} heard the transcript of the take
 */
export function heardAll(input, heard) {
  const text = fold(heard);
  let from = 0;
  for (const sentence of input.replace(/\[[^\]\n]*\]/g, '').split(/[。！？!?]/)) {
    const tail = fold(sentence).replace(/[\s、，,.…「」『』（）()]+$/u, '').match(/\p{Script=Hiragana}{2}$/u)?.[0];
    if (!tail) continue;
    const at = text.indexOf(tail, from);
    if (at < 0) return false;
    from = at + tail.length;
  }
  return true;
}

/**
 * Make one request, retry it with another seed while it looks cut, play it and the gap.
 *
 * @param {string} input
 * @param {{
 *   synth: (input: string, seed?: number) => Promise<{ pcm: Buffer, rate: number }>,
 *   play: (pcm: Buffer, rate: number) => void,
 *   gapMs: number,
 *   verifyTakes: boolean,
 *   transcribe?: (pcm: Buffer, rate: number) => Promise<string | null>,
 * }} deps
 * @param {(line: string) => void} log
 */
async function speakOne(input, deps, log) {
  let take = await deps.synth(input);
  for (let retry = 1; deps.verifyTakes && retry <= MAX_RETRIES; retry++) {
    if (looksCut(take.pcm.length, take.rate, input)) {
      log(`cut take (${(take.pcm.length / 2 / take.rate).toFixed(2)} s), retry ${retry}: ${input}`);
    } else {
      const heard = deps.transcribe ? await deps.transcribe(take.pcm, take.rate) : null;
      if (heard === null || heardAll(input, heard)) break;
      log(`take lost words (heard "${heard}"), retry ${retry}: ${input}`);
    }
    // A joined request is remade one sentence at a time: the first short take is ready in a
    // few seconds, so the silence while a long take is remade goes away.
    const tag = input.match(/^\[[^\]\n]*\]/)?.[0] ?? '';
    const sentences = input.slice(tag.length).match(/[^。！？!?]+[。！？!?]*/g) ?? [];
    if (sentences.length > 1) {
      for (const sentence of sentences) await speakOne(`${tag}${sentence}`, deps, log);
      return;
    }
    take = await deps.synth(input, Math.floor(Math.random() * 2 ** 31));
  }
  deps.play(take.pcm, take.rate);
  if (deps.gapMs > 0) deps.play(silencePcm(take.rate, deps.gapMs), take.rate);
}

/**
 * Speak the parts of a spoken version (design §5.4) in order, each once it is
 * written; a request with no tag uses `fallback(text)` (the rules).
 *
 * @param {Promise<import('./spoken.js').Part>[]} parts
 * @param {{
 *   fallback: (text: string) => string | null,
 *   synth: (input: string, seed?: number) => Promise<{ pcm: Buffer, rate: number }>,
 *   play: (pcm: Buffer, rate: number) => void,
 *   gapMs: number,
 *   verifyTakes: boolean,
 *   transcribe?: (pcm: Buffer, rate: number) => Promise<string | null>,
 *   log?: (line: string) => void,
 * }} deps
 */
export async function speakParts(parts, deps) {
  const log = deps.log ?? (() => {});
  for (const next of parts) {
    const part = await next;
    for (let i = 0; i < part.requests.length; i++) {
      const tag = part.tags[i] ?? deps.fallback(part.requests[i]);
      await speakOne(tag ? `${tag}${part.requests[i]}` : part.requests[i], deps, log);
    }
  }
}

const PLAYER_SILENCE_MS = 200;
const PLAYER_DRAIN_MS = 500;

/**
 * Start the player on the first write and send `leadMs` of silence for Bluetooth wake-up.
 * Keep the PCM pipe fed with silence while synthesis or retries are still running, then give
 * the audio device time to drain the end of the reply before ffplay exits.
 *
 * @param {(rate: number) => { write: (pcm: Buffer) => void }} start
 * @param {number} leadMs
 */
export function lazyPlayer(start, leadMs) {
  /** @type {{ write: (pcm: Buffer) => void } | null} */
  let out = null;
  /** @type {ReturnType<typeof setTimeout> | undefined} */
  let refill;
  let queuedUntil = 0;
  let playerRate = 0;
  let finished = false;

  /** @param {Buffer} pcm @param {number} rate */
  function write(pcm, rate) {
    clearTimeout(refill);
    out?.write(pcm);
    const now = performance.now();
    queuedUntil = Math.max(now, queuedUntil) + (pcm.length * 1000) / (rate * 2);
    refill = setTimeout(() => {
      write(silencePcm(rate, PLAYER_SILENCE_MS), rate);
    }, Math.max(0, queuedUntil - now - PLAYER_SILENCE_MS / 2));
    refill.unref();
  }

  /** @param {Buffer} pcm @param {number} rate */
  function play(pcm, rate) {
    if (finished) return;
    if (!out) {
      out = start(rate);
      playerRate = rate;
      if (leadMs > 0) write(silencePcm(rate, leadMs), rate);
    }
    write(pcm, rate);
  }

  function stop() {
    finished = true;
    clearTimeout(refill);
  }

  function finish() {
    if (!finished && out) out.write(silencePcm(playerRate, PLAYER_DRAIN_MS));
    stop();
  }

  return { play, finish, stop };
}

/**
 * One request to `speech serve`, buffered whole.
 *
 * @param {number} port
 * @param {string} voice
 * @param {string} input
 * @param {number} [seed]
 */
async function synthesize(port, voice, input, seed) {
  const res = await fetch(`http://127.0.0.1:${port}/v1/audio/speech`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ input, voice, response_format: 'pcm', ...(seed === undefined ? {} : { seed }) }),
  });
  if (!res.ok) throw new Error(`engine HTTP ${res.status}`);
  return { pcm: Buffer.from(await res.arrayBuffer()), rate: Number(res.headers.get('x-sample-rate')) || 44100 };
}

/**
 * The engine's transcript of a take, or null when it gives none in time.
 *
 * @param {number} port
 * @param {Buffer} pcm
 * @param {number} rate
 * @param {number} timeoutMs
 * @returns {Promise<string | null>}
 */
async function transcribeTake(port, pcm, rate, timeoutMs) {
  try {
    const form = new FormData();
    form.append('file', new Blob([wavFile(pcm, rate)], { type: 'audio/wav' }), 'take.wav');
    form.append('language', 'ja');
    const res = await fetch(`http://127.0.0.1:${port}/v1/audio/transcriptions`, {
      method: 'POST',
      body: form,
      signal: AbortSignal.timeout(timeoutMs),
    });
    if (!res.ok) return null;
    const body = /** @type {{ text?: unknown }} */ (await res.json());
    return typeof body.text === 'string' ? body.text : null;
  } catch {
    return null;
  }
}

/** @param {string} line */
function logLine(line) {
  fs.mkdirSync(STATE_DIR, { recursive: true });
  fs.appendFileSync(path.join(STATE_DIR, 'voice.log'), `${new Date().toISOString()} ${line}\n`);
}

/* c8 ignore start -- process entry point: spawns the player and talks to the engine; covered by voice.js test runs */
async function main() {
  const jobFile = process.argv[2];
  const job = JSON.parse(fs.readFileSync(jobFile, 'utf8'));
  fs.rmSync(jobFile, { force: true });
  const config = loadConfig(DIR);
  const pidFile = path.join(STATE_DIR, 'say.pid');
  fs.mkdirSync(STATE_DIR, { recursive: true });
  stopRecorded(pidFile, SAY_NAMES);
  /** @type {import('node:child_process').ChildProcess | null} */
  let player = null;
  /** @type {Promise<void> | undefined} */
  let playerDone;
  const record = () => fs.writeFileSync(pidFile, JSON.stringify({ pid: process.pid, player: player?.pid }));
  record();
  const stop = () => {
    player?.kill();
    process.exit(0);
  };
  process.on('SIGTERM', stop);
  process.on('SIGINT', stop);
  const requests = packPart({ requests: job.requests, tags: job.requests.map(() => null) }, config.packChars, config.chunkChars).requests;
  const style = config.style;
  const playback = lazyPlayer((rate) => {
    const [cmd, args] = playerArgs(config.player, rate);
    const child = spawn(cmd, args, { stdio: ['pipe', 'ignore', 'ignore'], windowsHide: true });
    child.on('error', (error) => logLine(`player: ${error.message}`));
    child.stdin.on('error', (error) => logLine(`player input: ${error.message}`));
    playerDone = new Promise((resolve) => {
      child.once('close', () => {
        playback.stop();
        resolve();
      });
    });
    player = child;
    record();
    return { write: (/** @type {Buffer} */ pcm) => child.stdin.write(pcm) };
  }, config.leadMs);
  const synth = (/** @type {string} */ input, /** @type {number | undefined} */ seed) => synthesize(config.port, config.voice, input, seed);
  const transcribe = config.asr ? (/** @type {Buffer} */ pcm, /** @type {number} */ rate) => transcribeTake(config.port, pcm, rate, config.asrTimeoutMs) : undefined;
  const common = { synth, play: playback.play, transcribe, gapMs: config.gapMs, verifyTakes: config.verifyTakes, log: logLine };
  try {
    if (style && typeof job.reply === 'string' && needsSpoken(requests, config)) {
      const parts = spokenParts(job.reply, { ...config, style }, { harness: job.harness, log: logLine }).map((part) =>
        part.then((p) => packPart(p, config.packChars, config.chunkChars))
      );
      logLine(`spoken ${config.speak} (${config.spoken.writer}): ${parts.length} part(s)`);
      await speakParts(parts, { ...common, fallback: (text) => rulesTag(text, style) });
    } else {
      await speakAll(requests, {
        ...common,
        tags: pickTags(requests, config, { harness: job.harness }),
        fallback: (i) => (style ? rulesTag(requests[i], style) : null),
        firstWaitMs: style?.firstWaitMs ?? 0,
      });
    }
  } catch (error) {
    logLine(`say: ${error instanceof Error ? error.message : error}`);
  }
  playback.finish();
  /** @type {import('node:child_process').ChildProcess | null} */ (player)?.stdin?.end();
  await playerDone;
  try {
    const now = JSON.parse(fs.readFileSync(pidFile, 'utf8'));
    if (now.pid === process.pid) fs.rmSync(pidFile, { force: true });
  } catch {
    // replaced or gone
  }
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    logLine(`say: ${error instanceof Error ? error.message : error}`);
    process.exit(1);
  });
}
/* c8 ignore stop */
