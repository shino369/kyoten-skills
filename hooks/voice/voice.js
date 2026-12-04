#!/usr/bin/env node
/**
 * voice.js on | off | status | stop | test [--harness H] "<text>" | make [--pick N]   (design §4, §8)
 *
 * The engine (speech serve, about 21 GB) runs only when the user turns it on;
 * the Stop hook never starts it. With style.tagger "local", `on` also starts
 * llama-server for the tagger.
 */
import { spawn as spawnChild, spawnSync } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadConfig } from './config.js';
import { claimGeneration, stopRecorded } from './proc.js';
import { toSpeech } from './speech.js';
import { readJevKey, resolveTagger } from './tag.js';

const DIR = path.dirname(fileURLToPath(import.meta.url));
const STATE_DIR = path.join(DIR, 'state');
const LOOPBACK = new Set(['127.0.0.1', 'localhost', '[::1]']);

/** @typedef {import('./config.js').VoiceConfig} VoiceConfig */

/**
 * @param {VoiceConfig} config
 * @param {boolean} hasVoice
 * @returns {[string, string[]]}
 */
export function engineArgs(config, hasVoice) {
  const args = [
    'serve',
    config.model,
    ...(config.asr ? [config.asr] : []),
    '--host',
    '127.0.0.1',
    '--port',
    String(config.port),
  ];
  if (hasVoice) args.push('--add-voice', `${config.voice}=${config.voiceFile}`);
  return [config.speech, args];
}

/**
 * @param {VoiceConfig} config
 * @returns {[string, string[]]}
 */
export function localArgs(config) {
  const url = new URL(config.tagger.local.url);
  if (!LOOPBACK.has(url.hostname)) {
    throw new Error(
      `tagger.local.url must be a loopback address, not ${url.hostname}`
    );
  }
  return [
    config.tagger.local.server,
    [
      '-m',
      config.tagger.local.model,
      '--host',
      '127.0.0.1',
      '--port',
      url.port || '80',
      '-c',
      '8192',
    ],
  ];
}

/**
 * Start the engine detached unless it already answers, then wait for it.
 *
 * @param {VoiceConfig} config
 * @param {{
 *   up: () => Promise<boolean>,
 *   spawn: (cmd: string, args: string[], options: object) => { pid?: number, unref: () => void },
 *   writePid: (name: string, pid: number) => void,
 *   exists: (file: string) => boolean,
 *   pollMs?: number,
 *   deadlineMs?: number,
 * }} deps
 * @returns {Promise<string>}
 */
export async function startEngine(config, deps) {
  const hasVoice = deps.exists(config.voiceFile);
  const note = hasVoice
    ? ''
    : ` (no voice file at ${config.voiceFile}: run voice.js make)`;
  if (await deps.up()) return `engine already up on port ${config.port}${note}`;
  const [cmd, args] = engineArgs(config, hasVoice);
  const child = deps.spawn(cmd, args, {
    detached: true,
    stdio: 'ignore',
    windowsHide: true,
  });
  if (child.pid) deps.writePid('server.pid', child.pid);
  child.unref();
  const deadline = Date.now() + (deps.deadlineMs ?? 180_000);
  while (Date.now() < deadline) {
    if (await deps.up()) return `engine up on port ${config.port}${note}`;
    await new Promise((resolve) => setTimeout(resolve, deps.pollMs ?? 1000));
  }
  return `engine did not answer on port ${config.port}; see ${path.join(STATE_DIR, 'voice.log')}${note}`;
}

/**
 * Stop playback (advancing generation so any waiting say.js exits), then the
 * engine and the local tagger when they are still ours.
 *
 * @param {string} stateDir
 * @param {{ stop?: typeof stopRecorded, claim?: typeof claimGeneration }} [deps]
 */
export function stopEngine(stateDir, deps = {}) {
  const stop = deps.stop ?? stopRecorded;
  if (deps.claim) deps.claim(stateDir);
  else if (!deps.stop) claimGeneration(stateDir);
  stop(path.join(stateDir, 'say.pid'), { say: ['say.js'], player: ['ffplay'] });
  stop(path.join(stateDir, 'server.pid'), { say: ['speech'] });
  stop(path.join(stateDir, 'tagger.pid'), { say: ['llama-server'] });
}

