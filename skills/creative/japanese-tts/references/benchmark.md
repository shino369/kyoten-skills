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
