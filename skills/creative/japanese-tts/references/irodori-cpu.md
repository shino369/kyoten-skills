# irodori-cpu (CPU-only runtime for Irodori-TTS v5)

[nyosegawa/irodori-cpu](https://github.com/nyosegawa/irodori-cpu) (Apache-2.0) runs
Irodori-TTS **v5-Small** and **v5-Small-MF** on machines without a GPU. It is a single C++17 binary
(no Python, no CUDA) built for fast CPU inference on Linux x86-64 hosts, containers, and cloud VMs
such as Muse.

On a 4-vCPU AMD EPYC host, `irodori-cpu` runs `irodori-tts-v5-mf` **5.8× faster** than `speech.cpp`
on the same CPU (`2.18` vs `0.374` RTFx in `f32`, and up to `4.03` RTFx in `int8`).

## When to pick `irodori-cpu` vs `speech.cpp`

| Need                                                                                     | Use               |
| ---------------------------------------------------------------------------------------- | ----------------- |
| GPU-less Linux x86-64 machine, container, or Muse VM (Irodori v5 / v5-MF)                | **`irodori-cpu`** |
| macOS Apple Silicon (Metal), Windows/Linux GPU (Vulkan), or Drama-3 / Irodori v4.1 / ASR | **`speech.cpp`**  |
| HTTP server (`speech serve`), real-time audio streaming, or `original_text` continuation | **`speech.cpp`**  |

Platform scope: prebuilt releases target **Linux x86-64 (glibc 2.34+)** (Ubuntu 22.04+, Debian 12+,
Fedora 35+, RHEL 9+). Source builds (`cmake -B build && cmake --build build -j`) work on other
POSIX systems with CMake 3.20+ and a C++17 compiler. Its CLI tools use POSIX process/file APIs
(`posix_spawnp`, `fcntl.h`), so native Windows is not supported — use WSL2 or `speech.cpp` on
Windows.

## Install and update

Download the installer, inspect it, then run it (`install.sh` checks the release archive against
`SHA256SUMS`, unpacks to `~/.local/share/irodori-cpu/<version>/`, and links
`~/.local/bin/irodori-cpu`; `--no-modify-path` leaves shell startup files untouched):

```sh
f=$(mktemp) && curl -fsSL -o "$f" https://raw.githubusercontent.com/nyosegawa/irodori-cpu/main/install.sh
less "$f"                       # read before running
sh "$f" --no-modify-path
~/.local/bin/irodori-cpu --help
```

Update an existing install with `~/.local/bin/irodori-cpu update` (`--check` only reports whether a
newer release exists).

Build from source on non-x86-64 POSIX hosts or older glibc:

```sh
git clone --depth 1 https://github.com/nyosegawa/irodori-cpu && cd irodori-cpu
cmake -B build && cmake --build build -j
```

CPUs without AVX-512 still run via plain fallback kernels, several times slower.

## Models and shared cache

| Name                | Upstream (MIT)                    | Default steps | Voice caption        | File (`:q8_0` default / `:f16`) |
| ------------------- | --------------------------------- | ------------- | -------------------- | ------------------------------- |
| `irodori-tts-v5-mf` | `Aratako/Irodori-TTS-v5-Small-MF` | 4             | no (`unsupported`)   | 1.65 GB / 2.73 GB               |
| `irodori-tts-v5`    | `Aratako/Irodori-TTS-v5-Small`    | 40 (guided)   | yes (`--voice none`) | 1.66 GB / 2.75 GB               |

- Models are fetched on first use (or upfront via `irodori-cpu pull <name>`) and verified against
  pinned revisions and SHA-256 digests.
- Model files live in `speech.cpp`'s cache directory, so `irodori-cpu` and `speech.cpp` share the
  same GGUF weights without downloading twice.
- Voice files (`.voice.gguf`) are also shared across `irodori-cpu` and `speech.cpp` (headers match
  byte-for-byte; latents match at 109–115 dB SNR against `speech voice --device cpu`).

## Commands and options

```sh
# 1. Fetch model (optional; say/worker/voice fetch on first use)
irodori-cpu pull irodori-tts-v5-mf

# 2. Lock a reference recording (WAVE, 16/24/32-bit int or 32-bit float, any rate/channels, up to 120 s total)
irodori-cpu voice ref.wav me.voice.gguf              # optional: --lufs -16, --keep-loudness, --model

# 3. Speak with a voice file (fast 4-step MeanFlow; use English v5 tags)
irodori-cpu say irodori-tts-v5-mf --voice me.voice.gguf --precision int8 \
  --instructions "明るく元気な話し方" \
  --text "[cheerful, animated]明日の東京は晴れです。" -o out.wav

# 4. Speak with a designed voice (v5-Small only; v5-Small-MF refuses --voice-caption)
irodori-cpu say irodori-tts-v5 --voice none \
  --voice-caption "落ち着いた低い男性の声" \
  --instructions "ゆっくり話す" \
  --text "[calm, measured narration]明日の東京は晴れです。" -o out.wav

# 5. Persistent worker (JSON Lines on stdin/stdout, same protocol as `speech worker`)
irodori-cpu worker irodori-tts-v5-mf --add-voice me=me.voice.gguf --threads 2 --precision int8
```

Key runtime flags for `say` and `worker`:

- **`--precision f32|bf16|int8`** (default `f32`): precision for DiT and codec matrix products.
  Text/caption/speaker encoders and duration prediction stay `f32` in every mode so accuracy stays
  close to upstream. `bf16` requires `AVX512_BF16`; `int8` requires `AVX512_VNNI`. `bf16`/`int8`
  produce a different take than `f32` at the same seed, with comparable ASR CER and lower memory
  (`2.4 GiB` peak in `int8` vs `3.1 GiB` in `f32`). If the CPU lacks those AVX-512 flags, omit
  `--precision`.
- **`--threads N`**: worker thread count (default: logical CPUs). Inside CPU-capped containers or
  VMs (such as Muse's ~1.5-CPU cap on 4 vCPUs), fewer threads than logical CPUs run faster (for
  example `--threads 2`).
- **Request options**: identical names and ranges to `speech.cpp`'s Irodori-TTS v5 options (`seed`,
  `steps`, `speed`, `seconds`, `duration_scale`, `instructions`, `keep_tail`, `tail_*`, plus
  `voice_caption` and `cfg_*` / sampler options on `irodori-tts-v5` only). CLI flags set defaults
  for every worker request.
