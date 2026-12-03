---
name: drama3ja
description: Synthesize expressive Japanese speech locally with Aratako/Drama-3-Japanese ("drama3ja", a Japanese fine-tune of Fish Audio Drama 3) on the speech.cpp runtime (StudioYebisu GGUF; Apple Metal, Vulkan, or CPU) — cute anime-girl voices, whispered ASMR, character lines, narration. Covers setup and checksum checks, voice captions and inline delivery tags such as [囁き] and [耳元で], fixing one voice with a voice file, splitting long text, a local OpenAI-style streaming server, speed and memory per machine, and failure fixes. Use when the user asks for Japanese TTS, voice lines, ASMR or whisper audio, an anime or character voice, to set up or run Drama-3-Japanese or drama3ja, to keep one voice across clips, to stream speech from a local server, or when Drama output is cut off, silent, garbled, or changes voice.
---

# Drama-3-Japanese (drama3ja) on speech.cpp

Drama-3-Japanese is a 35B mixture-of-experts TTS model (3B active per token) that speaks Japanese
text with a voice described in words or cloned from a recording, and follows inline delivery tags.
Run it with [speech.cpp](https://github.com/nyosegawa/speech.cpp), one native binary (no Python, no
CUDA), using the `Q4_K` GGUF from
[StudioYebisu-ship-it/Drama-3-Japanese-speech-cpp-gguf](https://huggingface.co/StudioYebisu-ship-it/Drama-3-Japanese-speech-cpp-gguf).
Output is 16-bit mono at 44.1 kHz.

License: [Fish Audio Community License 1.0](https://huggingface.co/Aratako/Drama-3-Japanese/blob/main/LICENSE).

## Requirements

| Machine                                    | Works?                                       | Measured, `Q4_K`                                                                 |
| ------------------------------------------ | -------------------------------------------- | -------------------------------------------------------------------------------- |
| Apple Silicon, 32 GB+ unified memory       | Yes, Metal                                   | M4 Pro 48 GB: first audio 0.36–0.55 s, RTFx 1.1–1.2 (own run, speech.cpp 0.11.4) |
| Windows or Linux GPU with 24 GB+ free VRAM | Yes, Vulkan                                  | RTX 5090 (base Drama 3, speech.cpp docs): 0.14 s, RTFx 2.6                       |
| Smaller GPU                                | Slow: experts that do not fit run on the CPU | RTX 2080 8 GB (speech.cpp docs): RTFx 0.55                                       |
| CPU only                                   | Too slow for real time                       | RTFx about 0.23 (model card)                                                     |

RTFx is audio seconds per second of compute; above 1 streams without gaps. The model holds about
21 GiB while loaded. Disk: 22.4 GB.

## Setup

1. **Install speech.cpp.** Download the installer, read it, then run it. It checks the release's
   SHA-256 and installs to `~/.local/share/speech.cpp`, linked from `~/.local/bin/speech`.
   `--no-modify-path` leaves shell startup files alone (then call `~/.local/bin/speech`).

   ```bash
   f=$(mktemp) && curl -fsSL -o "$f" https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.sh
   less "$f"                       # read it before running
   sh "$f" --no-modify-path
   ~/.local/bin/speech --version && ~/.local/bin/speech devices
   ```

   Windows (PowerShell): download, read, then run, instead of the README's `irm … | iex`. The
   Windows release is the Vulkan build.

   ```powershell
   $f = Join-Path $env:TEMP "speech-install-$(Get-Random).ps1"
   Invoke-WebRequest https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.ps1 -OutFile $f
   Get-Content $f                  # read it before running
   powershell -ExecutionPolicy Bypass -File $f
   ```

   Use speech.cpp 0.11.3 or later: it keeps the FFN activations of fine-tunes such as this one in
   float32 range on Metal and Vulkan (older versions stop with non-finite logits).

2. **Download the model** into a folder outside any repository, keep the `.gguf.json` sidecar
   beside the `.gguf` (speech.cpp needs it), and check both against the published sums:

   ```bash
   mkdir -p ~/Models/drama-3-japanese && cd ~/Models/drama-3-japanese
   B=https://huggingface.co/StudioYebisu-ship-it/Drama-3-Japanese-speech-cpp-gguf/resolve/main
   curl -fL -C - --retry 5 -O "$B/Drama-35B-A3B-Japanese-v3-Q4_K.gguf" \
     -O "$B/Drama-35B-A3B-Japanese-v3-Q4_K.gguf.json" -O "$B/SHA256SUMS.txt" -O "$B/LICENSE"
   grep -E 'Q4_K\.gguf(\.json)?$' SHA256SUMS.txt | shasum -a 256 -c -
   ```

   Windows: `Get-FileHash -Algorithm SHA256 <file>` and compare with `SHA256SUMS.txt`. The sums
   come from the same repository, so this catches corrupt or truncated downloads, not a
   tampered repository.

Below, `M` is the full path of the `.gguf` and `speech` is the installed binary.

## Speak once

```bash
speech tts "$M" --voice none --seed 1 -o out.wav \
  "[若い女の子の、甘くてかわいいアニメ声。近い距離感で、やわらかく話している。][囁き]ねえ、耳、こっちに貸して。"
```

- A bracketed **caption** at the very start describes the voice (Japanese works best). With
  `--voice none` the caption alone picks the voice, so it changes between seeds and requests.
- **Inline tags** in brackets steer delivery from where they stand: `[耳元で][囁き]…[吐息]…`.
  Use only tags from [references/tags.md](references/tags.md); an unknown tag may be spoken. Voice
  changes (whisper, laugh) take effect readily; big emotion shifts follow the words more than the
  tag.
- `--seed` makes a take repeatable on the same device. Exit code 3 means a chunk hit
  `--max-seconds` (default 47.6 s).
- Write English words, symbols, and numbers the way they should sound when it matters (カナ or
  漢数字); the model is Japanese-only.

## Fix one voice (voice file)

Do this whenever several clips must sound like the same character.

1. Make takes of one neutral 10–15 s line with the caption, seeds 1–6:
   `for s in 1 2 3 4 5 6; do speech tts "$M" --voice none --seed $s -o take-$s.wav "[caption]<line>"; done`
   (keep the text quoted; a text that starts with `-` goes after `--`).
2. Let the user listen and pick one.
3. Build the voice from that take and **the exact words it speaks** (no caption, no tags):

   ```bash
   speech voice "$M" take-4.wav --transcript "<the line, exactly as spoken>" echan.voice.gguf
   speech tts "$M" --add-voice echan=echan.voice.gguf --voice echan -o line.wav "[甘えるように]おかえりなさい！"
   ```

- A recording is speaker 0; several recordings or speakers are possible (`--speaker`). A
  recording of a person needs their consent.
- The voice file holds codec codes, not audio. It works with every Drama file with the same codec
  hash, so copy it to other machines.
- The reference is processed on the first request (about 1–1.6 s to first audio), then reused
  (about 0.3 s). Keep it short.
- With a voice file, drop the caption from the text; tags still work.

## Long text: one or two sentences per request

speech.cpp cuts long text into chunks of about 300 bytes internally, but a long request can still
lose text. Measured: one 300-character request with a voice file lost about a third of its middle
and the end of the last sentence; the same text as three requests of one or two sentences each
came out complete. So:

- Split at `。！？`, then at `、`, to at most about 80 characters per request.
- Use the same voice file for every request (otherwise the voice drifts).
- Join the clips with ffmpeg, or stream them one after another (below).

## Serve and stream

```bash
speech serve "$M" --port 8199 --add-voice echan=echan.voice.gguf    # ready in seconds once cached
curl -sN http://127.0.0.1:8199/v1/audio/speech -H 'Content-Type: application/json' \
  -d '{"input":"[囁き]ねえ、少しだけ休憩しよ？","voice":"echan","response_format":"pcm"}' |
  ffplay -loglevel error -nodisp -autoexit -f s16le -ar 44100 -ac 1 -i -
```

- `POST /v1/audio/speech` (OpenAI style). Members: `input`, `voice` (required: `none` or an added
  voice), `response_format` `wav` (default) or `pcm`, `stream_format` `sse` (with `pcm`), and the
  model's options by name: `seed`, `temperature` (1), `top_p` (0.9), `top_k` (30), `max_seconds`.
  `instructions`, `speed`, `seconds`, and unknown members are refused with 400.
- `pcm` streams as it is made: first audio after 4 frames (0.19 s of speech). `wav` returns the
  whole file with `X-Speech-Stop` (`complete`, `max_seconds`, `model_limit`).
- One request at a time per model; later requests wait. A disconnecting client stops its request.
- It listens on 127.0.0.1 with no authentication and no TLS. Never pass `--host` with another
  address or `--cors-origin '*'`; reach another machine's server through an SSH tunnel
  (`ssh -L 8199:127.0.0.1:8199 host`).
- Other players: build a WAV with `ffmpeg -f s16le -ar 44100 -ac 1 -i in.pcm out.wav`.

## Smaller machines: the `small-IQ3_XXS` file

For GPUs of 12–16 GB or Macs with 16–24 GB, the same repository has
`Drama-35B-A3B-Japanese-v3-small-IQ3_XXS.gguf` (9.8 GB, sums in `SMALL_SHA256SUMS.txt`). It is a
different model: 36 of 40 layers keep 100 of 256 experts, distilled, then 3-bit. Measured on an
M4 Pro against `Q4_K` (5 prompts × 3 seeds): 9.5 GiB instead of 21.1 GiB, the same speed, but 3 of
15 takes cut off after the first phrase (`Q4_K`: 1 of 15). Prefer `Q4_K` when it fits.

Official speech.cpp refuses it (`general.file_type ... is 23`). It needs
`drama3-small-speechcpp.patch` from that repository (MIT; adds IQ3_XXS, per-layer expert counts,
and an opt-in pause clamp; it applies to v0.11.4). Read the patch, then build:

```bash
git clone --depth 1 --branch v0.11.4 https://github.com/nyosegawa/speech.cpp && cd speech.cpp
git submodule update --init --recursive --depth 1
git apply /path/to/drama3-small-speechcpp.patch
cmake -B build -DCMAKE_BUILD_TYPE=Release && cmake --build build -j --target speech-cli
./build/speech --version     # use this binary for the IQ3 file only
```

## Pitfalls

| Symptom                                        | Cause and fix                                                                                                                                                                                                                                                                                       |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `not finite` logits or assertion               | speech.cpp before 0.11.3 overflows FP16 on this fine-tune: update. A self-built CUDA speech.cpp is untested here; use the official Vulkan, Metal, or CPU build. Still failing on Vulkan: the model card sets `GGML_VK_DISABLE_F16=1 GGML_VK_DISABLE_COOPMAT=1 GGML_VK_DISABLE_COOPMAT2=1`.          |
| Text missing, stops mid-sentence, long silence | Known Drama behavior, worse in long requests and with IQ3. Shorten requests (above); complete takes ran 2–5 characters per second (whispers slowest), so a take above about 8 dropped text: retry with another seed. A long silence can hide a cut; check with `speech asr qwen3-asr-0.6b out.wav`. |
| Voice changes between clips                    | `--voice none` picks a new voice per request. Make a voice file.                                                                                                                                                                                                                                    |
| A tag is read aloud                            | Not in the tag list, or written with other brackets. Use `[` `]` and a listed tag.                                                                                                                                                                                                                  |
| `speech voice` output sounds off               | The transcript does not match the recording, or it includes the caption or tags. Give the exact spoken words.                                                                                                                                                                                       |
| Very slow, log says experts run on the CPU     | Not enough free GPU memory for all 40 expert layers. Close other GPU apps or use a bigger GPU; Q5_K needs about 27 GiB.                                                                                                                                                                             |
