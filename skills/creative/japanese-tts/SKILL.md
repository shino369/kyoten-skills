---
name: japanese-tts
description: Synthesize Japanese speech locally on the speech.cpp runtime (Apple Metal, Vulkan, or CPU; no Python) with Aratako/Drama-3-Japanese ("drama3ja", most expressive, for cute anime voices and whispered ASMR) or Aratako/Irodori-TTS (fast, small, MIT). Covers choosing a model from measured speed, memory, and completeness benchmarks; setup with checksum checks; voice captions, Drama inline tags such as [囁き] and Irodori emoji such as 👂; fixing one voice with a voice file; splitting long text; producing multi-line whispered ASMR tracks and cover videos; a local OpenAI-style streaming server; and fixes for cut-off, silent, or drifting output. Use when the user asks for Japanese TTS, voice lines, ASMR or whisper audio, an anime or character voice, real-time spoken replies, to set up or compare Drama-3-Japanese or Irodori-TTS, or when Japanese TTS output is cut off or changes voice.
---

# Japanese TTS on speech.cpp (Drama-3-Japanese, Irodori-TTS)

Both model families run on [speech.cpp](https://github.com/nyosegawa/speech.cpp), one native
binary with an OpenAI-style server. Use speech.cpp 0.11.3 or later.

## Choose a model

Measured on an M4 Pro (48 GB, Metal): 5 prompts × 3 seeds, a "sweet anime girl" caption, streamed
through `speech serve`. Coverage is the share of the text an ASR heard (intelligibility, not
expressiveness). Full tables and other machines: [references/benchmark.md](references/benchmark.md).

| Model (speech.cpp)                   | Memory   | First audio | RTFx      | Coverage, cut-offs | Best for                                  |
| ------------------------------------ | -------- | ----------- | --------- | ------------------ | ----------------------------------------- |
| `irodori-tts-mf` (4 steps, MIT)      | 2.0 GB   | 0.14–0.20 s | 9.2–10    | 0.86, 0 / 15       | Real time on any machine, quick drafts    |
| `irodori-tts` (RF, 40 steps, MIT)    | 2.0 GB   | 1.0–2.0 s   | 2.1–2.7   | 0.88, 0 / 15       | Most accurate reading                     |
| Drama-3-Japanese `Q4_K` (Fish Audio) | 21.1 GiB | 0.35–0.55 s | 1.1–1.25  | 0.80, 1 / 15       | Most expressive: whisper, breath, emotion |
| Drama-3-Japanese `small-IQ3_XXS`     | 9.5 GiB  | 0.32–0.50 s | 0.96–1.25 | 0.73, 3 / 15       | Drama on 12–16 GB GPUs / 16–24 GB Macs    |

RTFx is audio seconds per compute second (above 1 streams without gaps). In a listening test (one listener) for
cute and whispered voices, Drama sounded clearly better; Irodori is the practical choice when
speed, memory, or the MIT licence matter (Irodori fits phones). Drama streams frame by frame;
Irodori makes each sentence whole, then streams it.

Cloning a 22 s reference (speaker similarity by ECAPA; unrelated voices score about 0.43): Drama
`Q4_K` 0.84 and steadier to the end of a take, Irodori 0.79–0.80. But Drama with a voice file cut
off more takes (5 of 15 with several sentences per request), so follow "Long text" below.

Licences: [Drama-3-Japanese](https://huggingface.co/Aratako/Drama-3-Japanese/blob/main/LICENSE),
[Irodori-TTS v4.1](https://huggingface.co/Aratako/Irodori-TTS-v4.1-Small) (Large: Gemma terms).

## Install speech.cpp

Download the installer, read it, then run it (it checks the release's SHA-256; `--no-modify-path`
leaves shell startup files alone):

```bash
f=$(mktemp) && curl -fsSL -o "$f" https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.sh
less "$f"                       # read it before running
sh "$f" --no-modify-path
~/.local/bin/speech --version && ~/.local/bin/speech devices
```

Windows (PowerShell), instead of the README's `irm … | iex`:

```powershell
$f = Join-Path $env:TEMP "speech-install-$(Get-Random).ps1"
Invoke-WebRequest -UseBasicParsing https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.ps1 -OutFile $f
Get-Content $f                  # read it before running
powershell -ExecutionPolicy Bypass -File $f -NoModifyPath
$speech = Join-Path $env:LOCALAPPDATA "Programs\speech.cpp\current\speech.exe"
& $speech --version; & $speech devices
```

If a workspace policy blocks `Invoke-WebRequest` or `powershell`, download
`speech-<version>-windows-x64-vulkan.zip` and `SHA256SUMS` from GitHub Releases with `curl.exe`,
verify the SHA-256, and unpack into `%LOCALAPPDATA%\Programs\speech.cpp\<version>\` (see
`speech.cpp`'s `docs/install.md`).

Below, `speech` is the installed binary (`speech update` upgrades an existing install). Irodori
models are fetched by name on first use (into the speech.cpp cache). Drama needs a manual
download: [references/drama3ja.md](references/drama3ja.md).

## Speak once

```bash
# Irodori: caption in --instructions, emoji in the text
speech tts irodori-tts-mf --voice none --seed 1 -o out.wav \
  --instructions "若い女の子の、甘くてかわいいアニメ声。近い距離感で、やわらかく話している。" "👂ねえ…耳、こっちに貸して。"

# Drama: caption as the first bracket, tags in the text ($M = path of the .gguf)
speech tts "$M" --voice none --seed 1 -o out.wav \
  "[若い女の子の、甘くてかわいいアニメ声。近い距離感で、やわらかく話している。][耳元で][囁き]ねえ、耳、こっちに貸して。"
```

- Style controls: Drama tags in [references/drama3ja-tags.md](references/drama3ja-tags.md);
  Irodori emoji in [references/irodori.md](references/irodori.md). An unknown Drama tag may be
  read aloud; Irodori keeps only its listed emoji.
- `--seed` repeats a take exactly on the same device. Keep the text quoted; a text that starts
  with `-` goes after `--`.
- Write English words and numbers the way they should sound (カナ, 漢数字) when it matters.

## Fix one voice (voice file)

With `--voice none` the voice changes per seed and request. For a character, make takes with the
caption (seeds 1–6), let the user pick one, and turn it into a voice file:

```bash
speech voice irodori-tts-mf take-4.wav echan-irodori.voice.gguf                       # Irodori: audio only
speech voice "$M" take-4.wav --transcript "<the exact words spoken>" echan.voice.gguf  # Drama: needs the words
speech tts irodori-tts-mf --add-voice echan=echan-irodori.voice.gguf --voice echan -o line.wav "🫶今日もがんばったね。"
```

- A voice file holds codec codes, not audio: an Irodori one works with every Irodori model, a
  Drama one with every Drama file of the same codec hash. Copy it to other machines.
- Drop the caption once a voice file is given (Irodori may still take `--instructions` for style).
- Drama reads the reference's words: use a clean span whose words you are sure of. Split a
  recording at its pauses (`ffmpeg -i in.wav -af silencedetect=noise=-35dB:d=0.35 -f null -`),
  transcribe each part with `speech asr qwen3-asr-1.7b`, and keep the clear ones (10–15 s).
  Measured: the full 22 s sample with two misheard words cut off 5 of 15 takes; a clean 11 s span,
  3 of 15. On Windows PowerShell 5.1, invoke `speech voice` via a UTF-8 process API (such as Node's
  `execFileSync`) so Japanese `--transcript` arguments are not mangled.
- Recordings of a real person need their consent.

## Long text and cut-off takes

- Drama: one sentence per request (cut at `。！？`, then `、` past about 80 characters—and even
  shorter sentences with 3+ commas can cut off on every seed until split into 1–2 clause requests),
  same voice file each time. Measured: one 300-character request lost a third of its text; with a
  reference voice, 3 of 33 one-sentence requests came back empty, and another seed fixed 7 of 8
  retries.
- Irodori: speech.cpp already speaks one sentence per request. It refuses a request predicted
  past 30 s; MF may slur words past about 100 characters of one sentence; a very short whispered
  sentence (around 10 characters, such as 「かわいいなぁ。」 or 「よしよし、えらいえらい。」) can
  drift from the voice file or append a short hallucinated tail word (combine into a ~15+ character
  sentence or check with ASR).
- Check every take and retry up to twice with another seed when it is under 0.3 s or runs above
  8 characters per second (complete takes ran 2–5; whispers slowest, 1.5–4). A long silence can
  hide a cut: `speech asr qwen3-asr-0.6b out.wav` shows what was said—but treat ASR as a coarse
  filter on soft whispers (it can mishear clean whispered words and miss subtle kanji misreadings)
  and audit final takes by ear.

## Whispered ASMR

Full production workflow (casting, script writing, per-line audit, assembly, and optional cover
video visualizer): [references/asmr.md](references/asmr.md). Key rules:

- Cast the reference voice **in whisper mode** (6–12 s, unambiguous words) so the voice file
  carries close-mic breathiness; then drop the `[caption]` and repeat inline tags on **every**
  split line (`[耳元で][囁き]`, `[息多めに][囁き]`, `[優しく][囁き]`, `[くすくす笑い][囁き]`,
  `[吐息]`, `[眠そうに][囁き]`) because Drama requests are independent.
- Write uncommon or context-dependent kanji in hiragana (`労って` → `ねぎらって`) and avoid
  tongue-twister consonant chains; split any line with 3+ commas if seeds cut off at the same
  clause.
- Keep `speech serve --add-voice` warm, save each accepted line as its own WAV, listen-audit every
  kept clip, then splice at native sample rate with 10–20 ms edge fades and varied natural silences
  (0.45–2.0 s).

## Serve and stream

```bash
speech serve irodori-tts-mf --port 8199 --add-voice echan=echan-irodori.voice.gguf
curl -fsSN http://127.0.0.1:8199/v1/audio/speech -H 'Content-Type: application/json' \
  -d '{"input":"👂ねえ、少しだけ休憩しよ？","voice":"echan","response_format":"pcm"}' |
  ffplay -loglevel error -nodisp -autoexit -f s16le -ar 48000 -ac 1 -i -
```

- Poll `GET http://127.0.0.1:8199/v1/models` until HTTP 200 to wait for model load (~6–12 s for
  Drama) before sending requests.
- The rate is in `X-Sample-Rate`: 48000 for Irodori, 44100 for Drama.
- Members: `input`, `voice` (`none` or an added voice), `model` (optional), `response_format`
  `wav` (default) or `pcm`, `stream_format` `sse` (with `pcm`), `instructions` (Irodori), and model
  options by name (`seed`, `steps`, `temperature`, …; `speech info <model>` lists them). Others are
  refused (400).
- On Windows PowerShell 5.1, write the JSON as UTF-8 without BOM and pass it with
  `curl.exe --data-binary @req.json` (inline single-quoted JSON breaks quoting and encoding).
- `wav` responses carry `X-Speech-Stop` (`complete`, `max_seconds`, `model_limit`).
- One request at a time per model. It listens on 127.0.0.1 with no auth or TLS: never pass
  `--host` with another address or `--cors-origin '*'`; use `ssh -L 8199:127.0.0.1:8199 host`.
- To WAV: `ffmpeg -f s16le -ar <rate> -ac 1 -i in.pcm out.wav`.

## Pitfalls

| Symptom                                          | Fix                                                                                                                                                                                                               |
| ------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `not finite` logits (Drama)                      | Update to speech.cpp 0.11.3+. Self-built CUDA is untested; use the official Vulkan, Metal, or CPU build. Still failing on Vulkan: `GGML_VK_DISABLE_F16=1 GGML_VK_DISABLE_COOPMAT=1 GGML_VK_DISABLE_COOPMAT2=1`.   |
| Irodori: last sentence sounds like another voice | speech.cpp speaks Irodori one sentence per request; with `--voice none` each sentence draws a new voice, so a short last line (1–2 s) often differs. Always give a voice file for text of more than one sentence. |
| Voice changes between clips                      | Use a voice file (above).                                                                                                                                                                                         |
| Text missing, silence, stops early               | Shorter requests; retry with another seed; if 4–5 seeds cut off at the same comma, split into 1–2 clause requests ([references/asmr.md](references/asmr.md)); check with ASR and by ear.                          |
| `general.file_type ... is 23`                    | The Drama IQ3 file needs a patched build: [references/drama3ja.md](references/drama3ja.md#smaller-machines-small-iq3_xxs).                                                                                        |
| Slow; log says experts run on the CPU            | Drama does not fit the GPU. Free GPU memory, use IQ3, or use Irodori.                                                                                                                                             |
| Need LoRA, watermark, or a fine-tune             | Not in speech.cpp for Irodori; use the official PyTorch runtime ([references/irodori.md](references/irodori.md#outside-speechcpp)).                                                                               |
