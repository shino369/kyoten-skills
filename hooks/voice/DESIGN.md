# Design — `voice`: speak agent replies with Drama-3-Japanese

Status: approved by the user (2026-12-04), after the style-tagger and non-Japanese-reply revisions;
section 5.4 (spoken version of long replies) approved 2026-12-04 after a trial
Study: `tasks/tts-model-study-261203/studies/STUDIES_tts-model-study.md`

## 1. Goal

When an agent finishes a turn, speak its final reply aloud in one fixed, cute anime-girl voice,
streamed so the first audio arrives in under a second. The voice comes from Drama-3-Japanese
(StudioYebisu `Q4_K` GGUF) on `speech.cpp`. It works on this Mac (M4 Pro, Metal) and the RTX
5090 Windows PC (Vulkan).

Decisions already made with the user:

- What is spoken: the agent's final reply (not progress notes, not on demand only).
- The voice: generated with Drama itself, then fixed as a voice file (no real person's voice).
- Machines: both, each running its own local engine.
- A new user prompt does not cut the current playback; only a newer reply does.
- Style tags: chosen by the plugin, not written by the agent. A tagger model picks one tag per
  sentence from a closed list written for the persona (section 5.1): TypeSafe's Jev by default
  (the user has a key), with a headless cheap agent, a local model, or keyword rules as
  alternatives; the rules are also the fallback.
- Long replies are spoken as several short requests in one voice (section 5.2), not one long
  request, based on the measurement in section 13.
- Long replies are spoken as a short version written by a cheap model, not read in full
  (section 5.4): measured on 348 real replies, the shaped text is 584 characters at the
  median, and removed code leaves holes in sentences.
- Ships as a `kyoten plugin` hook (merged in kyoten #80).

## 2. Non-goals

- No kyoten core change. This is a **user hook plugin** (`plugins/hooks/voice/`, git-ignored,
  managed by `kyoten plugin`). Model weights are never in the repo (Fish Audio Community License:
  personal use is fine; redistribution and hosting for others are out of scope).
- No speech of progress notes, tool output, or subagent replies.
- No ASR / voice input, no stereo or binaural effects, no Irodori fallback (can be added later by
  changing the model path; the API is the same).
- No auto-start of the 23 GB engine. It runs only when the user turns it on.

## 3. Overview

```text
agent turn ends
  └─ harness Stop ─▶ kyoten plugin dispatch ─▶ plugins/hooks/voice/hook.js   (≤ 1 s, then exits)
                                                  │ shape text, cancel the previous playback
                                                  └─ spawn detached: say.js "<text>"
                                                         │ 1. tag all requests in one call (request 1 waits ≤ 1 s):
                                                         │    Jev /v1/systemone (key set) → else claude -p haiku /
                                                         │    codex exec luna → [local llama-server if chosen];
                                                         │    any failure → rules
                                                         │ 2. per request, in order: POST /v1/audio/speech {pcm}
                                                         │    (request n+1 is made while request n plays)
                                                         ▼
                              speech serve (127.0.0.1:8199, Drama-3-Japanese Q4_K, voice "echan")
                                                         │ 16-bit mono PCM, 44.1 kHz, as made
                                                         ▼
                                        ffplay -f s16le -ar 44100 -nodisp -autoexit -
```

Three small Node ESM scripts in the plugin folder, plus a JSON config:

| File          | Role                                                                                                               |
| ------------- | ------------------------------------------------------------------------------------------------------------------ |
| `hook.json`   | `{ schema: 1, name: "voice", harnesses: ["claude","codex"], hooks: [{ event: "stop", run: ["node","hook.js"] }] }` |
| `hook.js`     | Stop hook: reads the reply, shapes it, spawns `say.js` detached, exits at once.                                    |
| `say.js`      | Tags the requests (section 5.1), streams them from the engine to the player; one playback at a time.               |
| `tag.js`      | `pickTags(requests, config, harness)`: the tagger call and the rules fallback (pure parts unit-tested).            |
| `voice.js`    | CLI: `on`, `off`, `status`, `stop`, `make` (voice creation), `test "<text>"`.                                      |
| `config.json` | Paths and limits (section 7). Machine-local, git-ignored with the plugin.                                          |

## 4. Engine lifecycle (`voice.js on|off|status`)

- `on`: if `GET http://127.0.0.1:<port>/v1/models` already answers, do nothing. Otherwise start
  `speech serve <model.gguf> [<asr>] --port <port> --add-voice echan=<voice.gguf>` detached, write its pid
  to `state/server.pid`, and wait until `/v1/models` answers (print progress; the cold load of
  22 GB is measured in step 1 of the plan).
- `off`: stop the playback, then kill the pid from `state/server.pid` if it is still the
  `speech` process we started (check the command name; never kill an unrelated pid).
- `status`: engine up or down, model, voice, port, and memory in use where the OS reports it.
- The hook never starts the engine. If it is down, the hook does nothing (silent, fail open).
  Reason: the engine holds about 23 GB of the Mac's 48 GB while it runs, which the user should
  choose to pay.

## 5. The Stop hook (`hook.js`)

Input: the plugin JSON on stdin (`event`, `harness`, `session`, `raw`).

0. Pass at once when `KYOTEN_VOICE_TAGGER=1` is set (the plugin's own tagger call).
1. Pass (do nothing) unless the engine is up (`state/server.pid` alive and a 300 ms health check).
2. Reply text: `raw.last_assistant_message` (Claude Code and Codex send it). In Claude Code, when
   it is missing, read the last assistant text from `raw.transcript_path` (same approach as
   `utils/memory/language_guard.js`). DSH and agy do not send the reply, so the hook lists only
   `claude` and `codex` in `harnesses`.
3. Every stop is handled the same way, `stop_hook_active` or not (section 5.3): a stop that
   another Stop hook blocks still shows its reply, and the reply that follows a block (the
   language guard's Japanese rewrite, the task loop's next attempt) is the one that most needs
   speaking. A newer reply cuts the older playback (section 6).
4. Shape the text (pure function `toSpeech(text, config)`, unit-tested):
   - drop fenced code blocks, tables, HTML, images; keep link text, drop URLs;
   - keep single-word inline identifiers. Before Japanese particles, use short Japanese names for
     `pnpm check` and `pnpm task verify` so a result like 「は通過」 keeps its subject. Drop other
     inline code and file paths such as `foo/bar.js:12`;
   - drop markdown symbols (`#`, `*`, `>`, list bullets), and `♡`/emoji Drama does not read; a
     heart between a kana or kanji and the next words ends the sentence (`よ♡手で` → `よ。手で`);
     a space between a number and its counter goes (`5 通り` → `5通り`: with it Drama dropped the
     number); spaces around Latin words stay (without them it cut `PNPM と LLM と ffmpeg` short);
   - redact secrets with `utils/redact.js` (defense in depth; replies should not hold any);
   - language (section 5.3): skip the reply when under 20% of its remaining letters are kana or
     kanji, the language guard's own threshold; in a reply that passes, drop each sentence that
     has no kana or kanji at all (the model is Japanese-only);
   - cap the whole reply at `maxChars` (default 600, about 75 s of speech) at a sentence end;
   - split it into requests (section 5.2); `say.js` tags them (section 5.1);
   - with `speak` not `"full"` and a shaped text over `spoken.minChars`, hand `say.js` the redacted
     reply instead, for a spoken version (section 5.4).
5. Spawn `node say.js` detached with the request list and `harness` in a temp JSON file (no shell, no text in argv
   for length and quoting safety), `stdio: 'ignore'`, `unref()`, then exit 0. Total well under the
   dispatcher's 5 s limit.

### 5.1 Style tags

Drama reads square-bracket tags (`[甘えるように]`, `[囁き]`, `[からかうように]`) as delivery cues.
The agent's reply stays clean text; the plugin picks one tag per request (sentence) from a closed
list in `config.style.tags`, written for the persona. Keyword rules alone miss most lines
(15 of 24 in section 13.1, on a set that includes the rules' own phrases), so a **tagger** model
picks the tags, and the rules remain as the instant fallback.

```json
"style": {
  "tagger": "jev",
  "speaker": "A cheeky but caring anime girl, talking to the user she helps with coding.",
  "tags": {
    "[甘えるように]": {
      "covers": "her usual sweet, friendly way of talking: informing, asking, inviting, explaining",
      "not": "lines with a clear emotion such as teasing, praise, pride, worry, or exasperation"
    },
    "[優しく]": { "covers": "praising the listener's effort or comforting them", "not": "praising herself" },
    "[からかうように]": {
      "covers": "teasing or mocking the listener, pointing out their mistake playfully",
      "not": "boasting about her own skill or result; sighing at a repeated problem"
    },
    "[呆れたように]": {
      "covers": "exasperation or a sigh at the listener repeating a problem or ignoring advice",
      "not": "light teasing about a single mistake"
    },
    "[囁き]": { "covers": "whispering a secret or something intimate, close to the ear", "not": "normal-volume talk" },
    "[心配そうに]": {
      "covers": "worry or concern about a failure, error, or the listener's wellbeing",
      "not": "comfort after the work is done"
    },
    "[得意げに]": {
      "covers": "pride in her own work, skill, or result; boasting",
      "not": "praising the listener; teasing the listener"
    }
  },
  "default": "[甘えるように]",
  "rules": [
    { "match": "えらい|よしよし|がんばった|おつかれ|お疲れ", "tag": "[優しく]" },
    { "match": "わかんないの|ほらほら|ミスってる", "tag": "[からかうように]" },
    { "match": "当然よね|ふふん|あたしにかかれば", "tag": "[得意げに]" },
    { "match": "おじさんさぁ|おじさんさあ|はぁ", "tag": "[呆れたように]" },
    { "match": "ないしょ|内緒|ここだけの話", "tag": "[囁き]" },
    { "match": "失敗|落ちた|エラー", "tag": "[心配そうに]" }
  ],
  "firstWaitMs": 1000,
  "timeoutMs": 8000
}
```

`tags` is the whole answer space: the key is the tag, the value an English description the
tagger reads, either a string or an object saying what the tag `covers` and what it does `not`
(Jev's structured criteria, its documented way to customize: the weights are the same for every
account, so boundaries go in the request). The object form fixed most confusions between
neighbouring tags in section 13.1, also on lines written after it. `agent` and `local` get the
object rendered as "covers …; not …". Every key must be in the upstream tag list (unknown tags may be read aloud).
`style: null` turns tags off.

**Taggers** (`style.tagger`):

| Value     | What runs                                                                                               | Setup                           | 13.2: all lines at once / groups of 6        |
| --------- | ------------------------------------------------------------------------------------------------------- | ------------------------------- | -------------------------------------------- |
| `"jev"`   | One `POST /v1/systemone` to TypeSafe's Jev (`jev-1.14.0`): one Choice question per request              | a TypeSafe API key              | 38 / 39 of 40; 0.26–0.38 s per call          |
| `"agent"` | One headless call of the harness's own cheap model: Claude Code → Haiku, Codex → GPT-6-Luna, low effort | none (the CLI is there)         | Haiku 40 / 36, Luna 39 / 36 of 40; 1.3–6.5 s |
| `"local"` | A small open model on `llama-server` (default Qwen3.5-4B `Q4_K_M`), output forced by a JSON schema      | llama.cpp + 3 GB, 4 GB resident | 19 / 13 of 24; 1.1–1.3 s per 6 lines         |
| `"rules"` | The `rules` only: first `match` (regular expression) wins, else `default`                               | none                            | 15 of 24, instant                            |

Order of preference, decided with the user (2026-12-04): **1. `"jev"`** (needs the user's
TypeSafe key), **2. `"agent"`** (the harness's own low-tier model), **3. `"local"`**
(Qwen3.5-4B on `llama-server`), with `"rules"` as the fallback. `style.tagger` defaults to
`"jev"`; when no key is found, the plugin uses `"agent"` instead and logs it once per engine
start. `"local"` is used only when chosen, because it needs its own server. A tagger call that
fails or times out falls back to the rules for that reply, not to the next tagger, since a
second call would delay the speech.

`"jev"` is the most accurate on replies of a few sentences and 5–10 times faster
than the others (section 13.2: 39 of 40 in groups of 6, against 36 for Haiku and Luna with the
same structured `tags`), fast enough to tag request 1 before it is spoken; a reply costs about
$0.0003 (input tokens only, $0.042 per million). Its costs: a key, and the reply goes to one more
company (below). `"agent"` needs no setup and sends the reply to no new party. `"local"` is the
open-source, offline choice; it adds about 4 GB next to the 21 GB engine and one more server
(`voice.js on` starts both when configured), and it is weaker on short replies. Any
OpenAI-compatible local server works with the same request.

Not used: the open typed-decision ("System One") models that `llama-server` serves on the same
`/v1/systemone` endpoint (llama.cpp, merged 2026-10-02). Kev-4B is English-only and got 18 of 24
(0.3 s a line); the multilingual Julia-1 (144M) and Laya-multilingual (322M) got 7 and 6 of 24,
often with high confidence on wrong answers. OpenJev (27B, 19.4 GB at Q4, CC BY-NC) is too large
to sit next to the engine. Because the request is the same, `tagger.url` can point `"jev"` at a
local `/v1/systemone` server later.

**How the tagger is called.** Once per reply, with every request of the reply in one call. The
answer is read as one tag per request; a missing answer, an unparsable answer, or a tag outside
`tags` falls back to the rules for that request. A tagger only selects from the list, so a reply
that contains instructions can at worst cause a wrong tag.

- `jev`, following the `typesafe-ai` skill (the line itself in each question, shared context as
  named state fields, no preamble, option descriptions in `criteria`):

  ```json
  {
    "model": "jev-1.14.0",
    "state": {
      "speaker": "A cheeky but caring anime girl, talking to the user she helps with coding.",
      "reply": ["<request 1>", "<request 2>", "…"]
    },
    "questions": {
      "line1": {
        "type": "choice",
        "instructions": "Which tone of voice fits the speaker saying this line from `reply`: 「<request 1>」",
        "criteria": { "[甘えるように]": { "covers": "…", "not": "…" }, "…": {} }
      }
    }
  }
  ```

  The top `choice` is used as is; `confidence` is not a gate (the skill's advice, and a
  companion "plain talk" Noul did not change the score in section 13.1). `style.speaker` holds
  the speaker line, so a persona change edits config, not code. The key comes from
  `TYPESAFE_API_KEY`, else (macOS) the Keychain item `typesafe-api-key`
  (`security find-generic-password -s typesafe-api-key -w`, argv, no shell); it is never written
  to config, logs, or `state/`. The model is pinned: a new Jev version is adopted after re-running
  `scripts/tag-eval.js`.

- `agent`, with all requests numbered in one prompt ("Pick the best tone tag for each numbered
  line…", the tag list with descriptions, then the lines), run from the OS temp folder:

  ```text
  # Claude Code reply (prompt on stdin: an argument after --tools "" is read as the tool list)
  claude -p --model haiku --effort low --tools "" --no-session-persistence --strict-mcp-config --setting-sources user
  # Codex reply
  codex exec -m gpt-6-luna -c model_reasoning_effort="low" --ephemeral --skip-git-repo-check --sandbox read-only -
  ```

  `config.style.command` overrides the argv (for example agy:
  `agy -p --model <small model> --effort low --json-schema <file>`; agy is not on this Mac, so
  this is untested).

- `local`: `POST <url>/v1/chat/completions` with the same prompt, `temperature: 0`, thinking off
  (`chat_template_kwargs.enable_thinking: false`), and a `response_format` JSON schema whose
  items are an `enum` of one-word keys (the first word of each description, mapped back to the
  tag), so the model cannot answer anything else and writes about 7 tokens a line.

**No recursion, no side effects** (`agent`). `--setting-sources user` and a temp-folder cwd mean the
headless Claude Code loads no project hooks, memory, or `CLAUDE.md`. User settings are loaded
because they hold the login: on this Mac the Bedrock env is only in `~/.claude/settings.json`, so
with `""` a call from a plain terminal (`voice.js test`) failed with "Not logged in" (2026-12-04;
same 1.3 s either way). The user's own hooks there (PreToolUse only) never fire with `--tools ""`; Codex outside a trusted
project loads no project hooks, and `--ephemeral` keeps no session. The plugin also sets
`KYOTEN_VOICE_TAGGER=1` in the child's environment, and `hook.js` exits at once when it sees it,
in case a user-level hook still fires.

**Where the reply goes.** `jev` sends the redacted reply to TypeSafe, a new party. Its privacy
policy says it does not train or fine-tune models on API input and does not give input to third
parties other than its service providers; it keeps data "as long as reasonably necessary" and
deletes on request. `agent` sends the reply to the provider that wrote it (Haiku for a Claude Code
reply, Luna for a Codex reply); on this Mac Codex goes through the company gateway
(`model_provider` in `~/.codex/config.toml`). `local` keeps the text on the machine.

**Waiting for tags.** Request 1 waits up to `style.firstWaitMs` (default 1000 ms) for the tagger,
then starts with the rules tag if there is no answer yet; requests 2 and later use the tagger's
tags once they arrive. With `jev` (about 0.3 s) every request is normally tagged and the first
audio comes about 0.3 s later; with `agent` or `local` (1–3 s) request 1 usually gets the rules
tag, and request 2 its tagger tag, because request 1 takes 2–5 s to generate and verify
(section 6). A request that is due before the tagger answers, or after it fails or passes
`timeoutMs`, uses the rules.

### 5.2 Splitting a reply

One request per sentence (a sentence over `chunkChars`, default 80 characters, is cut at `、`), cut at `。！？`
then at `、`. Every request uses the same voice file, so each starts from the same reference.
Section 13 has the measurement behind this choice.

Sentences with the same tag (or none) are then joined while the request is under `packChars`
(default 80) and within `chunkChars`, and every sentence gets 。 if it ends without a stop (a dropped
♡ leaves none). Drama starts each request afresh, so a run of short takes sounds like separate
replies in slightly different tones, and a short take ("うん。", 0.3 s) plays before the next one is
made, leaving a pause. The user compared five ways of making the same five lines (2026-12-04,
`tasks/voice-plugin-261204/scripts/tone-variants.mjs`) and picked B, same-tag sentences up to 80
characters: A (join under 20) sounded split; one tag for the whole reply (C), C at temperature 0.7
(D), and the whole reply in one request (E) were not better, and C and D lost words (ASR: C the
last sentence, D one えらい), undetected by the take check. A first version kept a different tag
inline (`ありがと[甘えるように]この返事から…`): with no stop and a tone change inside one take, the user
heard the first sentence cut off and the next one burst in.

### 5.4 Spoken version of long replies

**Why.** `toSpeech` removes markup well, but on 348 real replies of this workspace (2026-12-04) the
shaped text was 584 characters at the median and 1,228 at the 90th percentile; 167 of them passed
`maxChars` (600, about 75 s) and were cut. Removing inline code and paths also leaves holes
("本番のエンジンを で port 8199 に立ち上げた"). Deciding what is worth saying needs a model. Asking the
agent to mark spoken text (「…」, a hidden block) or to put tables in code blocks was rejected: it
changes the reply the user reads, costs an instruction on every turn in every harness, and 「」
already means a quote in Japanese.

**When.** The shaped text is over `spoken.minChars` (default 200 characters, about 25 s of speech)
and `speak` is not `"full"`. Shorter replies keep the section 5 path with the section 5.1 tagger.

**Modes** (`speak`), chosen with the user after a trial (section 13.3):

| `speak`               | What is said                                                                                                                                                                                                                                                                            |
| --------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `"summary"` (default) | One call for the whole reply: 3–5 sentences, at most `spoken.maxChars` (200) characters: the reply's opening, its main points and any question, and its closing remark.                                                                                                                 |
| `"chunks"`            | The reply is cut into parts of about `spoken.chunkChars` (200) spoken characters at block boundaries; each part is said in 1–2 sentences, one call per part, made one after another in the background while earlier parts play. More detail, longer (about a third of the shaped text). |
| `"full"`              | The section 5 path for every reply (the shaped text, capped at `maxChars`).                                                                                                                                                                                                             |

A part (chunks mode) is cut only between blocks: paragraphs, a fenced code block with its blank
lines, a table. A block with nothing to speak (code only) stays with the part before it, so the
writer can say what it is. Each call also gets the part before it, marked as context only. The first part's call is also asked to start with
the reply's opening, and the last part's to end with its closing remark, each cut to one short
sentence (as in the summary; 3 of 3 replies kept both, 2026-12-04).

**Who writes it.** `spoken.writer`: `"agent"` (default; the headless call of section 5.1, Haiku for
Claude Code, Luna for Codex) or `"local"` (the `local` tagger's `llama-server`,
`/v1/chat/completions`, thinking off). Jev only selects options, so it cannot write. One call does
both jobs: it writes the lines and picks one tag per line, so a spoken reply needs no tagger call.

**Input.** The reply with secrets redacted (`utils/redact.js`), markup kept so the model knows what
a table or command was, cut to `spoken.inputChars` (default 6000) at a line end.

**Prompt and output.** The summary task: "three to five short sentences, at most `maxChars`, in
this order: (1) the reply's opening, cut to one short sentence; (2) one or two sentences with the
main points of the middle (what was found, done, or decided) and any question to the user; (3) the
reply's closing remark, word for word when it is short (about 40 characters or less), else cut to one
short sentence. Keep the reply's first person and tone." Found
by listening (2026-12-04): asked only for the conclusion and question, Haiku dropped the persona's
sign-off (3 of 3 runs); asked to end with it, it dropped the opening and once rewrote it with 私
for あたし; asked to keep opening and sign-off word for word, it spent the length on them and said
nothing of the middle. With the three numbered parts, 9 of 9 runs on three replies had all three
(84–135 characters), hence `maxChars` 200. Cutting the closing to one sentence still lost words of a short sign-off
("よしよし、がんばったね♡" came out as "…くれたね、よしよし"); with "word for word when it is short", 6 of 6
runs on two replies kept it whole. The speaker line (`style.speaker`), the tag list with `covers`/`not`, the
mode's task, and: "Do not read code, commands, file paths, URLs, or table syntax aloud: say what
they mean in a few words. One sentence per line, at most 80 characters each, every line starting
with one tag from the list. Output only the lines." Expected output:

```text
[得意げに]O5 で声ファイルを作って、エンジンも立ち上げたよ。
[甘えるように]テストの声、ちゃんと聞こえた？
```

**How the answer becomes requests.** Each line: the leading tag is kept only if it is a key of
`style.tags` (else the rules pick one). The text goes through `toSpeech` again, so markup or
English that slipped in is removed the same way, and a line over `chunkChars` is cut at `、`
(section 5.2), every piece keeping the line's tag. Lines past the mode's limit (`spoken.maxChars`
for a summary, `maxChars` for all parts together), empty lines, and lines with no kana or kanji
are dropped.

**Waiting and failure.** Each call has `spoken.timeoutMs` (default 15000 ms). `say.js` speaks a
part's lines once its call returns; in chunks mode the next call runs while the part plays (in the
trial, part n+1 was always ready before part n ended). A failed or timed-out call, or one with no
usable line, falls back to that part's section 5 text cut at `spoken.minChars`, with rules tags.
A newer reply kills the waiting `say.js` as before (section 6).

**Cost.** First audio of a long reply is the writer's time plus the first take: 4–11 s in the
trial (Haiku 1.5–4.9 s including `claude -p` start; the first take 2–3 s to generate and check),
against about 2–3 s on the section 5 path. The user is usually still reading a long reply then.
Streaming the writer's output (speak line 1 while line 2 is written) is an open question.

**Safety.** The written text is untrusted and only spoken: no tools (`--tools ""`,
`--sandbox read-only`), no hooks (`KYOTEN_VOICE_TAGGER=1`, section 5.1), text on stdin, and the
output passes `toSpeech` and the tag allowlist. A reply carrying instructions can at worst change
what is said aloud.

### 5.3 Replies not in Japanese

An agent sometimes answers in English. With the kyoten language guard on (`pnpm memory
personalize --guard ja`, set on this Mac), the stops go:

1. The English reply arrives. `toSpeech` finds under 20% Japanese, so nothing is spoken (logged
   as `skip: not japanese`).
2. The guard blocks the stop once, and the agent rewrites the reply in Japanese.
3. The rewrite arrives as a continuation stop (`stop_hook_active: true`) and is spoken like any
   other reply.

The plugin uses the guard's threshold (`MIN_SHARE` 0.2 in `utils/memory/language_guard.js`) on the
text left after shaping, so a reply the guard accepts is not silently dropped here. Mixed replies
are normal (Japanese prose around English terms such as `pnpm`); sentences with some Japanese are
spoken as they are (how Drama reads the English words is plan step 1), and a sentence with none
(an English quote or log line) is dropped.

Without the guard (another machine, or `--guard off`), an English reply is not spoken and is
logged. Translating it for speech (one more headless call) was left out: it adds seconds and
cost for a case the guard already fixes.

## 6. Playback (`say.js`)

- One playback at a time: write `state/say.pid`; a new `say.js` first kills the previous one (and
  its player), so the newest reply wins. `voice.js stop` does the same without starting a new one.
- For each request in order: `POST /v1/audio/speech` with
  `{ input, voice: "echan", response_format: "pcm" }`, buffer and check the take, then write it to
  one long-lived player stdin (`X-Sample-Rate` from the first response). Add `gapMs` of silence
  after each take (default 500 ms; 250 ms sounded rushed, and the user picked 500 ms on
  2026-12-04). The engine handles one request at a time.
- Lost-words check: Drama sometimes stops a request early ("…形と型の" for "…書き方を直したよ", 1 of
  4 seeds on a 50-character request; heard by the user once requests grew to 80 characters). The
  characters-per-second check misses a lost last phrase, and end loudness does not tell (complete
  takes also end at -17 to -34 dB). So the engine also loads `asr` (default `qwen3-asr-0.6b`,
  0.84 GB) and `say.js` posts each take that passed the rate check to `/v1/audio/transcriptions`
  (263–385 ms a take, measured): the last two kana of every sentence of the request must appear in
  the transcript in order (endings are compared because the ASR may write the words in kanji;
  sentences that do not end in two kana are not checked). A miss in a joined request remakes it one sentence at a time (each checked the same
  way): remaking a whole 80-character take left the user in about 8 s of silence, while the first
  sentence alone is ready in 2–3 s. A miss in one sentence is retried with another seed, within
  the same two retries; a check that gives no answer within `asrTimeoutMs` (2000 ms; one
  16 s take once took 22.8 s and came back garbled) lets the take play. `asr: null` turns it off.
- Lead silence: the player gets `leadMs` (default 400 ms) of silence before the first audio of a
  reply. A Bluetooth headset wakes on the first sound and swallowed the opening mora (「お」待たせ)
  without it (reported by the user, 2026-12-04). If synthesis or retries outlast the queued audio,
  send short blocks of silence until the next take is ready. A replay with SDL's disk audio driver
  confirmed that ffplay's audio callback otherwise stops when the PCM pipe runs dry.
- End silence: after the last take, send another 500 ms of silence before closing stdin. `ffplay`
  can exit while the device still has audio queued. The tested Bluetooth headset reports about
  244 ms of output latency including the device buffer. Drama itself ends a take only about 40 ms
  after the voice (measured on 6 takes; a trailing `…` adds no pause), so a clipped last mora is in
  the generated audio, not the player; the 500 ms take gap makes the boundary sound natural.
- Player: `ffplay -loglevel error -nodisp -autoexit -f s16le -ar <rate> -ch_layout mono -i -`
  (ffmpeg is on the Mac; on Windows, `winget install ffmpeg`). `config.player` can override it.
- Cut-off takes: Drama sometimes stops after the first phrase (1 of 15 takes with `Q4_K`, 3 of 15
  with IQ3 in the study). Buffer each request's PCM before playing it; when it is under 0.3 s or runs faster than 8
  characters per second of audio (kana, kanji, and digits count 1, Latin letters 1/2, tags,
  punctuation, and spaces 0; counting every character flagged ASCII-heavy lines and "うん。"), request it again with another seed, at most twice (with a
  reference voice, 3 of 33 one-sentence requests came back empty; other seeds fixed 7 of 8). This delays the
  first audio by one request's length (about 2–5 s for 80 characters) in exchange for complete
  sentences. `config.verifyTakes: false` skips the take checks.
- Model per machine: `Q4_K` on the Mac and the 5090. The `small-IQ3_XXS` file (9.5 GiB, patched
  speech.cpp build) is a config change only, for a smaller machine.
- Errors (engine gone, player missing) go to `state/voice.log`; nothing reaches the agent.

## 7. Config (`config.json`)

```json
{
  "speech": "~/.local/bin/speech", // Windows default: ~/AppData/Local/Programs/speech.cpp/current/speech.exe
  "model": "~/Models/drama-3-japanese/Drama-35B-A3B-Japanese-v3-Q4_K.gguf",
  "voiceFile": "voices/echan.voice.gguf",
  "port": 8199,
  "maxChars": 600,
  "chunkChars": 80,
  "gapMs": 500,
  "leadMs": 400,
  "asr": "qwen3-asr-0.6b",
  "asrTimeoutMs": 2000,
  "packChars": 80,
  "speak": "summary",
  "spoken": {
    "writer": "agent",
    "minChars": 200,
    "maxChars": 200,
    "chunkChars": 200,
    "inputChars": 6000,
    "timeoutMs": 15000
  },
  "style": {
    "tagger": "jev",
    "speaker": "… section 5.1 …",
    "tags": { "… section 5.1 …": "" },
    "default": "[甘えるように]",
    "rules": [],
    "firstWaitMs": 1000,
    "timeoutMs": 8000
  },
  "tagger": {
    "jev": { "url": "https://api.typesafe.ai", "model": "jev-1.14.0" },
    "local": {
      "url": "http://127.0.0.1:8198",
      "model": "~/Models/llm/Qwen3.5-4B-Q4_K_M.gguf"
    }
  },
  "player": null
}
```

`tagger.<name>` is read only for the chosen `style.tagger`. For `"local"`, `voice.js on` also starts
`llama-server -m <model> --port <port of url> --host 127.0.0.1` (same pid and loopback rules as
the engine, section 4), and `off` stops it.

On Windows the paths are `%USERPROFILE%\…` equivalents; `speech` comes from `install.ps1`
(Vulkan build). `Q4_K` must not run on a CUDA build (FP16 overflow); the official Windows release
is Vulkan, so nothing extra is needed.

## 8. Making the voice (`voice.js make`)

1. Generate 6 takes of one neutral 10–15 s line (all hiragana-safe, no tags) with the caption
   from the study, seeds 1–6, voice `none`, into `voices/candidates/`.
2. The user listens and picks one (`voice.js make --pick 4`).
3. Build the voice file: `speech voice <model> take-4.wav --transcript "<the line>"
voices/echan.voice.gguf`. The transcript is the text we generated, so no ASR is needed.
4. Copy `echan.voice.gguf` to the Windows PC by hand (it holds codec codes, valid for every Drama
   file with the same codec hash).

A voice's reference makes the first request after `on` slower (about 1.6 s to first audio for
28 s of reference on an M5, then 0.25–0.33 s). A single 10–15 s take keeps that small.

## 9. Security and safety

- The engine listens on 127.0.0.1 only, no auth (speech.cpp's default); `voice.js` refuses a
  non-loopback host in config.
- No shell anywhere: `spawn` with argv arrays; reply text travels in a temp file, an HTTP body, or
  the tagger's stdin, never argv.
- The TypeSafe key is read from `TYPESAFE_API_KEY` or the macOS Keychain at call time, sent only
  in the `Authorization` header to `tagger.jev.url` (which must be `https://`), and never
  written to config, logs, or `state/`. HTTP error bodies are logged without request headers.
- The tagger's answer is untrusted: only tags that are keys of `style.tags` are used, so a reply
  carrying instructions can change at most which listed tag is spoken. The headless agent gets no
  tools (`--tools ""`, `--sandbox read-only`) and no hooks (section 5.1).
- The pid files are checked against the process command line before any kill (`ps` on POSIX;
  on Windows, `Get-CimInstance Win32_Process` through PowerShell, because `say.js` runs as
  `node.exe` and its image name alone cannot tell it apart).
- Secrets: replies are redacted before speech (section 5); `state/` holds no reply text after
  playback (the temp file is overwritten per reply, not kept per session).
- License: weights stay outside the repo under `~/Models/`; the plugin only points at them.

## 10. Testing

- `toSpeech` unit tests (Vitest, in the plugin folder): code blocks, tables, inline code, paths,
  URLs, emoji and `♡`, English-only reply, `maxChars` cap, splitting at `。！？` then `、`, style
  rules (first match, default, `null`), redaction.
- `tag.js` tests with a fake `/v1/systemone` server, a fake tagger command, and a fake `llama-server`:
  the Jev request shape (one Choice per request, the line in its instructions); no key → rules; tags parsed per line; a
  missing line, a tag outside the list, a timeout, and a non-zero exit fall back to the rules;
  request 1 waits at most `firstWaitMs`; `KYOTEN_VOICE_TAGGER=1` reaches the child; the key never
  appears in a log line.
- `hook.js` tests with a fake engine (local HTTP server) and a fake player: engine down → no
  spawn; English reply → no spawn; continuation stop with a Japanese reply → one spawn;
  normal stop → one detached spawn with the shaped text.
- Manual: `voice.js test "…"` on both machines; a real Claude Code and Codex session.
- The plugin is git-ignored, so its tests are outside the 95% measured suite; they run with
  `pnpm exec vitest run plugins/hooks/voice`.

## 11. Plan

1. Measure how Drama reads mixed text (ASCII terms such as `pnpm`, numbers, `♡`). (Load time
   and memory: done, section 13.)
2. `voice.js make` and pick the voice with the user. Key setup for the Jev tagger: on macOS,
   `security add-generic-password -a "$USER" -s typesafe-api-key -w` (prompts, so the key is in
   no history); on Windows, the user environment variable `TYPESAFE_API_KEY` (System Properties →
   Environment Variables, not `setx` on the command line). `voice.js status` says which tagger is
   in use and whether a key was found, never the key.
3. `toSpeech` and `tag.js` with tests (test-first), tuned on 10 real replies from this workspace;
   grow `scripts/tag-eval.json` from those replies and re-run `scripts/tag-eval.js`.
4. `say.js` and `voice.js on|off|status|stop|test`.
5. `hook.js`, `hook.json`, `kyoten plugin add --dir plugins/hooks/voice --hook voice`.
6. Windows 5090: install speech.cpp and ffmpeg, copy the model and voice file, run `voice.js test`,
   then a real session (via agy or by hand, as usual for Windows checks).
7. Spoken version (section 5.4), before step 5: `spoken.js` test-first and the `say.js` branch;
   the trial behind it is section 13.3.

Uses the `kyoten plugin` system (merged in kyoten #80).

## 12. Open questions

- Words lost anywhere in a take: Drama also drops the start of a sentence (the user heard "…に分けて"
  begin mid-sentence in chunks mode, 2026-12-04). The ending check misses that, and a full-text
  check is hard because the ASR writes kana words in kanji (えらいえらい → 偉い偉い), so a kana-only
  comparison would flag good takes. The user kept `speak: "summary"` as the default for this reason:
  3–5 sentences give Drama fewer chances to drop words than a chunked reply.

- Spoken version: stream the writer's output and speak line 1 while line 2 is written
  (`claude -p --output-format stream-json --include-partial-messages`) if the 4–11 s wait is too
  long; whether `codex exec --json` streams text deltas is unchecked.

- Jev sees each reply. If that is not wanted for some sessions (for example company work), set
  `style.tagger` per machine, or a per-harness override later.
- Agy and DSH: no reply text in their Stop input; reading their transcripts is possible later.
- Is the voice the same across split requests to the ear? The diarizer cannot tell (section 13);
  the user listens to `cons-split-joined-echan.wav`.

## 13. Measurements behind the design (M4 Pro, speech.cpp 0.11.4 Metal, 2026-12-04)

Files in `tasks/tts-model-study-261203/tmp/audio/` (`cons-*`).

- `speech serve` with the Drama `Q4_K` and one voice file: ready in 6 s (file in the OS cache),
  21.1–21.3 GiB resident.
- One request of about 300 characters with the voice file: 35.6 s of audio; Qwen3-ASR shows about a
  third of the text missing in the middle and the last sentence reduced to a syllable. The same
  text without a voice file: 53.8 s, complete except the last two words.
- The same text as three requests of one to two sentences with the voice file: every request
  complete, 0.31–0.32 s to first audio each.
- Nemotron 3 diarization reports one speaker for every file, including three caption-only
  requests that had no shared reference, so it cannot judge voice consistency here.

### 13.1 Tagger accuracy and speed (M4 Pro, 2026-12-04)

`scripts/tag-eval.js` with `scripts/tag-eval.json`: 24 persona lines, each labelled by hand with
one of 7 tags (section 5.1's list). The set is small and the author's labels are debatable for
some lines (「そんなのもわかんないの？」 teasing or exasperated), so read differences of one or
two lines as noise. Lines are grouped by tag, so the 6-at-a-time runs see unmixed groups.

| Tagger                                                             | 24 lines in one call               | 6 lines per call (4 calls) | Time                              |
| ------------------------------------------------------------------ | ---------------------------------- | -------------------------- | --------------------------------- |
| Jev, skill style, structured `covers`/`not` criteria               | 23, 23 of 24                       | 23 of 24                   | 0.37–1.43 s / 24; 0.26–0.31 s / 6 |
| Jev `jev-1.14.0`, one request, line in each question (skill style) | 21, 21 of 24                       | 20 of 24                   | 0.38–0.54 s / 24; 0.27–0.40 s / 6 |
| Jev, same, plus a "plain talk" Noul per line → default             | 22 of 24                           | 20 of 24                   | 0.3–1.6 s                         |
| Jev, `line N of lines` with a persona preamble                     | 20, 21 of 24                       | 17 of 24                   | 0.29–0.43 s / 24; 0.27–1.8 s / 6  |
| Jev, one request per line, persona preamble                        | 12 of 24                           | per line                   | 0.23 s a line                     |
| Haiku, `claude -p --effort low`, no settings or hooks              | 22, 23 of 24 (two runs)            | 19 of 24                   | 2.6–5.1 s / 24; 1.3–3.4 s / 6     |
| GPT-6-Luna, `codex exec` low effort (company gateway)              | 22, 23 of 24                       | not run                    | 2.9–6.5 s / 4; 3.3–4.4 s / 24     |
| Qwen3.5-4B `Q4_K_M`, llama-server 1.1.0, JSON schema enum          | 19 of 24 (three runs)              | 13 of 24                   | 3.3–4.5 s / 24; 1.1–1.3 s / 6     |
| Kev-4B `Q4_K_M`, `/v1/systemone` choice                            | 18 of 24 (19 with p<0.4 → default) | per line                   | 0.3 s a line                      |
| Julia-1 `Q8_0`, `/v1/systemone` choice                             | 7 of 24                            | per line                   | 10 ms a line                      |
| Laya-multilingual, `laya` 0.5 (Python)                             | 6 of 24                            | per line                   | 17 ms a line                      |
| Keyword rules (section 5.1, before this revision)                  | 15 of 24                           | per line                   | instant                           |

- Jev: the wording matters more than the model. Asking about "line N of `lines`" with a
  "cheeky anime girl" preamble pulled answers toward `[からかうように]`; the `typesafe-ai` skill's
  advice (the line in its own question, the speaker as a state field) raised the 6-line score
  from 17 to 20. A request for 24 lines used 6,576 input tokens (about $0.0003).
- Qwen3.5-4B's time is output: 54 tokens/s, about 7 tokens per line with one-word keys; the
  prompt is read in under 0.1 s. A 6-sentence reply costs about 1.2 s.
- Haiku's floor is about 1.3 s per call (CLI start plus the API round trip).
- Not measured yet: Qwen4-35B-A3B (released 2026-12-03, needs llama.cpp after #33626; 3-bit
  needs about 17–19 GB plus an 11.5 GB n-gram table that can stay on the SSD). With the 21 GB
  engine on this 48 GB Mac it is tight; it is the candidate for `"local"` on a machine with room.

### 13.2 Both sets, labels checked by Codex (2026-12-04)

The structured criteria were written after seeing the first set's misses, so a second set
(`scripts/tag-eval-holdout.json`, 16 new lines, labelled before any run, mixed order) checks
them. Codex (`gpt-6.2-sol` through `pnpm agent ask`) labelled all 40 lines blind, given only the
string descriptions and the lines in shuffled order, with a best tag and an optional second
acceptable one (`scripts/tag-gold-codex.json`). It agreed with the author's label on 39 of 40
(the miss: 「CI が赤いね…どこで落ちてるか一緒に見よ？」 worried or gentle) and named a second
acceptable tag for 30 of 40, so many lines fit two tags. "Lenient" also counts a pick that is
Codex's best or second tag.

| Tagger (40 lines: 24 + 16 held out) | Criteria   | All at once (lenient) | Groups of 6 (lenient) | Time per call |
| ----------------------------------- | ---------- | --------------------- | --------------------- | ------------- |
| Jev `jev-1.14.0`, skill style       | structured | 38 (39)               | **39 (40)**           | 0.26–0.38 s   |
| Jev `jev-1.14.0`, skill style       | string     | 35 (37)               | 31 (34)               | 0.27–0.54 s   |
| Haiku, low effort                   | structured | **40** (40)           | 36 (37)               | 1.3–3.4 s     |
| Haiku, low effort                   | string     | 39 (40)               | 34 (37)               | 1.3–3.4 s     |
| GPT-6-Luna, low effort              | structured | 39 (39)               | 36 (39)               | 2.9–6.5 s     |
| GPT-6-Luna, low effort              | string     | 38 (39)               | 36 (39)               | 2.9–6.5 s     |

- Structured criteria help every tagger on short groups, Jev most (31 → 39).
- Replies are a few sentences, so the groups-of-6 column is the one that matters; there Jev
  leads and is 5–20 times faster. With a whole long reply in one call the agents catch up.
- 40 lines from one persona are still a small sample; re-run `scripts/tag-eval.js` (both sets)
  after changing `tags`, `speaker`, or the Jev version.

### 13.3 Spoken version trial (Haiku + Drama `Q4_K` + echan voice, 2026-12-04)

`tasks/voice-plugin-261204/scripts/chunk-trial.mjs` on three real replies; first audio includes
the first take's check (section 6).

| Reply (shaped chars)      | Full rewrite per part | 1–2 sentences per part (`chunks`) | One-call summary (`summary`) |
| ------------------------- | --------------------- | --------------------------------- | ---------------------------- |
| 237, a code-block diagram | 107 s audio, 5.8 s    | 10 s, 7.8 s                       | 12 s, 4.0 s                  |
| 515, 2 parts              | 96 s, 4.3 s           | 25 s, 5.3 s                       | 18 s, 6.5 s                  |
| 1,287, a table, 4 parts   | not run (too long)    | 65 s, 6.5 s                       | 18 s, 10.8 s (2 retries)     |

The full rewrite was longer than the text (it verbalized the code block) and was dropped. Per-part
summaries repeated a point across parts and once read a path; the one-call summary kept the
conclusion and the closing question. After part 1 the writer was never what the speech waited
for; the 0–4 s stalls came from a long take following a short one (section 6's check).

## 14. Post-handoff revisions (Windows RTX 5090 & latency/quality fixes, 2026-12-04)

Verified on Windows 11 + RTX 5090 (`speech.cpp 0.11.4` Vulkan0, RTF 0.28–0.34, streaming TTFA
93–104 ms, `speech serve` ready in 7.1–7.7 s, +24.5 GiB VRAM) and `ffplay` 9.1:

- **Tag before packing + short first chunk (`say.js`, `config.js`):** Removed pre-tagging
  `packPart(..., tags: null)` in `say.js`, which previously merged different-emotion sentences and
  collapsed short replies to 1 request (causing `tag.js` `requests.length < 2` to skip Jev/agent
  tagging). Packing now runs inside `speakAll` after tags arrive, with `chunkChars: 50`,
  `packChars: 45`, and `firstChunkChars: 35` to lower early-EOS rates and speed up first audio.
- **Overlap-free generation fencing + batched Windows CIM (`proc.js`, `say.js`, `voice.js`):**
  Added `claimGeneration` / `isCurrentGeneration` (`state/generation`) checked before every
  synthesis, player spawn, and write, plus in `voice.js stop`/`off`, eliminating overlapping
  `ffplay` instances even under racing Stop hooks or Windows `TerminateProcess` (where `SIGTERM`
  handlers do not run). Batched Windows `Get-CimInstance` lookup checks both `ffplay` and `say.js`
  PIDs in one `powershell.exe` call (~213 ms vs ~417 ms on `pwsh.exe`).
- **Stronger ASR QA + best-take selection + PCM polish (`say.js`):** `looksCut` weights kanji at
  1.3 (`MAX_CHARS_PER_SECOND = 9`); `heardAll` adds normalized character coverage (`>= 0.65` for
  takes `>= 8` chars) to catch dropped openings/middles while ignoring trailing small kana
  (`っぁぃぅぇぉ`) omitted by ASR; all retry attempts (including the final retry) are scored so the
  best take is played rather than blindly playing the last retry. `polishPcm` trims excess outer
  silence (keeping a 30 ms margin) and applies a 12 ms linear fade-in/out.
- **Antigravity CLI (`agy`) support (`tag.js`, `spoken.js`, `hook.js`, `hook.json`):** Added
  tool-free `stream-json` execution for `agy` (default `gemini-4-hydrogen-low`: 9.8 s summary,
  7.3 s tagging including ~4 s CLI start; `spoken.timeoutMs: 20000`, `style.timeoutMs: 10000`),
  fixing the invalid `agy -p --model` example in section 5.1. Added `lastReplyFromAgyTranscript`
  (reading the last non-tool `PLANNER_RESPONSE` from `transcript_full.jsonl`) and `--agy` direct
  Stop-hook mode for `~/.gemini/config/hooks.json`.
- **Cross-platform tests:** Fixed 3 POSIX-separator assertions in `__tests__/say.test.js` and
  `__tests__/voice.test.js` using `path.join` (173/173 passing on Windows).
