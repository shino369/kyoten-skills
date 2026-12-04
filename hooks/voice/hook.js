#!/usr/bin/env node
/**
 * The Stop hook (design §5): shape the agent's reply, start say.js detached
 * with it, and exit at once. Silent and fail-open: it never prints (except `{}`
 * when invoked directly by agy with `--agy`), never starts the engine, and does
 * nothing while the engine is down.
 */
import { spawn } from 'node:child_process';
import crypto from 'node:crypto';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { findLastLine } from '#utils/harness/input.js';
import { lastReplyFromTranscript } from '#utils/memory/language_guard.js';
import { redactSecrets } from '#utils/redact.js';
import { loadConfig } from './config.js';
import { toSpeech } from './speech.js';
import { engineUp } from './voice.js';

const DIR = path.dirname(fileURLToPath(import.meta.url));

/**
 * @typedef {{
 *   harness?: string,
 *   raw?: {
 *     last_assistant_message?: unknown,
 *     transcript_path?: unknown,
 *     transcriptPath?: unknown,
 *     terminationReason?: unknown,
 *   },
 * }} StopInput
 * @typedef {{ requests: string[], reply: string, harness: string }} Job
 */

/**
 * Read the last final assistant reply from an Antigravity (`agy`) transcript.
 * Prefers `transcript_full.jsonl` next to `transcript.jsonl` when present so
 * long replies are never truncated, and skips intermediate tool-calling steps.
 *
 * @param {unknown} file
 * @returns {string | null}
 */
export function lastReplyFromAgyTranscript(file) {
  if (typeof file !== 'string' || !file) return null;
  let target = file;
  if (path.basename(file) === 'transcript.jsonl') {
    const full = path.join(path.dirname(file), 'transcript_full.jsonl');
    if (fs.existsSync(full)) target = full;
  }
  const entry = findLastLine(
    target,
    (e) =>
      e?.type === 'PLANNER_RESPONSE' &&
      (!Array.isArray(e.tool_calls) || e.tool_calls.length === 0) &&
      typeof e.content === 'string' &&
      e.content.trim() !== ''
  );
  return typeof entry?.content === 'string' ? entry.content : null;
}

/**
 * The reply text: `last_assistant_message` (Claude Code and Codex), else in
 * Claude Code the transcript's last assistant message, else in Antigravity
 * (`agy`) the transcript's last final `PLANNER_RESPONSE` on normal completion.
 *
 * @param {StopInput} input
 * @param {(file: unknown) => string | null} readTranscript
 * @param {(file: unknown) => string | null} [readAgyTranscript]
 * @returns {string | null}
 */
export function replyOf(
  input,
  readTranscript,
  readAgyTranscript = lastReplyFromAgyTranscript
) {
  const raw = input.raw ?? {};
  if (typeof raw.last_assistant_message === 'string') {
    return raw.last_assistant_message;
  }
  if (input.harness === 'claude') {
    return readTranscript(raw.transcript_path) ?? null;
  }
  if (input.harness === 'agy') {
    if (
      typeof raw.terminationReason === 'string' &&
      raw.terminationReason !== '' &&
      raw.terminationReason !== 'NO_TOOL_CALL'
    ) {
      return null;
    }
    return readAgyTranscript(raw.transcriptPath ?? raw.transcript_path) ?? null;
  }
  return null;
}

/**
 * @param {StopInput} input the plugin's stop event
 * @param {{ maxChars: number, chunkChars: number, port: number }} config
 * @param {{
 *   up: (port: number) => Promise<boolean>,
 *   start: (job: Job) => void,
 *   env: NodeJS.ProcessEnv,
 *   readTranscript?: (file: unknown) => string | null,
 *   readAgyTranscript?: (file: unknown) => string | null,
 * }} deps
 * @returns {Promise<{ spoken: boolean, reason?: string }>}
 */
export async function handleStop(input, config, deps) {
  if (deps.env.KYOTEN_VOICE_TAGGER === '1') {
    return { spoken: false, reason: 'tagger call' };
  }
  if (!(await deps.up(config.port))) {
    return { spoken: false, reason: 'engine down' };
  }
  const reply = replyOf(
    input,
    deps.readTranscript ?? lastReplyFromTranscript,
    deps.readAgyTranscript ?? lastReplyFromAgyTranscript
  );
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
  const directAgy = process.argv.includes('--agy');
  let text = '';
  for await (const chunk of process.stdin) text += chunk;
  const parsed = JSON.parse(text || '{}');
  const input = directAgy ? { harness: 'agy', raw: parsed } : parsed;
  try {
    await handleStop(input, loadConfig(DIR), {
      up: engineUp,
      start: startSay,
      env: process.env,
    });
  } finally {
    if (directAgy) process.stdout.write('{}');
  }
}

if (
  process.argv[1] &&
  path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)
) {
  main().catch(() => {
    if (process.argv.includes('--agy')) process.stdout.write('{}');
    // fail open: the stop is never held up by speech
  });
}
/* c8 ignore stop */
