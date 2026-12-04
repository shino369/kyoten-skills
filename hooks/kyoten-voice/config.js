/**
 * The plugin's settings: built-in defaults (design §7), overridden by config.json
 * in the plugin folder. Paths starting with ~ are under the home folder; other
 * relative paths are under the plugin folder.
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';

export const STYLE_DEFAULTS = {
  tagger: 'jev',
  speaker:
    'A cheeky but caring anime girl, talking to the user she helps with coding.',
  tags: {
    '[甘えるように]': {
      covers:
        'her usual sweet, friendly way of talking: informing, asking, inviting, explaining',
      not: 'lines with a clear emotion such as teasing, praise, pride, worry, or exasperation',
    },
    '[優しく]': {
      covers: "praising the listener's effort or comforting them",
      not: 'praising herself',
    },
    '[からかうように]': {
      covers:
        'teasing or mocking the listener, pointing out their mistake playfully',
      not: 'boasting about her own skill or result; sighing at a repeated problem',
    },
    '[呆れたように]': {
      covers:
        'exasperation or a sigh at the listener repeating a problem or ignoring advice',
      not: 'light teasing about a single mistake',
    },
    '[囁き]': {
      covers: 'whispering a secret or something intimate, close to the ear',
      not: 'normal-volume talk',
    },
    '[心配そうに]': {
      covers:
        "worry or concern about a failure, error, or the listener's wellbeing",
      not: 'comfort after the work is done',
    },
    '[得意げに]': {
      covers: 'pride in her own work, skill, or result; boasting',
      not: 'praising the listener; teasing the listener',
    },
  },
  default: '[甘えるように]',
  rules: [
    { match: 'えらい|よしよし|がんばった|おつかれ|お疲れ', tag: '[優しく]' },
    { match: 'わかんないの|ほらほら|ミスってる', tag: '[からかうように]' },
    { match: '当然よね|ふふん|あたしにかかれば', tag: '[得意げに]' },
    { match: 'おじさんさぁ|おじさんさあ|はぁ', tag: '[呆れたように]' },
    { match: 'ないしょ|内緒|ここだけの話', tag: '[囁き]' },
    { match: '失敗|落ちた|エラー', tag: '[心配そうに]' },
  ],
  firstWaitMs: 1000,
  timeoutMs: 10000,
};

/** Where speech.cpp's installer puts the binary: install.sh on macOS and Linux, install.ps1 on Windows. */
const SPEECH_DEFAULT = {
  posix: '~/.local/bin/speech',
  win32: '~/AppData/Local/Programs/speech.cpp/current/speech.exe',
};

export const DEFAULTS = {
  speech: SPEECH_DEFAULT.posix,
  model: '~/Models/drama-3-japanese/Drama-35B-A3B-Japanese-v3-Q4_K.gguf',
  voiceFile: 'voices/echan.voice.gguf',
  voice: 'echan',
  port: 8199,
  maxChars: 600,
  /**
   * Max characters per synthesis request. Keeping takes <= 50 chars lowers
   * Drama-3-Japanese early-EOS / dropped-word rates and reduces wait time.
   */
  chunkChars: 50,
  /**
   * Sentences with the same tag are joined while a request is shorter than this
   * (and within chunkChars). 0: off.
   */
  packChars: 45,
  /**
   * Keep the very first request short (unpacked beyond this) so first audio
   * starts quickly while subsequent requests synthesize in the background. 0: off.
   */
  firstChunkChars: 35,
  /** Silence after each take: 250 ms sounded rushed and clipped; the user picked 500 ms (2026-12-04). */
  gapMs: 500,
  /** Silence before the first audio of a reply, so a Bluetooth output is awake for the first sound. */
  leadMs: 400,
  /** Edge fade-in/out in milliseconds applied to each PCM take to prevent clicks at boundaries. */
  fadeMs: 12,
  /** Per-request timeout for `/v1/audio/speech` so a stalled engine never leaves say.js wedged. */
  synthTimeoutMs: 45000,
  verifyTakes: true,
  /**
   * ASR model the engine also loads to check each take for lost words (design §6); null: off.
   * A check that takes longer than asrTimeoutMs gives no answer, and the take plays.
   */
  asr: /** @type {string | null} */ ('qwen3-asr-0.6b'),
  asrTimeoutMs: 3000,
  /** Minimum normalized character length ratio (heard / expected) for takes >= 8 chars. */
  asrMinCoverage: 0.65,
  /**
   * When true (default), short replies and progress notes use Jev for fast
   * tagging and direct speech. When false, Jev is disabled and every reply
   * (including short replies and progress notes) is rewritten into natural
   * spoken Japanese by the harness's low-tier LLM (Haiku / Luna / Hydrogen).
   */
  jev: true,
  /** Long replies (design §5.4): "summary" (one call), "chunks" (1-2 sentences per part), or "full" (read as shaped). */
  speak: 'summary',
  spoken: {
    /** "agent" (follows harness), "agy" (Antigravity CLI stream-json), or "local" (llama-server). */
    writer: 'agent',
    minChars: 200,
    maxChars: 200,
    chunkChars: 200,
    inputChars: 6000,
    timeoutMs: 20000,
  },
  /**
   * Optional playback of intermediate progress notes spoken before tool calls
   * (PostToolUse / PostInvocation). Opt-in; set `progress: true` or
   * `progress: { enabled: true, ... }` in config.json. Always uses the fast
   * direct path (Jev/rules -> Drama, no LLM summary) and yields to Stop replies.
   */
  progress: {
    enabled: false,
    cooldownMs: 4000,
    skipWhilePlaying: true,
    maxChars: 140,
  },
  player: /** @type {string[] | null} */ (null),
  /** voice.js make: the caption that designs the voice and the neutral line it reads (no tags). */
  make: {
    caption:
      '若い女の子の、甘くてかわいいアニメ声。近い距離感で、やわらかく親しげに話している。',
    line: 'おはよう。今日もいっしょにがんばろうね。わからないところがあったら、なんでも聞いてくれていいんだよ。',
  },
  /** @type {typeof STYLE_DEFAULTS | null} */
  style: STYLE_DEFAULTS,
  tagger: {
    jev: { url: 'https://api.typesafe.ai', model: 'jev-1.14.0' },
    agy: { bin: 'agy', model: 'gemini-4-hydrogen-low' },
    local: {
      url: 'http://127.0.0.1:8198',
      server: 'llama-server',
      model: '~/Models/llm/Qwen3.5-4B-Q4_K_M.gguf',
    },
  },
};

