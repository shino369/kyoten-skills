# Irodori-TTS

A flow-matching DiT over DACVAE latents by Aratako
([Irodori-TTS-v4.1-Small](https://huggingface.co/Aratako/Irodori-TTS-v4.1-Small),
[code](https://github.com/Aratako/Irodori-TTS)). Output: 16-bit mono, 48 kHz. It predicts each
sentence's length, makes the whole sentence, then streams it.

## Models in speech.cpp

| Name                | Upstream                 | File (default type) | Notes                                                     |
| ------------------- | ------------------------ | ------------------- | --------------------------------------------------------- |
| `irodori-tts-mf`    | v4.1-Small-MF (MeanFlow) | F16, 1.92 GB        | 4 steps, fastest; fixed guidance                          |
| `irodori-tts`       | v4.1-Small (RF)          | F16, 1.91 GB        | 40 steps by default; `--steps 16` is a good speed balance |
| `irodori-tts-large` | v4-Large (Gemma licence) | Q8_0, 3.88 GB       | Follows captions and references more closely; 2–4× slower |

`NAME:TYPE` fetches another type (`irodori-tts-mf:q5_k`); the codec stays F32, so files shrink
little. `speech info <name>` lists options and ranges.

## Text and style

- Caption: `--instructions "…"` (CLI) or `"instructions"` (server), at most 512 tokens, such as
  「落ち着いた女性の声で、近い距離感でやわらかく自然に読み上げてください。」. With a voice file it steers
  style over the reference voice.
- Emoji in the text steer delivery from where they stand; repeating one strengthens it.
  ASMR and character use:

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

  speech.cpp keeps the official runtime's 56 allowed emoji and removes others; descriptions for 45
  of them are in upstream's
  [`EMOJI_ANNOTATIONS.md`](https://huggingface.co/Aratako/Irodori-TTS-v4.1-Small/blob/main/EMOJI_ANNOTATIONS.md).

## Options and limits

- `steps` (4 MF, 40 RF), `seconds` (0.5–30, fixes the length), `duration_scale`, `speed`
  (0.25–4), `seed`, and for RF/Large the guidance options (`cfg_scale_text` 3,
  `cfg_scale_speaker` 5, `cfg_scale_instructions` 3, `sway_coeff`, …).
- A request speaks at most 30 s and at most 256 tokens; `speech tts` and the server split longer
  text into sentences with a 0.9 s pause, cutting at commas when a sentence is too long.
- MF may slur a few words past about 18 s (about 100 characters) of one sentence; cut long
  sentences at commas.

## Voice files

Always use one for text of more than one sentence: each sentence is its own request, and with
`--voice none` each draws a new voice (measured: pitch dropped from about 450–560 Hz to 290–380 Hz
at the second request of a sleepy and a whispered line; with a voice file it stayed within about
270–360 Hz).

`speech voice irodori-tts-mf ref1.wav ref2.wav … name.voice.gguf` (no transcript; up to 120 s in
total; brought to -16 LUFS unless `--lufs` or `--keep-loudness`). About 30 s of clean reference
gives most of the similarity gain upstream measured. A `.speaker.safetensors` from official
Speaker Inversion training converts with `speech voice <model.gguf> x.speaker.safetensors out.voice.gguf`.

## Phones and other small devices

At about 2 GB (0.9–1.2 GB as `q4_k`/`q8_0`), Irodori fits devices Drama cannot. speech.cpp has a
WebAssembly build of its library ([browser docs](https://github.com/nyosegawa/speech.cpp/blob/main/docs/browser.md)).
A community ONNX int8 export of v4.1-Small-MF made a 4.9 s sentence in 8.2 s on a phone CPU
(Galaxy Z Fold6, 1.3 GB peak):
[Ryoppi/Irodori-TTS-v4.1-Small-MF-ONNX-int8](https://huggingface.co/Ryoppi/Irodori-TTS-v4.1-Small-MF-ONNX-int8)
(its fast decoder is app-locked; the rest is usable).

## Outside speech.cpp

speech.cpp has no LoRA adapters and no SilentCipher watermark, and does not list community
fine-tunes such as
[phasefield-audio/Irodori-TTS-v4.1-Anime](https://huggingface.co/phasefield-audio/Irodori-TTS-v4.1-Anime)
(anime-style speech, MIT). For those, use the official PyTorch runtime from the
[Irodori-TTS repository](https://github.com/Aratako/Irodori-TTS) (CUDA, ROCm, XPU, CPU, or macOS
MPS); follow its README.
