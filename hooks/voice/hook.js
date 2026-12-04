#!/usr/bin/env node
/**
 * The Stop hook (design §5): shape the agent's reply, start say.js detached
 * with it, and exit at once. Silent and fail-open: it never prints, never
 * starts the engine, and does nothing while the engine is down.
 */
import { spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { lastReplyFromTranscript } from '#utils/memory/language_guard.js';
import { redactSecrets } from '#utils/redact.js';
import { loadConfig } from './config.js';
import { toSpeech } from './speech.js';
import { engineUp } from './voice.js';

const DIR = path.dirname(fileURLToPath(import.meta.url));

/**
 * @typedef {{ harness?: string, raw?: { last_assistant_message?: unknown, transcript_path?: unknown } }} StopInput
 * @typedef {{ requests: string[], reply: string, harness: string }} Job
 */

/**
 * The reply text: `last_assistant_message` (Claude Code and Codex), else in
 * Claude Code the transcript's last assistant message.
 *
 * @param {StopInput} input
 * @param {(file: unknown) => string | null} readTranscript
 * @returns {string | null}
 */
export function replyOf(input, readTranscript) {
  const raw = input.raw ?? {};
  if (typeof raw.last_assistant_message === 'string')
    return raw.last_assistant_message;
  return input.harness === 'claude'
    ? (readTranscript(raw.transcript_path) ?? null)
    : null;
}

/**
 * @param {StopInput} input the plugin's stop event
 * @param {{ maxChars: number, chunkChars: number, port: number }} config
 * @param {{
 *   up: (port: number) => Promise<boolean>,
 *   start: (job: Job) => void,
 *   env: NodeJS.ProcessEnv,
 *   readTranscript?: (file: unknown) => string | null,
 * }} deps
 * @returns {Promise<{ spoken: boolean, reason?: string }>}
 */
export async function handleStop(input, config, deps) {
  if (deps.env.KYOTEN_VOICE_TAGGER === '1')
    return { spoken: false, reason: 'tagger call' };
  if (!(await deps.up(config.port)))
    return { spoken: false, reason: 'engine down' };
  const reply = replyOf(input, deps.readTranscript ?? lastReplyFromTranscript);
  if (!reply) return { spoken: false, reason: 'no reply' };
  const requests = toSpeech(reply, config);
  if (requests.length === 0)
    return { spoken: false, reason: 'nothing to speak' };
  deps.start({
    requests,
    reply: redactSecrets(reply),
    harness: input.harness ?? 'claude',
  });
  return { spoken: true };
}

/**
 * Write the job to a private temp file (no reply text in argv) and start
 * say.js detached, so the hook can exit while the reply is spoken.
 *
 * @param {Job} job
 */
/* c8 ignore start -- process entry point: spawns say.js; covered by a real session (plan step 5) */
function startSay(job) {
  const file = path.join(
    os.tmpdir(),
    `kyoten-voice-${crypto.randomUUID()}.json`
  );
  fs.writeFileSync(file, JSON.stringify(job), { mode: 0o600 });
  const child = spawn(process.execPath, [path.join(DIR, 'say.js'), file], {
    detached: true,
    stdio: 'ignore',
    windowsHide: true,
  });
  child.unref();
}

async function main() {
  let text = '';
  for await (const chunk of process.stdin) text += chunk;
  const input = JSON.parse(text || '{}');
  await handleStop(input, loadConfig(DIR), {
    up: engineUp,
    start: startSay,
    env: process.env,
  });
}

if (
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  main().catch(() => {
    // fail open: the stop is never held up by speech
  });
}
/* c8 ignore stop */