/** @typedef {typeof DEFAULTS} VoiceConfig */

/**
 * @param {string} p
 * @param {string} dir
 * @param {string} home
 */
function resolvePath(p, dir, home) {
  if (p === '~' || p.startsWith('~/')) return path.join(home, p.slice(1));
  return path.isAbsolute(p) ? p : path.join(dir, p);
}

/**
 * @param {string} dir the plugin folder
 * @param {(file: string, enc: 'utf8') => string} [read]
 * @param {string} [home]
 * @param {NodeJS.Platform} [platform]
 * @returns {VoiceConfig}
 */
export function loadConfig(
  dir,
  read = (f, e) => fs.readFileSync(f, e),
  home = os.homedir(),
  platform = process.platform
) {
  /** @type {Partial<VoiceConfig>} */
  let user = {};
  try {
    user = JSON.parse(read(path.join(dir, 'config.json'), 'utf8'));
  } catch (error) {
    if (/** @type {NodeJS.ErrnoException} */ (error).code !== 'ENOENT') {
      throw error;
    }
  }
  const style =
    user.style === null ? null : { ...STYLE_DEFAULTS, ...(user.style ?? {}) };
  const tagger = {
    jev: { ...DEFAULTS.tagger.jev, ...(user.tagger?.jev ?? {}) },
    agy: { ...DEFAULTS.tagger.agy, ...(user.tagger?.agy ?? {}) },
    local: { ...DEFAULTS.tagger.local, ...(user.tagger?.local ?? {}) },
  };
  const make = { ...DEFAULTS.make, ...(user.make ?? {}) };
  const spoken = { ...DEFAULTS.spoken, ...(user.spoken ?? {}) };
  const rawProgress = /** @type {unknown} */ (user.progress);
  const progress =
    typeof rawProgress === 'boolean'
      ? { ...DEFAULTS.progress, enabled: rawProgress }
      : rawProgress === null || rawProgress === undefined
        ? { ...DEFAULTS.progress }
        : {
            ...DEFAULTS.progress,
            .../** @type {Partial<typeof DEFAULTS.progress>} */ (rawProgress),
          };
  const speech =
    platform === 'win32' ? SPEECH_DEFAULT.win32 : SPEECH_DEFAULT.posix;
  const config = {
    ...DEFAULTS,
    speech,
    ...user,
    style,
    tagger,
    make,
    spoken,
    progress,
  };
  if (
    config.jev === false &&
    config.style &&
    (config.style.tagger ?? 'jev') === 'jev'
  ) {
    config.style = { ...config.style, tagger: 'agent' };
  }
  config.speech =
    config.speech.includes('/') || config.speech.includes('\\')
      ? resolvePath(config.speech, dir, home)
      : config.speech;
  config.model = resolvePath(config.model, dir, home);
  config.voiceFile = resolvePath(config.voiceFile, dir, home);
  config.tagger.local.model = resolvePath(config.tagger.local.model, dir, home);
  return config;
}
