# Story Demo Video: Voice Lines, Lip Sync, Pointer Gaze, Captions, BGM

How a 30 s 3:4 demo (1080×1440, 30 fps) of a finished model was made and revised with the user
over several review rounds. For the plain showcase renderer (60 fps, springs, prop cross-dissolve), see
[web-qa-and-video.md](web-qa-and-video.md) §3; this file adds the parts a "cute demo" needs.

## 1. Agree on the brief first

Ask, or state your defaults, before rendering:

- Length, aspect ratio, frame rate. Background: use the viewer's own background colour (flat).
- **Camera distance.** Users disliked close-ups: keep at least ~70 % of the canvas height in frame
  (1900 of 2752 rig pixels).
- What to show: each expression, its **shut mouth held silent for 1–3 s** (the initial "v", "o",
  "^" shapes are part of the design), toggles (for example the moe-sleeve arm pose at the
  climax), gaze following a pointer.
- Text: titles, badges and speech bubbles were rejected. Kinetic words at random places, few
  lines, worked (§5).
- Voice lines and their tone, and the music (§6, §7).

## 2. Drive everything from one timeline file

Keep a JSON timeline in beats (one tempo for music, motion and text), for example:

```json
{
  "bpm": 135,
  "fps": 30,
  "seconds": 30,
  "background": "#ffc6dd",
  "bgm": { "fromBeat": 80, "gainDb": -2, "fadeIn": 0.05, "fadeOut": 1.4 },
  "lines": [{ "id": "teasing", "take": "teasing_s46.wav", "beat": 9.5 }],
  "chops": [
    { "take": "teasing_s46.wav", "cut": 0.13, "beats": [44.5, 45, 45.5] }
  ],
  "segments": [
    { "beat": 0, "expression": "exp_smug" },
    { "beat": 48, "expression": "exp_flustered" }
  ],
  "toggles": { "tongue": [[15.3, 16.45]], "moe": [[48, 70]] },
  "tilt": [{ "beat": 0, "z": 0 }],
  "camera": [{ "beat": 0, "cx": 720, "cy": 860, "h": 2150 }],
  "bumps": [16, 48, 64],
  "pointer": [{ "beat": 0, "x": 1700, "y": 2050 }],
  "clicks": [9.25, 9.75],
  "pat": { "from": 48, "x": 720, "y": 215, "amp": 95, "period": 1 }
}
```

A mixer script reads the same file to place voice, chops, clicks and the BGM section, and writes
the voice-only track and each line's voiced start/end for the page. Each user comment then
becomes a small timeline edit and a re-render.

## 3. Deterministic frame capture

- Serve a custom page with the build's `export_web` files, the timeline, the voice-only WAV and
  the line placements. Create the `P2LPlayer`, call `stop()`, then per frame: set parameters,
  `update(1 / fps)`, `draw()`, then draw text, cursor and effects on a 2D canvas over the WebGL
  canvas.
- Playwright Chromium, viewport 540×720 at `deviceScaleFactor: 2` (1080×1440). SwiftShader
  (`--use-gl=angle --use-angle=swiftshader`) is slower than GPU but stable. Pipe
  `page.screenshot({ type: 'png' })` frames into ffmpeg `-f image2pipe -framerate 30 -i -` with
  the mixed audio, `libx264 -crf 16 -pix_fmt yuv420p` (bt709), AAC 192k. 900 frames took about
  2 min 40 s on an M4 Pro.
- Add a stills mode that writes only chosen frames as PNGs: check timing changes in seconds,
  then render the full video, then pull frames from the final MP4 (`select='eq(n\,600)+…'`,
  `tile`) for a last look.
- Camera: fit scale `min(W / canvasW, H / canvasH)`; key the centre and the rig height shown;
  ease between keys. A "bump" (3.5 % zoom-in decaying over 0.14 s, plus a 0.1 s white flash) on
  music section boundaries; a small shake on angry lines.

## 4. Face and body

- **Expressions:** call `expression(id)` when a segment starts; the runtime cross-fades (0.5 s),
  so the shut shapes must step, not fade ([polish-playbook.md](polish-playbook.md) §3).
- **Gaze from the pointer:** `lookAt(clamp((p.x − face.x) / 520), clamp((face.y − p.y) / 520))`
  with the face position in rig pixels; tilt the head with keyed `ParamAngleZ`; set the body
  share as in the viewer.