/**
 * @param {VoiceConfig} config
 * @param {{ up: boolean, key: string | null, voiceFile: boolean }} facts
 * @returns {string[]}
 */
export function statusLines(config, facts) {
  let tagger = 'off (style is null)';
  if (config.style) {
    const used = resolveTagger(config.style, facts.key);
    if (used === 'jev') tagger = 'jev (key found)';
    else if (used === 'agy') {
      tagger = `agy (${config.tagger?.agy?.model ?? 'gemini-4-hydrogen-low'})`;
    } else if (
      config.style.tagger === 'jev' ||
      config.style.tagger === undefined
    ) {
      tagger = `${used} (jev has no key: set TYPESAFE_API_KEY or the Keychain item)`;
    } else tagger = used;
  }
  return [
    `engine: ${facts.up ? 'up' : 'down'} (port ${config.port}, ${path.basename(config.model)})`,
    `voice file: ${facts.voiceFile ? config.voiceFile : 'missing (run voice.js make)'}`,
    `tagger: ${tagger}`,
  ];
}

export const CANDIDATES = 6;

/**
 * 16-bit mono PCM as a WAVE file.
 *
 * @param {Buffer} pcm
 * @param {number} rate
 */
export function wavFile(pcm, rate) {
  const head = Buffer.alloc(44);
  head.write('RIFF', 0, 'ascii');
  head.writeUInt32LE(36 + pcm.length, 4);
  head.write('WAVE', 8, 'ascii');
  head.write('fmt ', 12, 'ascii');
  head.writeUInt32LE(16, 16);
  head.writeUInt16LE(1, 20);
  head.writeUInt16LE(1, 22);
  head.writeUInt32LE(rate, 24);
  head.writeUInt32LE(rate * 2, 28);
  head.writeUInt16LE(2, 32);
  head.writeUInt16LE(16, 34);
  head.write('data', 36, 'ascii');
  head.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([head, pcm]);
}

/**
 * The engine requests for the candidate takes: the caption designs the voice
 * (voice "none"), seeds 1 to CANDIDATES.
 *
 * @param {VoiceConfig} config
 */
export function candidateRequests(config) {
  return Array.from({ length: CANDIDATES }, (_, i) => ({
    input: `[${config.make.caption}]${config.make.line}`,
    voice: 'none',
    seed: i + 1,
    response_format: 'pcm',
  }));
}

/** @param {VoiceConfig} config */
const candidatesDir = (config) =>
  path.join(path.dirname(config.voiceFile), 'candidates');

/**
 * `speech voice` argv that turns the picked take into the voice file; the
 * transcript is the line we generated, so no ASR is needed.
 *
 * @param {VoiceConfig} config
 * @param {number} pick
 * @returns {[string, string[]]}
 */
export function pickArgs(config, pick) {
  if (!Number.isInteger(pick) || pick < 1 || pick > CANDIDATES) {
    throw new Error(`pick a take from 1 to ${CANDIDATES}`);
  }
  return [
    config.speech,
    [
      'voice',
      config.model,
      path.join(candidatesDir(config), `take-${pick}.wav`),
      '--transcript',
      config.make.line,
      config.voiceFile,
    ],
  ];
}

/* c8 ignore start -- CLI entry point: real processes, network, and audio; exercised by hand (plan steps 5 and 7) */
/** @param {number} port */
export async function engineUp(port) {
  try {
    const res = await fetch(`http://127.0.0.1:${port}/v1/models`, {
      signal: AbortSignal.timeout(300),
    });
    return res.ok;
  } catch {
    return false;
  }
}

/** @param {string} name @param {number} pid */
function writePid(name, pid) {
  fs.mkdirSync(STATE_DIR, { recursive: true });
  fs.writeFileSync(path.join(STATE_DIR, name), JSON.stringify({ pid }));
}

/**
 * Write a job file and run say.js in the foreground.
 *
 * @param {string[]} requests
 * @param {string} reply the text as given, for the spoken version of a long one
 * @param {string} [harness]
 */
