# Japanese TTS benchmark

## Own run (2026-12-04)

Apple M4 Pro, 48 GB, speech.cpp 0.11.4 with Metal (the Drama IQ3 file on the patched build). Five
prompts (cheerful, whispered ASMR, teasing, sleepy, one 76-character paragraph), seeds 1–3, voice
`none` with the caption 「若い女の子の、甘くてかわいいアニメ声。近い距離感で、やわらかく親しげに話している。」
(Irodori: `instructions` plus emoji; Drama: a leading bracket plus tags), streamed as PCM through
`speech serve`, one request at a time.

| Model                          | Memory   | Load  | First audio | RTFx      | Coverage mean / min | Takes < 0.6 |
| ------------------------------ | -------- | ----- | ----------- | --------- | ------------------- | ----------- |
| `irodori-tts-mf` F16           | 2.0 GB   | 2 s   | 0.14–0.20 s | 9.2–10.2  | 0.86 / 0.69         | 0 / 15      |
| `irodori-tts` F16, 40 steps    | 2.0 GB   | 2 s   | 1.04–2.03 s | 2.1–2.7   | 0.88 / 0.79         | 0 / 15      |
| Drama-3-Japanese `Q4_K`        | 21.1 GiB | 6.6 s | 0.35–0.55 s | 1.13–1.25 | 0.80 / 0.32         | 1 / 15      |
| Drama-3-Japanese small IQ3_XXS | 9.5 GiB  | 12 s  | 0.32–0.50 s | 0.96–1.25 | 0.73 / 0.04         | 3 / 15      |

- Memory: the server's physical footprint after one request. Load: until the server answers,
  with the file in the OS cache.
- First audio: the server's own figure. Irodori's includes making the whole first sentence.
- RTFx: audio seconds over request seconds (Irodori's audio includes 0.9 s pauses between
  sentences).
- Coverage: the share of the prompt's characters (tags, emoji, punctuation removed; katakana
  folded to hiragana) found in a Qwen3-ASR 0.6B transcript. Kanji/kana spelling differences cap
  some short lines near 0.8 for every model, so read it as completeness, not accuracy. A take
  under 0.6 stopped early or lost a sentence.
- Irodori runs here used `--voice none`, so each sentence (2–3 requests per prompt) could draw a
  different voice; use a voice file for real use (see irodori.md).
- Not measured: expressiveness. In a listening test (one listener), Drama was preferred for cute and
  whispered voices.

Long requests (Drama `Q4_K`, one 300-character text):

| Request                         | Audio  | Result                                        |
| ------------------------------- | ------ | --------------------------------------------- |
| One request, voice file         | 35.6 s | about a third missing mid-text, last line cut |
| One request, `--voice none`     | 53.8 s | complete except the last two words            |
| Three requests, same voice file | 27 s   | complete, 0.31–0.32 s first audio each        |

## With a reference voice (2026-12-04)

Same machine and prompts, seeds 1–3, a 22 s free-material sample of an adult woman as the voice
file (no caption). Drama needs the reference's words: the first run used an ASR transcript with
two misheard words; "clean" used an 11 s span whose words were certain. Similarity: cosine of
SpeechBrain ECAPA (VoxCeleb) embeddings against the sample, median over complete takes; the same
measure gives 0.41–0.45 for the caption-only takes above (an unrelated voice). Tail: the last 2 s
of a take against the rest of it, takes over 5 s.

| Model, reference                                   | Complete (coverage ≥ 0.6) | Coverage mean | Similarity | Tail median / min |
| -------------------------------------------------- | ------------------------- | ------------- | ---------- | ----------------- |
| `irodori-tts-mf`, full sample                      | 14 / 15                   | 0.82          | 0.80       | 0.66 / 0.36       |
| `irodori-tts` 40 steps, full sample                | 15 / 15                   | 0.87          | 0.79       | 0.67 / 0.54       |
| Drama `Q4_K`, full sample                          | 10 / 15                   | 0.63          | 0.84       | 0.74 / 0.55       |
| Drama `Q4_K`, clean span                           | 12 / 15                   | 0.68          | 0.81       | 0.68 / 0.52       |
| Drama small IQ3_XXS, full sample                   | 6 / 15                    | 0.40          | 0.83       | 0.71 / 0.55       |
| Drama `Q4_K`, clean span, one sentence per request | 30 / 33 sentences         | 0.77          | 0.71*      | 0.69 / 0.46       |

\* Short clips give noisier embeddings. The three failed sentences were empty (0.05 s); retrying
two of them with four other seeds each gave 7 complete takes of 8.

- Speed was as without a reference (Irodori MF 0.13–0.22 s first audio, RTFx 9–10; Drama
  RTFx 1.1–1.25 on complete takes), except Drama's first request in a voice: 1.6 s first audio
  with the 22 s reference, 1.0 s with the 11 s span.
- The Irodori takes whose ending drifted most (tail 0.36–0.54) all end in a short sentence
  (「かわいいなぁ。」, 「おやすみ、また明日ね。」). Without a voice file the same measure reached 0.18.

## speech.cpp's published numbers

From speech.cpp's model pages (20 Japanese sentences, one reference voice, one request at a
time; CER by Qwen3-ASR 1.7B):

| Model                         | Device                      | First audio p50 | RTFx | CER  |
| ----------------------------- | --------------------------- | --------------- | ---- | ---- |
| `irodori-tts-mf` F16          | Apple M5, Metal             | 0.16 s          | 9.0  | 6.1% |
| `irodori-tts-mf` F16          | RTX 2080, Vulkan            | 0.12 s          | 18   | 6.4% |
| `irodori-tts`, 16 steps       | Apple M5, Metal             | 0.75 s          | 4.9  | 3.2% |
| `irodori-tts-large`, 16 steps | Apple M5, Metal             | 2.11 s          | 1.7  | 5.6% |
| `drama-3` (base) `Q4_K`       | Apple M5 32 GB, Metal       | 0.28 s          | 1.1  | 1.8% |
| `drama-3` (base) `Q4_K`       | RTX 5090, Vulkan            | 0.14 s          | 2.6  | 1.2% |
| `drama-3` (base) `Q4_K`       | RTX 2080 8 GB + CPU experts | 0.57 s          | 0.55 | 2.3% |

The StudioYebisu card reports Drama-3-Japanese `Q4_K` at RTFx about 0.23 on CPU only, and the IQ3
file with its CUDA patch at RTFx 3.9 and 0.28 s first audio on an RTX 4090.

## Windows RTX 5090 spot-check (2026-12-04)

Windows x64, RTX 5090 (32 GB), speech.cpp 0.11.4 official Vulkan build (`Vulkan0`, default flags,
no `GGML_VK_DISABLE_*` needed), whispered Japanese ASMR takes after first-run shader compile:

| Model                       | Load      | First audio | RTFx    | Notes                                                                                |
| --------------------------- | --------- | ----------- | ------- | ------------------------------------------------------------------------------------ |
| `irodori-tts-mf` F16        | 0.8–1.5 s | 0.10–0.11 s | 47–63   | Both `--voice none` and voice file                                                   |
| `irodori-tts` F16, 40 steps | 1.1 s     | 0.44–0.48 s | 17–18   | Voice file, 3-sentence ASMR                                                          |
| Drama-3-Japanese `Q4_K`     | 5.6–6.7 s | 0.09–0.50 s | 3.0–3.6 | Full GPU, zero `not finite` errors; 0.09–0.21 s warm cached voice via `speech serve` |
