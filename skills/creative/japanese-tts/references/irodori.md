# Irodori-TTS

A flow-matching DiT over 48 kHz DACVAE latents by Aratako
([v5-Small](https://huggingface.co/Aratako/Irodori-TTS-v5-Small),
[v5-Small-MF](https://huggingface.co/Aratako/Irodori-TTS-v5-Small-MF),
[v4.1-Small](https://huggingface.co/Aratako/Irodori-TTS-v4.1-Small),
[code](https://github.com/Aratako/Irodori-TTS)). Output: 16-bit mono, 48 kHz. It predicts each
utterance's length, synthesizes the full pass, then streams windows ahead of playback.

For **GPU-less Linux x86-64 machines, containers, and Muse VMs**, run v5 / v5-MF on
[`irodori-cpu`](irodori-cpu.md) instead of `speech.cpp` CPU (~5.8× faster, shared GGUF weights and
`.voice.gguf` files).

## Models in speech.cpp

| Name                | Upstream                      | Min speech.cpp | Default file  | Notes                                                                                                      |
| ------------------- | ----------------------------- | -------------- | ------------- | ---------------------------------------------------------------------------------------------------------- |
| `irodori-tts-v5-mf` | v5-Small-MF (MeanFlow, MIT)   | 0.16.0         | Q8_0, 1.65 GB | 4 steps, fastest v5; tags + `instructions` + continuation, **no** `voice_caption` or CFG                   |
| `irodori-tts-v5`    | v5-Small (RF, MIT)            | 0.15.0         | Q8_0, 1.66 GB | 40 steps default (`--steps 16` faster); full v5: tags, `voice_caption`, `instructions`, continuation, 60 s |
| `irodori-tts-mf`    | v4.1-Small-MF (MeanFlow, MIT) | 0.11.3         | F16, 1.92 GB  | 4 steps; emoji control, single `instructions` caption, 30 s limit                                          |
| `irodori-tts`       | v4.1-Small (RF, MIT)          | 0.11.3         | F16, 1.91 GB  | 40 steps default (`--steps 16` good balance); emoji control, 30 s limit                                    |
| `irodori-tts-large` | v4-Large (Gemma terms)        | 0.11.3         | Q8_0, 3.88 GB | Follows v4 captions/references closely; 2–4× slower                                                        |

`NAME:TYPE` selects another quantization (`irodori-tts-v5:f16`, `irodori-tts-v5:q5_k`,
`irodori-tts-mf:q5_k`); the codec stays F32, so files shrink less than LLM weights. Avoid
`irodori-tts-v5-mf:q4_k`: speech.cpp measured a 15.6% CER outlier from tail looping on a long
sentence (Q8_0/Q6_K/Q5_K scored 1.8–4.8%). `speech info <name>` prints every supported option and
range.

## Irodori-TTS v5 (recommended)

v5 reworks the control interface over v4.1: **emoji are ignored**, **Japanese `[tags]` are read
aloud or garbled**, voice and style captions are split into two fields, single-pass output doubles
to 60 s (1024 tokens), and requests can continue a previous recording.

### Voice vs style captions

| Field                               | Controls                                       | Accepted on                               | Limit      | Notes                                                                                                             |
| ----------------------------------- | ---------------------------------------------- | ----------------------------------------- | ---------- | ----------------------------------------------------------------------------------------------------------------- |
| `voice_caption` (`--voice-caption`) | **Who speaks** (free-form Japanese or English) | `irodori-tts-v5` with `--voice none` only | 256 tokens | Refused (`invalid_argument`) when a voice file/reference is given; refused (`unsupported`) on `irodori-tts-v5-mf` |
| `instructions` (`--instructions`)   | **How it is spoken** (emotion, pace, manner)   | `irodori-tts-v5` and `irodori-tts-v5-mf`  | 256 tokens | Works with both designed voices and voice files                                                                   |

Because `irodori-tts-v5-mf` was distilled without voice captions, design a voice once with
`irodori-tts-v5 --voice none --voice-caption "..."`, lock the chosen take with `speech voice` (or
`irodori-cpu voice`), and use that `.voice.gguf` with `irodori-tts-v5-mf`.

### v5 tags (English free-form + 7 scoped tags)

Text with no tags tends to sound flat because most v5 training data is tagged; placing even one
delivery tag at the start changes delivery noticeably.

1. **Free-form `[...]` tags** — lower-case English, 1–3 words, comma-separated inside one bracket.
   - **Delivery tags** color speech from where they sit until the next delivery tag:
     `[calm, measured narration]`, `[cheerful, animated]`, `[gentle]`, `[cutesy tone]`,
     `[playfully teasing]`, `[playfully exasperated]`, `[playfully smug]`, `[concerned]`,
     `[shy, breathy, hesitant]`, `[low, tense]`.
   - **Event tags** insert non-verbal sounds or pauses at that point:
     `[pause]`, `[brief pause]`, `[soft breathy giggle]`, `[soft breathy chuckle]`,
     `[soft inhalation]`, `[audible inhalation]`, `[breathy sigh]`, `[soft exhale]`, `[sharp gasp]`.
   - Frequent training descriptions with reliability tiers (1 = most common) live in upstream
     [`docs/tags.csv`](https://github.com/Aratako/Irodori-TTS/blob/main/docs/tags.csv) and
     [`docs/tag_examples.md`](https://github.com/Aratako/Irodori-TTS/blob/main/docs/tag_examples.md).
2. **Seven fixed scoped tags (`<name>…</name>`)** — bound an effect to an exact span; nestable,
   and free-form tags may appear inside (`<whisper>[gentle, breathy]…</whisper>`):

   | Scoped tag   | Effect                                                                 | Typical span                   |
   | ------------ | ---------------------------------------------------------------------- | ------------------------------ |
   | `<soft>`     | Soft, gentle, quiet voice (most common in training)                    | Sentence or whole utterance    |
   | `<whisper>`  | Whispered                                                              | Phrase, sentence, or utterance |
   | `<slow>`     | Drawn out, slower (also scales predicted duration)                     | Word, phrase, or utterance     |
   | `<fast>`     | Faster (also scales predicted duration)                                | Clause or sentence             |
   | `<forceful>` | Loud, projected, forceful                                              | Clause or sentence             |
   | `<emphasis>` | Word or phrase emphasis                                                | Word or short phrase           |
   | `<stress>`   | Strong word stress (rarest in training; `<emphasis>` is more reliable) | Single word                    |

3. **Mapping Drama-style Japanese tags to v5** (used in `kyoten-voice`, all tier-1 tags):

   | Drama tag          | v5 equivalent                                       |
   | ------------------ | --------------------------------------------------- |
   | `[甘えるように]`   | `[cutesy tone]`                                     |
   | `[優しく]`         | `[gentle]`                                          |
   | `[からかうように]` | `[playfully teasing]`                               |
   | `[呆れたように]`   | `[playfully exasperated]`                           |
   | `[囁き]`           | `<whisper>…</whisper>` (close at each sentence end) |
   | `[心配そうに]`     | `[concerned]`                                       |
   | `[得意げに]`       | `[playfully smug]`                                  |

- **Close scoped tags per sentence when streaming.** `speech.cpp` never cuts inside a scoped tag;
  leaving `<whisper>` open across several sentences delayed first audio from 1.1–2.1 s to 4.0–4.4 s
  on M4 Pro. Close `</whisper>` at `。！？!?` or before the next tag.
- **Weak tags on some seeds.** A seed can leave `<whisper>` half voiced; retry another seed, or on
  `irodori-tts-v5` raise `cfg_scale_tag` (default `5`; try `8`).

### Long text and continuation (v5)

- One v5 pass generates up to **60 s** and **1024 tokens** (including `original_text`).
- When given a multi-sentence paragraph in `speech.cpp`, v5 speaks sentence 1 alone for fast first
  audio, then continues the rest in passes up to 59 s (pieces up to 30 s past that).
- **Explicit continuation** keeps the same voice and acoustics across separate requests:

  ```bash
  speech tts irodori-tts-v5 --voice none \
    --original-audio prev.wav \
    --original-text "[calm, reflective]明日の東京は晴れです。" \
    -o next.wav "[gentle]夜には雨が降るでしょう。"
  ```

  - `speech serve`: pass `original_audio` (base64 WAV) and `original_text`.
  - `speech worker`: send PCM `chunk` lines before `synthesize` (with `sample_rate`) and
    `original_text`.
  - Both audio and text are required together; one without the other is refused. The model attends
    to at most the last `60 s − new_length` of the preceding audio.
  - Not supported in `irodori-cpu` (`unsupported`).

### Measured v5 quirks and take QA

- **Cut endings.** In `kyoten-voice` testing, v5 stopped while still sounding in 18 of 120 takes
  (v4.1: 0 of 80), and ASR often hallucinated the missing ending from context (`qwen3-asr-0.6b`
  caught 14/18; `cohere-transcribe-2.0` caught only 5/18). Check whether the last complete 50 ms
  frame RMS is within **35 dB** of the loudest 50 ms frame (`last >= loudest * 10^(-35/20)`), and
  retry with another seed when true. Apply this check to Irodori only — Drama takes naturally end
  while still sounding.
- **Loudness and noise floor.** v5 output runs roughly 3–4 dB quieter than Drama and holds a steady
  noise floor near −50 dB in silences (Drama sits near −70 dB), with any voice file.
- **Voice-file compatibility.** v4.1 and v5 share the same DACVAE codec
  (`67cb1a241c3b75d7c5f46c966fca711e7962422da98f7f32ee2863d39dbe794d`), so existing Irodori
  `.voice.gguf` files work across v4.1, v5, v5-MF, and `irodori-cpu`.

### v5 options

On top of the shared options (`voice`, `language`, `seed`, `steps`, `seconds` 0.5–60,
`duration_scale`, `speed` 0.25–4, `instructions`, `keep_tail`, `tail_window_size`,
`tail_std_threshold`, `tail_mean_threshold`):

- **v5 & v5-MF**: `original_text` (in `speech.cpp`; rejected by `irodori-cpu`).
- **`irodori-tts-v5` only** (RF guidance & sampler): `voice_caption`, `cfg_scale_text` (3),
  `cfg_scale_speaker` (5), `cfg_scale_instructions` (5; v4 used 3), `cfg_scale_voice_caption` (3),
  `cfg_scale_tag` (5), `cfg_min_t` (0.5), `cfg_max_t` (1), `cfg_min_t_voice_caption` (0.7),
  `cfg_min_t_instructions` (0.7), `cfg_min_t_tag` (0.7), `cfg_guidance_mode` (`independent` or
  `alternating`; `joint` is v4 only), `speaker_uncond_mode`, `speaker_kv_scale` / `min_t` /
  `max_layers`, `sway_coeff`, `truncation_factor`, `rescale_k`, `rescale_sigma`.

## Irodori-TTS v4 / v4.1 (emoji control)

Keep using v4.1 (`irodori-tts-mf`, `irodori-tts`, `irodori-tts-large`) when you specifically want
v4.1's emoji controls, slightly lower silence floor, or zero observed cut endings on M4 Pro.

- **Caption**: `--instructions "…"` (CLI) or `"instructions"` (server), up to 512 tokens, describes
  both voice and style (for example
  「落ち着いた女性の声で、近い距離感でやわらかく自然に読み上げてください。」). With a voice
  file it steers style over the reference voice.
- **Emoji in the text** steer delivery from where they stand; repeating one strengthens it.
  speech.cpp keeps the official runtime's 56 allowed emoji and strips others (45 described in
  upstream's
  [`EMOJI_ANNOTATIONS.md`](https://huggingface.co/Aratako/Irodori-TTS-v4.1-Small/blob/main/EMOJI_ANNOTATIONS.md)):

  | Emoji | Effect                | Emoji | Effect             | Emoji | Effect            |
  | ----- | --------------------- | ----- | ------------------ | ----- | ----------------- |
  | 👂    | whisper, close to ear | 😮‍💨    | breath, sigh       | 💋    | lip noise         |
  | 👅    | licking, wet sounds   | 🌬️    | heavy breathing    | 😮    | gasp              |
  | 🫶    | gently                | 😏    | teasing, coaxing   | 🫣    | shy               |
  | 🤭    | giggle                | 😊    | cheerful           | 😆    | joyful            |
  | 😪    | sleepy, languid       | 🥱    | yawn               | 😴    | sleep talk, snore |
  | 🥺    | trembling, timid      | 😭    | sobbing            | 😠    | angry, sulking    |
  | 😲    | surprise              | 😰    | flustered, stutter | 🙄    | exasperated       |
  | 😎    | proud                 | 🙏    | pleading           | 😌    | relieved          |
  | ⏸️    | pause                 | 🐢    | slowly             | ⏩    | fast              |
  | 📞    | over the phone        | 📢    | echo, reverb       | 🎵    | humming           |
  | 🤧    | cough, sniffle        | 🥤    | gulp               | 📖    | narration         |

- **v4 limits**: at most **30 s** and **256 tokens** per request (`speech tts` and `speech serve`
  split longer text into sentences with a 0.9 s pause, cutting at commas if needed). `irodori-tts-mf`
  may slur words past ~18 s (~100 characters) in a single sentence; cut long sentences at commas.
- **v4 options**: `steps` (4 MF, 40 RF), `seconds` (0.5–30), `duration_scale`, `speed` (0.25–4),
  `seed`, plus RF/Large guidance (`cfg_scale_text` 3, `cfg_scale_speaker` 5,
  `cfg_scale_instructions` 3, `cfg_guidance_mode` including `joint`, `sway_coeff`, …).

## Voice files

Always use a voice file for text of more than one sentence (or use v5 continuation): with
`--voice none`, independent requests draw new voices (measured on v4.1: pitch dropped from
450–560 Hz to 290–380 Hz on the second sentence; with a voice file it stayed within 270–360 Hz).

```bash
speech voice irodori-tts-v5-mf ref1.wav ref2.wav name.voice.gguf
# Or on CPU-only Linux:
irodori-cpu voice ref1.wav ref2.wav name.voice.gguf
```

- No transcript required; accepts one or more WAVE files up to **120 s** total (brought to -16 LUFS
  unless `--lufs` or `--keep-loudness`).
- For long references on v5, concatenating multiple clean short utterances from the same speaker
  matches how v5 was trained (about 30 s captures most similarity gain; passing multiple clips to
  `speech voice` / `irodori-cpu voice` joins them automatically).
- One `.voice.gguf` works across every Irodori model (v4.1, v4-Large, v5, v5-MF) and both
  `speech.cpp` and `irodori-cpu`.
- A `.speaker.safetensors` file from official Speaker Inversion training converts via
  `speech voice <model.gguf> x.speaker.safetensors out.voice.gguf` (works only with that model).

## Small devices, CPU-only hosts, and browser

- **Linux x86-64 without a GPU (VMs, containers, Muse)**: use [`irodori-cpu`](irodori-cpu.md)
  (2.4–3.1 GiB RAM, up to 4.03 RTFx on 4 vCPUs in `int8`).
- **Browser / WebAssembly**: `speech.cpp` ships a WebAssembly build of `libspeech`
  ([browser docs](https://github.com/nyosegawa/speech.cpp/blob/main/docs/browser.md)).
- **Phones**: at ~1.0–1.7 GB (`q8_0`/`q5_k`/`q4_k`), Irodori fits mobile devices Drama cannot. A
  community ONNX int8 export of v4.1-Small-MF made a 4.9 s sentence in 8.2 s on a Galaxy Z Fold6 CPU
  (1.3 GB peak):
  [Ryoppi/Irodori-TTS-v4.1-Small-MF-ONNX-int8](https://huggingface.co/Ryoppi/Irodori-TTS-v4.1-Small-MF-ONNX-int8)
  (its fast decoder is app-locked; the rest is usable).

## Outside speech.cpp / irodori-cpu

Neither `speech.cpp` nor `irodori-cpu` runs LoRA adapters, SilentCipher audio watermarking, or
unlisted community fine-tunes such as
[phasefield-audio/Irodori-TTS-v4.1-Anime](https://huggingface.co/phasefield-audio/Irodori-TTS-v4.1-Anime)
(MIT). For those, use the official PyTorch runtime from
[Aratako/Irodori-TTS](https://github.com/Aratako/Irodori-TTS) (CUDA, ROCm, XPU, CPU, or macOS MPS).
