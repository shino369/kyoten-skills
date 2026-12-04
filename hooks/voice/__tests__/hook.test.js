import { describe, expect, test, vi } from 'vitest';
import { handleStop, replyOf } from '../hook.js';

const config = { maxChars: 600, chunkChars: 80, port: 8199 };
const japanese = 'できたよ、おじさん。テストも全部通ったの。';

/** @param {Partial<Parameters<typeof handleStop>[2]>} over */
function deps(over = {}) {
  return {
    up: vi.fn(async () => true),
    start: vi.fn(),
    env: {},
    ...over,
  };
}

describe('replyOf', () => {
  test('should take last_assistant_message when the harness sends it', () => {
    expect(
      replyOf(
        { harness: 'codex', raw: { last_assistant_message: japanese } },
        vi.fn()
      )
    ).toBe(japanese);
  });

  test('should read the Claude Code transcript when the message is missing', () => {
    const read = vi.fn(() => japanese);
    expect(
      replyOf(
        { harness: 'claude', raw: { transcript_path: '/t/s.jsonl' } },
        read
      )
    ).toBe(japanese);
    expect(read).toHaveBeenCalledWith('/t/s.jsonl');
  });

  test('should not read a transcript for other harnesses', () => {
    const read = vi.fn(() => japanese);
    expect(
      replyOf(
        { harness: 'codex', raw: { transcript_path: '/t/s.jsonl' } },
        read
      )
    ).toBeNull();
    expect(read).not.toHaveBeenCalled();
  });

  test('should give null without raw input', () => {
    expect(replyOf({ harness: 'claude' }, vi.fn())).toBeNull();
  });
});

describe('handleStop', () => {
  test('should start say.js with the shaped requests, the redacted reply, and the harness', async () => {
    const d = deps();
    const reply = `${japanese} API_KEY=sk-abcdefghijklmnopqrstuvwxyz123456`;
    const out = await handleStop(
      { harness: 'claude', raw: { last_assistant_message: reply } },
      config,
      d
    );
    expect(out).toEqual({ spoken: true });
    const job = d.start.mock.calls[0][0];
    expect(job.requests).toEqual([
      'できたよ、おじさん。',
      'テストも全部通ったの。',
    ]);
    expect(job.harness).toBe('claude');
    expect(job.reply).toContain('できたよ');
    expect(job.reply).not.toContain('sk-abcdefghijklmnopqrstuvwxyz123456');
  });

  test('should speak a continuation stop like any other', async () => {
    const d = deps();
    const input = {
      harness: 'codex',
      raw: { stop_hook_active: true, last_assistant_message: japanese },
    };
    expect(await handleStop(input, config, d)).toEqual({ spoken: true });
  });

  test('should pass at once inside the plugin own headless call', async () => {
    const d = deps({ env: { KYOTEN_VOICE_TAGGER: '1' } });
    expect(
      await handleStop(
        { harness: 'claude', raw: { last_assistant_message: japanese } },
        config,
        d
      )
    ).toEqual({
      spoken: false,
      reason: 'tagger call',
    });
    expect(d.up).not.toHaveBeenCalled();
  });

  test('should do nothing when the engine is down', async () => {
    const d = deps({ up: vi.fn(async () => false) });
    expect(
      await handleStop(
        { harness: 'claude', raw: { last_assistant_message: japanese } },
        config,
        d
      )
    ).toEqual({
      spoken: false,
      reason: 'engine down',
    });
    expect(d.start).not.toHaveBeenCalled();
  });

  test('should skip a reply that is not Japanese', async () => {
    const d = deps();
    const out = await handleStop(
      { harness: 'claude', raw: { last_assistant_message: 'All tests pass.' } },
      config,
      d
    );
    expect(out).toEqual({ spoken: false, reason: 'nothing to speak' });
    expect(d.start).not.toHaveBeenCalled();
  });

  test('should skip when there is no reply', async () => {
    const d = deps();
    expect(await handleStop({ harness: 'codex', raw: {} }, config, d)).toEqual({
      spoken: false,
      reason: 'no reply',
    });
  });
});