- **Pointer story:** a cursor that wanders, clicks near the face (press squash, ripple, small
  hearts), circles the character, then lands on the head and pats it (a sine stroke with rising
  hearts); the expression changes to flustered (`> <`) on the pat's first beat and the arm-pose
  toggle switches at the same moment.
- **Toggles:** set them with `setParameter` every frame. A switch parameter changes in one frame;
  put the switch on a beat or under a flash.
- **Lip sync from the voice track:** run the viewer's mic analysis (level plus LPC formant vowel
  weights) on the decoded voice-only WAV, 0.06 s ahead of the audio, smoothed over 0.05 s; drive
  `lipSync()` and the vowel parameters, and snap low openings
  ([polish-playbook.md](polish-playbook.md) §2). Hold the vowels at 0 while the tongue is out.

## 5. Kinetic captions

- One caption per voice line, lines separated by `|` (the last line is the emphasised one).
- Place each caption at a seeded random spot that avoids the face box, the cursor, and other
  visible captions (up to 400 tries), horizontal or vertical. Vertical text: columns right to
  left, rotate `ー … 〜`, nudge `、。`.
- Reveal letter by letter over 70 % of the voiced span with a small pop, pulse on the beat, then
  fade out letter by letter. A hard coloured shadow and an ink outline keep text readable over
  the model.

## 6. Voice lines (Drama-3 via the `japanese-tts` skill)

- One sentence per request, several seeds per line, inline tags for the acting
  (`[からかうように]`, `[挑発するように]`, `[動揺して]`, and mid-line changes such as
  `[呆れたように]…まったくもう…[照れながら]しょうがないんだから。`).
- **Pick takes in three steps.** ASR alone passed a take whose last syllable was missing.
  1. **ASR coverage:** the share of the line's kana and kanji found in order in the transcript,
     after katakana → hiragana and dropping punctuation and small kana. Kanji versus kana lowers
     it (よわよわ heard as 弱弱), so read the transcript too.
  2. **Syllable runs:** split the take into runs of 10 ms frames above −50 dBFS (gaps of at least
     40 ms). ざーこ、ざーこ should give four runs (ざー, こ, ざー, こ); the rejected take had
     three, with no second こ.
  3. **Ending:** in the last run, the time from 6 dB to 30 dB under its peak. About 80 ms or more
     is a natural decay; 30 ms or less means a cut-off ending.
- Fix cut-off endings with more seeds, or by stretching the ending in the text
  (`ざーこ、ざーこぉ〜。` gave a clean take). Never splice syllables from different takes.
- Chops ("ざ・ざ・ざーこ♡"): take the first word as everything up to the first pause of at least
  0.3 s above −50 dBFS. A 90 ms pause cuts at the ~0.2 s gap before こ, and a −38 dBFS
  threshold counts the fading ー as silence and cuts there too.
- Drama-3-Japanese is under the Fish Audio Community License (non-commercial use); tell the user.

## 7. Music

- **A synthesized "original" track can miss the vibe** even at the right tempo and key; the user
  replaced it with the song's off-vocal instrumental that its composer distributes for fan works.
  Use a provided track only when the user states its terms; write them down.
- Convert to 44.1 kHz 16-bit. Confirm the beat grid: fold the spectral flux onto a 16th-note grid
  for offsets of −40…+40 ms and take the best score (it was 0–5 ms, so bar _n_ started at
  `n × 4 × 60 / bpm`).
- Map the sections with a per-bar table of level, below 120 Hz and above 6 kHz, plus the vocal
  MIDI if there is one (intro, verse, break/build where the bass drops out, chorus). Pick a window
  starting on a bar so the climax (the head pat) lands on the chorus downbeat and a chop fills the
  build's last bar. Fade in 50 ms, fade out 1.4 s, and finish the last line before the fade.
- Do not put a key syllable on a drop's first hit (the drums mask it): end the phrase just before.
- Duck the BGM about −6 dB under the voice (attack 30 ms, release 350 ms). Measure the voice over
  the BGM in the 300–4000 Hz band while talking: 12–13 dB was clear. Master to about −15 LUFS
  integrated with a −1 dBFS peak.
- ASR on the mixed track is not a usable check (it misheard lines the user had approved). Check
  the dry voice track with ASR and syllable runs, then ask the user to listen.