function sayNow(requests, reply, harness = 'claude') {
  const job = path.join(
    os.tmpdir(),
    `kyoten-voice-${crypto.randomUUID()}.json`
  );
  fs.writeFileSync(job, JSON.stringify({ requests, reply, harness }), {
    mode: 0o600,
  });
  return (
    spawnSync(process.execPath, [path.join(DIR, 'say.js'), job], {
      stdio: 'inherit',
    }).status ?? 1
  );
}

async function main() {
  const [command, ...rest] = process.argv.slice(2);
  const config = loadConfig(DIR);
  if (command === 'on') {
    console.log(
      await startEngine(config, {
        up: () => engineUp(config.port),
        spawn: (cmd, args, options) => spawnChild(cmd, args, options),
        writePid,
        exists: (f) => fs.existsSync(f),
      })
    );
    if (config.style?.tagger === 'local') {
      const [cmd, args] = localArgs(config);
      const child = spawnChild(cmd, args, {
        detached: true,
        stdio: 'ignore',
        windowsHide: true,
      });
      if (child.pid) writePid('tagger.pid', child.pid);
      child.unref();
      console.log(
        `local tagger starting: ${cmd} on ${config.tagger.local.url}`
      );
    }
    return 0;
  }
  if (command === 'off') {
    stopEngine(STATE_DIR);
    console.log('engine and playback stopped');
    return 0;
  }
  if (command === 'stop') {
    claimGeneration(STATE_DIR);
    stopRecorded(path.join(STATE_DIR, 'say.pid'), {
      say: ['say.js'],
      player: ['ffplay'],
    });
    return 0;
  }
  if (command === 'status') {
    const key =
      config.style?.tagger === 'jev' || config.style?.tagger === undefined
        ? readJevKey()
        : null;
    const lines = statusLines(config, {
      up: await engineUp(config.port),
      key,
      voiceFile: fs.existsSync(config.voiceFile),
    });
    console.log(lines.join('\n'));
    return 0;
  }
  if (command === 'test') {
    let harness = 'claude';
    const textArgs = [...rest];
    if (textArgs[0] === '--harness' && textArgs[1]) {
      harness = textArgs[1];
      textArgs.splice(0, 2);
    }
    const text = textArgs.join(' ');
    const requests = toSpeech(text, config);
    if (requests.length === 0) {
      console.error('nothing to speak (empty, or under 20% Japanese)');
      return 1;
    }
    if (!(await engineUp(config.port))) {
      console.error('engine is down: run voice.js on');
      return 1;
    }
    return sayNow(requests, text, harness);
  }
  if (command === 'make') {
    if (rest[0] === '--pick') {
      const [cmd, args] = pickArgs(config, Number(rest[1]));
      fs.mkdirSync(path.dirname(config.voiceFile), { recursive: true });
      const status = spawnSync(cmd, args, { stdio: 'inherit' }).status ?? 1;
      if (status === 0) {
        console.log(
          `voice file: ${config.voiceFile}\nreload it: voice.js off && voice.js on`
        );
      }
      return status;
    }
    if (!(await engineUp(config.port))) {
      console.error('engine is down: run voice.js on');
      return 1;
    }
    const dir = candidatesDir(config);
    fs.mkdirSync(dir, { recursive: true });
    for (const body of candidateRequests(config)) {
      const res = await fetch(
        `http://127.0.0.1:${config.port}/v1/audio/speech`,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify(body),
        }
      );
      if (!res.ok) throw new Error(`engine HTTP ${res.status}`);
      const rate = Number(res.headers.get('x-sample-rate')) || 44100;
      const pcm = Buffer.from(await res.arrayBuffer());
      const file = path.join(dir, `take-${body.seed}.wav`);
      fs.writeFileSync(file, wavFile(pcm, rate));
      console.log(`${file}  ${(pcm.length / 2 / rate).toFixed(1)} s`);
    }
    console.log(
      `listen to the takes, then: voice.js make --pick <1-${CANDIDATES}>`
    );
    return 0;
  }
  console.error(
    'usage: voice.js on | off | status | stop | test [--harness H] "<text>" | make [--pick N]'
  );
  return 1;
}

if (
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  main().then(
    (code) => process.exit(code),
    (error) => {
      console.error(`voice: ${error instanceof Error ? error.message : error}`);
      process.exit(1);
    }
  );
}
/* c8 ignore stop */
