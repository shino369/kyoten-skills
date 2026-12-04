# `voice` — Japanese Speech Stop-Hook Plugin for kyoten

Speak the coding agent's final Japanese reply aloud in a fixed anime-girl voice using local
[Drama-3-Japanese](https://huggingface.co/Aratako/Drama-3-Japanese) (`Q4_K` GGUF) on
[`speech.cpp`](https://github.com/nyosegawa/speech.cpp), with automatic emotion-tag selection,
ASR take verification, overlap-free interruption, and long-reply summarization.

Supports **Claude Code** (including `dscc`), **Codex**, and **Antigravity CLI (`agy`)** on
**macOS (Apple Silicon / Metal)** and **Windows 11 (Vulkan, e.g. RTX 5090)**.

For the complete design rationale, benchmarks, and evaluation tables, see
[`DESIGN.md`](DESIGN.md).

---

## 1. Architecture & Design Logic

```text
agent turn finishes (Stop hook)
  └─ hook.js (<= 150 ms, detached spawn, fail-open)
       ├─ checks KYOTEN_VOICE_TAGGER != 1 and GET 127.0.0.1:<port>/v1/models
       ├─ reads final reply:
       │    • Claude Code / Codex: raw.last_assistant_message (or Claude transcript)
       │    • Antigravity (agy):   last non-tool PLANNER_RESPONSE in transcript_full.jsonl
       ├─ shapes text via toSpeech() (drops code/paths/tables/URLs/secrets, skips <20% JA)
       └─ spawns detached say.js <temp-job.json>
            │
            ├─ 1. Generation fencing (state/generation) + kill previous say.js & ffplay
            │     → newest reply always wins; racing hooks can never overlap
            ├─ 2. Short reply (<= 200 chars): tag each sentence via Jev / agent / agy / local / rules
            │     then pack same-tag neighbours (packChars: 45, chunkChars: 50, firstChunkChars: 35)
            │   Long reply (> 200 chars): summarize into 3–5 tagged sentences ("summary" mode)
            │     via headless agent / agy (gemini-4-hydrogen-low) / local llama-server
            ├─ 3. Per chunk: POST /v1/audio/speech (Drama-3-Japanese Q4_K + echan.voice.gguf)
            ├─ 4. 2-stage take QA (up to 2 retries, best-take selection):
            │     • duration & mora-weighted speed check (looksCut)
            │     • Qwen3-ASR-0.6B check: sentence endings in order (ignoring trailing っ/ぁ…)
            │       + normalized character coverage >= 65%
            │     • multi-sentence failures split and re-synthesize sentence by sentence
            ├─ 5. Polish PCM (trim excess silence with 30 ms margin + 12 ms edge fade-in/out)
            └─ 6. Stream to one long-lived ffplay stdin (400 ms lead, 500 ms take gap, 500 ms drain)
```

### Why these design choices matter

- **Tag first, pack second (with a short first chunk):** Packing sentences _before_ tagging merges
  different emotions into one take and collapses short replies to a single item (skipping the
  tagger). Keeping `chunkChars: 50`, `packChars: 45`, and `firstChunkChars: 35` avoids
  Drama-3-Japanese's early-EOS / word-drop cliff on long multi-clause inputs and starts playback
  quickly while later chunks synthesize in the background.
- **Generation fencing (`state/generation`) + batched Windows CIM lookup:** On Windows,
  `process.kill()` terminates immediately without running `SIGTERM` handlers, and slow process
  lookups open race windows where two `say.js` instances can both spawn `ffplay`. Claiming a fresh
  generation token at startup (and in `voice.js stop`/`off`) and checking it before every synthesis
  and playback step prevents overlapping chunks completely. On Windows, both recorded PIDs (`ffplay`
  and `say.js`) are verified in a single `powershell.exe` `Get-CimInstance` call (~210 ms).
- **2-stage ASR QA + best-take fallback:** Checking only the last two hiragana misses dropped
  openings or mid-sentence words, and playing the final retry blindly can emit a cut take. Every
  attempt (including the final retry) is scored on duration, ending order (ignoring trailing small
  kana like `っ` that ASR omits), and normalized character coverage (`>= 0.65`), and the highest-scoring
  take is played even if all retries miss the threshold.
- **Opt-in engine lifecycle:** `speech serve` holds ~21–24.5 GB of RAM/VRAM (Drama `Q4_K` +
  `qwen3-asr-0.6b`). The Stop hook never starts it automatically; run `voice.js on` when you want
  speech and `voice.js off` to free memory.

---

## 2. Prerequisites & Required Models

### 2.1 `speech.cpp` (v0.11.4 or later)

- **macOS (Apple Silicon / Metal):**
  ```bash
  curl -fsSL https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.sh -o /tmp/speech-install.sh
  less /tmp/speech-install.sh   # inspect before running
  bash /tmp/speech-install.sh
  ~/.local/bin/speech --version
  ~/.local/bin/speech devices
  ```
- **Windows 11 (official Vulkan build — do NOT use CUDA with `Q4_K`, which overflows in FP16):**
  ```powershell
  # PowerShell 7+
  $f = Join-Path $env:TEMP "speech-install-$(Get-Random).ps1"
  curl.exe -fsSL https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.ps1 -o $f
  Get-Content $f | Less   # inspect before running
  & $f -NoModifyPath
  & "$env:LOCALAPPDATA\Programs\speech.cpp\current\speech.exe" --version
  & "$env:LOCALAPPDATA\Programs\speech.cpp\current\speech.exe" devices   # expect Vulkan0 = GPU
  ```

### 2.2 `ffplay` (FFmpeg 5.1+ for `-ch_layout`)

- **macOS:** `brew install ffmpeg`
- **Windows (PowerShell 7+):**
  ```powershell
  winget install -e --id Gyan.FFmpeg
  # Open a new terminal, then verify:
  ffplay -version
  ```

### 2.3 Required Models

| Model                                      | Size     | Purpose                                                                                  | Default location / loading                                        |
| ------------------------------------------ | -------- | ---------------------------------------------------------------------------------------- | ----------------------------------------------------------------- |
| **Drama-3-Japanese `Q4_K` GGUF**           | ~22.4 GB | Japanese TTS synthesis (`Drama-35B-A3B-Japanese-v3-Q4_K.gguf`)                           | `~/Models/drama-3-japanese/` (manual download below)              |
| **Qwen3-ASR-0.6B** (`qwen3-asr-0.6b`)      | ~0.84 GB | Take verification for dropped words / early EOS (optional: set `"asr": null` to disable) | Auto-downloaded & cached by `speech serve` on first `voice.js on` |
| **Voice file** (`voices/echan.voice.gguf`) | ~13 KB   | Fixed synthesized anime-girl reference voice                                             | Bundled in this plugin (`hooks/voice/voices/echan.voice.gguf`)    |
| _Optional:_ `Qwen3.5-4B-Q4_K_M.gguf`       | ~3 GB    | Only if using `"tagger": "local"` or `"spoken.writer": "local"` with `llama-server`      | `~/Models/llm/Qwen3.5-4B-Q4_K_M.gguf`                             |

> **License note:** Drama-3-Japanese is under the Fish Audio Community License (personal/non-commercial
> use). Weights are never stored in git; download them directly from Hugging Face.

**Download & verify Drama-3-Japanese `Q4_K`:**

- **macOS / Linux:**
  ```bash
  mkdir -p ~/Models/drama-3-japanese && cd ~/Models/drama-3-japanese
  B="https://huggingface.co/StudioYebisu-ship-it/Drama-3-Japanese-speech-cpp-gguf/resolve/main"
  N="Drama-35B-A3B-Japanese-v3-Q4_K.gguf"
  curl -fL -C - --retry 5 -O "$B/$N" -O "$B/$N.json" -O "$B/SHA256SUMS.txt" -O "$B/LICENSE"
  grep -E "($N|$N\.json)$" SHA256SUMS.txt | shasum -a 256 -c -
  ```
- **Windows (PowerShell 7+):**
  ```powershell
  $m = "$HOME\Models\drama-3-japanese"
  New-Item -ItemType Directory -Force $m | Out-Null
  Set-Location $m
  $B = "https://huggingface.co/StudioYebisu-ship-it/Drama-3-Japanese-speech-cpp-gguf/resolve/main"
  $n = "Drama-35B-A3B-Japanese-v3-Q4_K.gguf"
  curl.exe -fL -C - --retry 5 -O "$B/$n" -O "$B/$n.json" -O "$B/SHA256SUMS.txt" -O "$B/LICENSE"
  foreach ($x in $n, "$n.json") {
    $want = (Select-String -Path SHA256SUMS.txt -Pattern ([regex]::Escape($x) + '$')).Line.Split(' ')[0].ToLower()
    $got = (Get-FileHash -Algorithm SHA256 $x).Hash.ToLower()
    "$x : " + $(if ($got -eq $want) { 'OK' } else { "MISMATCH ($got)" })
  }
  ```

---

## 3. Install the Plugin

### 3.1 Install via `kyoten plugin` (Claude Code & Codex)

```bash
# From GitHub (once merged or from a clone)
kyoten plugin add --url shino369/kyoten-skills --hook voice

# Or from a local checkout of kyoten-skills
pnpm plugin add --dir ../kyoten-skills --hook voice

# Verify registration
pnpm plugin list --hook
```

Files land in `<kyoten>/plugins/hooks/voice/` (git-ignored, preserved across `kyoten update`).
In Codex, run `/hooks` once if you have not yet trusted kyoten's plugin hook entries.

### 3.2 Enable Stop Hook for Antigravity CLI (`agy`)

`kyoten`'s built-in `plugins-stop` manifest currently wires `claude`, `codex`, and `dsh`. To speak
replies directly in **Antigravity CLI (`agy`)** without modifying kyoten's tracked files, add a
machine-local `Stop` hook in `~/.gemini/config/hooks.json`:

```json
{
  "kyoten-voice": {
    "Stop": [
      {
        "type": "command",
        "command": "node C:/Users/<you>/Documents/Github/kyoten/plugins/hooks/voice/hook.js --agy",
        "timeout": 10
      }
    ]
  }
}
```

Use the POSIX path (`~/Documents/GitHub/kyoten/plugins/hooks/voice/hook.js`) on macOS/Linux.
`--agy` reads Antigravity's native Stop payload (`transcriptPath`, `terminationReason`), extracts
the last non-tool `PLANNER_RESPONSE` from `transcript_full.jsonl`, and writes `{}` to stdout.
Start a new `agy` session (or `agy -c`) for `hooks.json` changes to take effect.

---

## 4. API Key Setup (TypeSafe Jev Tagger)

The default style tagger is **TypeSafe Jev** (`jev-1.14.0`, ~0.3 s per call, highest accuracy on
short replies). Without a key, the plugin falls back automatically to the headless agent tagger
(or keyword rules if that fails). Never commit, log, or echo the key.

- **macOS (Keychain — prompts securely, nothing in shell history):**
  ```bash
  security add-generic-password -a "$USER" -s typesafe-api-key -w
  ```
- **Windows (PowerShell 7+ — masked prompt, nothing in shell history or screen):**
  ```powershell
  $k = Read-Host 'TYPESAFE_API_KEY' -MaskInput
  [Environment]::SetEnvironmentVariable('TYPESAFE_API_KEY', $k, 'User')
  $env:TYPESAFE_API_KEY = $k
  Remove-Variable k
  ```
  Open a new terminal (or restart your agent CLI) so child processes inherit `TYPESAFE_API_KEY`.

Verify safely (prints only whether a key was found, never the key itself):

```bash
node plugins/hooks/voice/voice.js status
# Expect: tagger: jev (key found)
```

---

## 5. Configuration (`plugins/hooks/voice/config.json`)

Every setting has a built-in default in [`config.js`](config.js). Override only what differs on
your machine in `plugins/hooks/voice/config.json` (git-ignored). Paths starting with `~/` expand
under your home directory; relative paths resolve under the plugin folder.

### Key settings reference

| Key                                          | Default                                                                                                  | Meaning                                                                                                                 |
| -------------------------------------------- | -------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| `speech`                                     | `~/.local/bin/speech` (POSIX) / `~/AppData/Local/Programs/speech.cpp/current/speech.exe` (Windows)       | Path to `speech` binary                                                                                                 |
| `model`                                      | `~/Models/drama-3-japanese/Drama-35B-A3B-Japanese-v3-Q4_K.gguf`                                          | Drama-3-Japanese GGUF path                                                                                              |
| `voiceFile`                                  | `voices/echan.voice.gguf`                                                                                | Fixed voice file passed to `--add-voice`                                                                                |
| `port`                                       | `8199`                                                                                                   | Loopback HTTP port for `speech serve`                                                                                   |
| `maxChars`                                   | `600`                                                                                                    | Maximum shaped characters spoken in `full` / `chunks` modes                                                             |
| `chunkChars`                                 | `50`                                                                                                     | Maximum characters per synthesis request                                                                                |
| `packChars`                                  | `45`                                                                                                     | Join consecutive same-tag short sentences up to this length (`0` disables)                                              |
| `firstChunkChars`                            | `35`                                                                                                     | Cap on the very first chunk so audio starts quickly (`0` disables)                                                      |
| `leadMs`                                     | `400`                                                                                                    | Leading silence before first audio (wakes Bluetooth headsets)                                                           |
| `gapMs`                                      | `500`                                                                                                    | Silence inserted after each take                                                                                        |
| `fadeMs`                                     | `12`                                                                                                     | Linear fade-in/out (ms) + excess silence trim on each PCM take (`0` disables)                                           |
| `verifyTakes`                                | `true`                                                                                                   | Enable duration/speed + ASR take verification and retries                                                               |
| `asr`                                        | `"qwen3-asr-0.6b"`                                                                                       | ASR model loaded alongside Drama (`null` disables ASR check)                                                            |
| `asrTimeoutMs`                               | `3000`                                                                                                   | Per-take ASR timeout in ms (timed-out checks fail open)                                                                 |
| `asrMinCoverage`                             | `0.65`                                                                                                   | Minimum normalized character ratio (`heard / expected`) for takes `>= 8` chars                                          |
| `speak`                                      | `"summary"`                                                                                              | Long-reply mode (`> spoken.minChars`): `"summary"`, `"chunks"`, or `"full"`                                             |
| `spoken.writer`                              | `"agent"`                                                                                                | Summarizer backend: `"agent"` (follows harness), `"agy"` (Antigravity CLI `stream-json`), or `"local"` (`llama-server`) |
| `spoken.minChars` / `maxChars` / `timeoutMs` | `200` / `200` / `20000`                                                                                  | Long-reply threshold, target length, and writer timeout                                                                 |
| `style.tagger`                               | `"jev"`                                                                                                  | `"jev"`, `"agent"`, `"agy"`, `"local"`, or `"rules"` (`style: null` disables tags)                                      |
| `style.firstWaitMs` / `timeoutMs`            | `1000` / `10000`                                                                                         | Wait budget before request 1 falls back to rules; overall tagger timeout                                                |
| `tagger.jev`                                 | `{ url: "https://api.typesafe.ai", model: "jev-1.14.0" }`                                                | TypeSafe Jev endpoint (must be `https://`) and model                                                                    |
| `tagger.agy`                                 | `{ bin: "agy", model: "gemini-4-hydrogen-low" }`                                                         | Antigravity CLI binary and low-tier model (`gemini-4-hydrogen-low` recommended; `medium` is slower)                     |
| `tagger.local`                               | `{ url: "http://127.0.0.1:8198", server: "llama-server", model: "~/Models/llm/Qwen3.5-4B-Q4_K_M.gguf" }` | Local OpenAI-compatible server (loopback only)                                                                          |
| `player`                                     | `null`                                                                                                   | Custom PCM player argv array (`{rate}` replaced), e.g. explicit `ffplay.exe` path                                       |

### Example `config.json` profiles

#### A. Windows RTX 5090 + Jev tagging + `agy` (`gemini-4-hydrogen-low`) long-reply summaries

Ideal when Claude Code / Codex are not logged in on Windows and you use `agy` as the low-tier
summarizer while keeping Jev (~0.3 s) for fast tagging:

```json
{
  "spoken": {
    "writer": "agy"
  },
  "tagger": {
    "agy": {
      "model": "gemini-4-hydrogen-low"
    }
  }
}
```

#### B. Fully offline (no Jev key, no external agent calls)

Uses keyword rules for tagging and skips LLM summarization (or point `style.tagger` and
`spoken.writer` at `"local"` if you run `llama-server`):

```json
{
  "style": {
    "tagger": "rules"
  },
  "speak": "full"
}
```

#### C. Custom `ffplay` path (if `ffplay` is not yet on the running session's `PATH`)

```json
{
  "player": [
    "C:/Users/<you>/AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin/ffplay.exe",
    "-loglevel",
    "error",
    "-nodisp",
    "-autoexit",
    "-f",
    "s16le",
    "-ar",
    "{rate}",
    "-ch_layout",
    "mono",
    "-i",
    "-"
  ]
}
```

---

## 6. Usage

Run from `<kyoten>/plugins/hooks/voice/` (or pass the path to `voice.js`):

```bash
node plugins/hooks/voice/voice.js on                        # start speech serve (~24 GB VRAM/RAM)
node plugins/hooks/voice/voice.js status                    # engine state, voice file, active tagger
node plugins/hooks/voice/voice.js test "おじさん、聞こえてる？"  # synthesize & play a line
node plugins/hooks/voice/voice.js test --harness agy "…"    # test with a specific harness route
node plugins/hooks/voice/voice.js stop                      # stop current playback immediately
node plugins/hooks/voice/voice.js off                       # stop playback + engine (frees VRAM)
```

### Creating your own voice file

1. Edit `make.caption` (voice description) and `make.line` (a neutral 10–15 s Japanese line with no
   brackets/tags) in `config.json`.
2. Generate 6 candidates (seeds 1–6) while the engine is on:
   ```bash
   node plugins/hooks/voice/voice.js make
   ```
3. Listen to `voices/candidates/take-1.wav` … `take-6.wav` and lock your favorite:
   ```bash
   node plugins/hooks/voice/voice.js make --pick 4
   node plugins/hooks/voice/voice.js off && node plugins/hooks/voice/voice.js on
   ```

---

## 7. Testing & Troubleshooting

### Run the plugin unit tests (inside `kyoten`)

```bash
pnpm exec vitest run --config plugins/hooks/voice/vitest.config.js
```

All tests use mocked engines/players and pass on both macOS and Windows.

### Check logs

Runtime diagnostics (retries, ASR mismatches, player/HTTP errors) are appended to
`plugins/hooks/voice/state/voice.log`. Hook dispatcher errors appear in
`logs/<YYYYMMDD>/plugins.jsonl`.

### Common issues

- **Engine does not start or runs out of VRAM:** Verify `speech devices` lists your GPU (`Vulkan0`
  on Windows, `Metal` on macOS). Drama `Q4_K` + `qwen3-asr-0.6b` uses ~24.5 GiB VRAM; setting
  `"asr": null` saves ~0.84 GiB. Remember to run `voice.js off` when finished.
- **`ffplay` not found right after `winget install`:** Open a new terminal so `PATH` refreshes, or
  set `"player"` explicitly in `config.json`.
- **Jev shows `jev has no key` after setting `TYPESAFE_API_KEY` on Windows:** Environment changes
  only apply to new terminals/processes. Restart your terminal and agent CLI, then re-check
  `node plugins/hooks/voice/voice.js status`.
- **Latency with `agy` summarizer:** `agy` CLI cold start is ~4 s on Windows, so
  `gemini-4-hydrogen-low` takes ~9.8 s total (`medium` ~13.8 s). Keep `"tagger": "jev"` (~0.3 s)
  for short replies and use `agy` (`gemini-4-hydrogen-low`) only for long-reply summaries.
- **No sound in `agy` after adding `~/.gemini/config/hooks.json`:** Start a new `agy` session (or
  resume with `agy -c`) so Antigravity loads the updated `hooks.json`, and verify `voice.js status`
  reports `engine: up`.
