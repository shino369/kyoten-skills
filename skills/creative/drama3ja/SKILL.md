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

**License (Fish Audio Community License 1.0):** free for personal and research use; commercial use
only while annual revenue is under USD 500,000; never offer it to others as a TTS, voice, or
cloning service. Never clone a real person's voice without their consent. Keep the weights out of
any repository.

## Requirements

| Machine                                    | Works?                                       | Measured (speech.cpp, `Q4_K`)                       |
| ------------------------------------------ | -------------------------------------------- | --------------------------------------------------- |
| Apple Silicon, 32 GB+ unified memory       | Yes, Metal                                   | M4 Pro 48 GB: first audio 0.36–0.55 s, RTFx 1.1–1.2 |
| Windows or Linux GPU with 24 GB+ free VRAM | Yes, Vulkan                                  | RTX 5090 (base Drama 3): 0.14 s, RTFx 2.6           |
| Smaller GPU                                | Slow: experts that do not fit run on the CPU | RTX 2080 8 GB: RTFx 0.55                            |
| CPU only                                   | Too slow for real time                       | RTFx about 0.23                                     |

RTFx is audio seconds per second of compute; above 1 streams without gaps. The model holds about
21 GiB while loaded. Disk: 22.4 GB.

## Setup

1. **Install speech.cpp.** Download the installer, read it, then run it. It checks the release's
   SHA-256 and installs to `~/.local/share/speech.cpp`, linked from `~/.local/bin/speech`.
   `--no-modify-path` leaves shell startup files alone (then call `~/.local/bin/speech`).

   ```bash
   curl -fsSL -o /tmp/speech-install.sh https://raw.githubusercontent.com/nyosegawa/speech.cpp/main/install.sh
   less /tmp/speech-install.sh
   sh /tmp/speech-install.sh --no-modify-path
   ~/.local/bin/speech --version && ~/.local/bin/speech devices
   ```

   Windows: the same with `install.ps1` from the same folder in PowerShell; the Windows release is
   the Vulkan build, which is the one to use (see Pitfalls).

2. **Download the model** into a folder outside any repository, keep the `.gguf.json` sidecar
   beside the `.gguf` (speech.cpp needs it), and check both against the published sums:

   ```bash
   mkdir -p ~/Models/drama-3-japanese && cd ~/Models/drama-3-japanese
   B=https://huggingface.co/StudioYebisu-ship-it/Drama-3-Japanese-speech-cpp-gguf/resolve/main
   curl -fL -C - --retry 5 -O "$B/Drama-35B-A3B-Japanese-v3-Q4_K.gguf" \
     -O "$B/Drama-35B-A3B-Japanese-v3-Q4_K.gguf.json" -O "$B/SHA256SUMS.txt" -O "$B/LICENSE"
   grep 'Q4_K.gguf' SHA256SUMS.txt | shasum -a 256 -c -
   ```

   Windows: `Get-FileHash -Algorithm SHA256 <file>` and compare with `SHA256SUMS.txt`.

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
  ffplay -loglevel error -nodisp -autoexit -f s16le -ar 44100 -ch_layout mono -i -
```

- `POST /v1/audio/speech` (OpenAI style). Members: `input`, `voice` (required: `none` or an added
  voice), `response_format` `wav` (default) or `pcm`, `stream_format` `sse` (with `pcm`), and the
  model's options by name: `seed`, `temperature` (1), `top_p` (0.9), `top_k` (30), `max_seconds`.
  `instructions`, `speed`, `seconds`, and unknown members are refused with 400.
- `pcm` streams as it is made: first audio after 4 frames (0.19 s of speech). `wav` returns the
  whole file with `X-Speech-Stop` (`complete`, `max_seconds`, `model_limit`).
- One request at a time per model; later requests wait. A disconnecting client stops its request.
- It listens on 127.0.0.1 without authentication. Never bind it to another address; use an SSH
  tunnel (`ssh -L 8199:127.0.0.1:8199 host`) to reach another machine's server.
- Other players: build a WAV with `ffmpeg -f s16le -ar 44100 -ac 1 -i in.pcm out.wav`.

## Pitfalls

| Symptom                                        | Cause and fix                                                                                                                                         |
| ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `not finite numbers` assertion on NVIDIA       | `Q4_K`/`Q5_K` overflow FP16 in ggml-cuda. Use the Vulkan build (the official Linux/Windows release), Metal, or CPU, never a CUDA build of speech.cpp. |
| Text missing, stops mid-sentence, long silence | Known Drama behavior, worse in long requests. Shorten requests (above); retry with another seed; check with `speech asr qwen3-asr-0.6b out.wav`.      |
| Voice changes between clips                    | `--voice none` picks a new voice per request. Make a voice file.                                                                                      |
| A tag is read aloud                            | Not in the tag list, or written with other brackets. Use `[` `]` and a listed tag.                                                                    |
| `speech voice` output sounds off               | The transcript does not match the recording, or it includes the caption or tags. Give the exact spoken words.                                         |
| Very slow, log says experts run on the CPU     | Not enough free GPU memory for all 40 expert layers. Close other GPU apps or use a bigger GPU; Q5_K needs about 27 GiB.                               |
| `IQ3_XXS` file from the same repository        | Needs a third-party patch to speech.cpp and a source build, and has no published quality numbers. Prefer `Q4_K`; read the patch before applying it.   |

The StudioYebisu card says "based on fishaudio/s2-pro" and "non-commercial only"; upstream
([Aratako/Drama-3-Japanese](https://huggingface.co/Aratako/Drama-3-Japanese)) is based on
`fishaudio/drama-3` and its LICENSE file is the Fish Audio Community License above. Trust upstream.