- **Unsupported vs `speech.cpp`**: `original_text` (continuation) is rejected with `unsupported`;
  there is no HTTP server or audio streaming.
- **Memory**: allow ~2.4–3.1 GiB RAM and run one `irodori-cpu` process at a time.
- **Tags**: write v5 tags in English (`[soft breathy giggle]`, `[gentle]`, `<whisper>…</whisper>`),
  even though one upstream README snippet shows `[笑い]` — Japanese `[...]` tags can be spoken or
  garbled by Irodori-TTS v5.

## Designing a voice and reading long text on CPU

Because `irodori-tts-v5` is ~5–6× slower than `irodori-tts-v5-mf` on CPU and `v5-mf` rejects
`voice_caption`, follow the **design-once, speak-with-MF** workflow:

1. Generate ~5 candidate clips with `irodori-tts-v5 --voice none --voice-caption "..."` (or run
   `skills/irodori-cpu/scripts/candidates.py` from a clone of `nyosegawa/irodori-cpu`).
2. Let the user pick a candidate, then freeze it once with
   `irodori-cpu voice candidate-3.wav my-voice.voice.gguf`.
3. Synthesize all subsequent lines with `irodori-tts-v5-mf --voice my-voice.voice.gguf`.

For multi-sentence or book-length text (one `irodori-cpu` request makes up to 60 s and does not
continue prior audio):

- Keep one `irodori-cpu worker` alive and send one sentence per JSON Line request:
  ```json
  {
    "type": "synthesize",
    "id": "1",
    "text": "[calm, measured narration]こんにちは。",
    "voice": "me",
    "seed": 1
  }
  ```
  The worker replies with base64 16-bit mono PCM `chunk` lines (48 kHz, 1 s per chunk) followed by
  an `end` line with `seed`, `samples`, `stop`, and per-stage timings (`error` on bad options).
- Or use the repository's `skills/irodori-cpu/scripts/read-aloud.py`: it loads the worker once,
  splits at Japanese sentence endings (`。！？!?`) and falls back to commas on long sentences,
  caches each piece in `OUT.wav.parts/` so an interrupted run resumes without redoing finished
  lines, and splices with `--pause` (default `0.3 s`) and `--paragraph-pause` (`0.7 s`).

### Muse VM notes

- Store outputs and voice files under `/home/hatch/irodori/` (only `/home/hatch` persists across VM
  replacements) and call `~/.local/bin/irodori-cpu` directly (it is often not on an agent's `PATH`).
- Pass `--threads 2 --precision int8` on Muse (4 vCPUs capped near ~1.5 CPUs; yields ~1.1–1.3 RTFx
  on AMD EPYC 9D25 VMs, or roughly half on other CPUs).
- Run `read-aloud.py` in the foreground: background processes may be terminated when a turn ends;
  re-running the same command resumes from `OUT.wav.parts/`.

## Measured speed and accuracy (upstream, 2026-12-11)

GCP `c4d-highcpu-4` (AMD EPYC 9B45, 4 vCPU), 20 Japanese sentences (~150 s audio), RTFx (audio
seconds per compute second; higher is faster), CER via `qwen3-asr-1.7b`:

| Configuration                                      | `f32`         | `bf16`        | `int8`        |
| -------------------------------------------------- | ------------- | ------------- | ------------- |
| `irodori-tts-v5-mf`, 4 steps, 4 threads            | 2.18          | 3.02          | 4.03          |
| `irodori-tts-v5`, 40 steps, 4 threads              | 0.340         | 0.543         | 0.750         |
| `irodori-tts-v5`, 16 steps, 4 threads              | 0.728         | 1.124         | 1.549         |
| `irodori-tts-v5-mf`, capped at 1.5 CPUs, 2 threads | 1.68          | 2.46          | 3.25          |
| CER (`qwen3-asr-1.7b`), MF / v5-Small              | 1.74% / 1.00% | 1.82% / 1.08% | 1.16% / 0.91% |
| Peak memory, MF                                    | 3.1 GiB       | 3.0 GiB       | 2.4 GiB       |

Baseline on the same CPU with `speech.cpp` worker: `0.374` RTFx for `v5-Small-MF`, `0.094` RTFx for
`v5-Small` (40 steps).
