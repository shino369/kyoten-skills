# kyoten-skills

Reusable [Agent Skills](https://skills.sh) and [`kyoten plugin`](https://github.com/shino369/kyoten/blob/main/docs/plugins.md)
hooks built for the [`kyoten`](https://github.com/shino369/kyoten) workspace — organized under
`skills/` and `hooks/`:

- `skills/dependencies/` — pnpm dependency and security maintenance (included in `kyoten` by default)
- `skills/translation/` — EN ↔ JA ↔ zh-TW trilingual translation (included in `kyoten` by default)
- `skills/engineering/` — design and test-first coding, code review and bug diagnosis, and primary-source research (included in `kyoten` by default)
- `skills/creative/` — image cutout/recolouring, Unity/KiriKiri game image extraction, PSD flat-colour cleanup, and local Japanese TTS (opt-in)
- `hooks/` — legacy opt-in lifecycle hook plugins (`kyoten-voice` is deprecated; use [`shino369/echan`](https://github.com/shino369/echan))

## Install

### In kyoten (recommended)

The default set (`dependencies`, `translation`, and `engineering`) is pinned in kyoten's
`skills-lock.json` and installed by `kyoten init` / `pnpm workspace:setup`. Add opt-in skills with
[`kyoten plugin`](https://github.com/shino369/kyoten/blob/main/docs/plugins.md); it records them in
the git-ignored `skills-lock.local.json`, links them for every harness, and keeps them across
`kyoten update`:

```bash
# from anywhere (the kyoten launcher)
kyoten plugin add --url shino369/kyoten-skills --skill transparent-background

# inside the kyoten workspace
pnpm plugin add --url shino369/kyoten-skills --skill game-image-extraction psd-flats-cleanup
pnpm plugin add --url shino369/kyoten-skills --skill japanese-tts

kyoten plugin list --skill                 # what is installed
kyoten plugin remove --skill japanese-tts  # undoable: moved to tasks/.trash/ for 7 days
```

### Other workspaces (skills.sh)

Without kyoten, install with [skills.sh](https://skills.sh):

```bash
# Interactive picker (choose which skills to install)
npx skills add shino369/kyoten-skills

# Pick specific skills
npx skills add shino369/kyoten-skills --skill dependency-update security-update translation-expertise
npx skills add shino369/kyoten-skills --skill design-principles code-review grounded-research
npx skills add shino369/kyoten-skills --skill transparent-background --agent claude-code codex -y

# with pnpm
pnpm dlx skills add shino369/kyoten-skills --skill japanese-tts --agent claude-code codex -y
```

## Standalone Companion Repositories

Several skills and hooks that started in `kyoten-skills` now live in dedicated repositories with
bundled scripts, tests, and live demos:

| Repository                                                                    | Status                                        | What it provides                                                                                                                                                                                                                     | Install                                                                                                                                 |
| ----------------------------------------------------------------------------- | --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------- |
| [`shino369/japanese-tts-asmr`](https://github.com/shino369/japanese-tts-asmr) | Standalone toolkit (`japanese-tts` kept here) | Full Japanese TTS & whispered ASMR skill, **4 zero-dependency Node.js CLI tools** (`audit-take`, `batch-tts`, `assemble-asmr`, `make-voice`), examples, and a [23-second voice demo](https://shino369.github.io/japanese-tts-asmr/). | `npx skills add shino369/japanese-tts-asmr` (or `pnpm plugin add --url shino369/japanese-tts-asmr --skill japanese-tts-asmr` in kyoten) |
| [`shino369/live2d-from-image`](https://github.com/shino369/live2d-from-image) | Moved out of `kyoten-skills`                  | Turns illustrations, separated PNGs, or a PSD into Live2D Cubism v5 models, VTube Studio packages, and a WebGL viewer ([live demo](https://shino369.github.io/live2d-from-image/)).                                                  | `pnpm plugin add --url shino369/live2d-from-image --skill live2d-from-image` (or `pnpm dlx skills add shino369/live2d-from-image`)      |
| [`shino369/echan`](https://github.com/shino369/echan)                         | Replaces deprecated `hooks/kyoten-voice`      | Local Japanese speech replies, a transparent always-on-top Live2D desktop avatar with lip sync and reactions, plus the `echan` and `asmr` skills.                                                                                    | `pnpm plugin add --url shino369/echan --hook echan --skill echan asmr`                                                                  |

> **Migrating from an old `live2d-from-image` install:** Save any local edits first. In kyoten, run
> `pnpm plugin remove --skill live2d-from-image` before adding `shino369/live2d-from-image`, then
> check that `skills-lock.local.json` points to `shino369/live2d-from-image`.

## Available Skills

### Dependencies (`skills/dependencies/`) — Default in `kyoten`

| Skill                                                                 | Description                                                                                                    | Runtime                         |
| --------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- | ------------------------------- |
| [`dependency-update`](skills/dependencies/dependency-update/SKILL.md) | Dependabot-style pnpm maintenance: catalog/`package.json` bumps, Node/pnpm upgrades, Dependabot PR review.     | Node 24+, `pnpm`, optional `gh` |
| [`security-update`](skills/dependencies/security-update/SKILL.md)     | Patch vulnerable npm/pnpm packages via `pnpm audit`, release-age verification, parent upgrades, and overrides. | Node 24+, `pnpm`                |

### Translation (`skills/translation/`) — Default in `kyoten`

| Skill                                                                        | Description                                                                                            | Runtime |
| ---------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ | ------- |
| [`translation-expertise`](skills/translation/translation-expertise/SKILL.md) | House styles, 1:1 structural parity, and JA/zh-TW terminology trap guards for EN/JA/zh-TW translation. | None    |

### Engineering (`skills/engineering/`) — Default in `kyoten`

Agents load these on their own when the task fits. Each defers to the repository's own rules
(`AGENTS.md`, `CONTRIBUTING.md`) where they differ.

| Skill                                                                | Description                                                                                                                                                            | Runtime |
| -------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- |
| [`design-principles`](skills/engineering/design-principles/SKILL.md) | Shape types, data, and boundaries before code; one owner per piece of state; subtract before adding; test-first with tests that check behavior.                        | None    |
| [`code-review`](skills/engineering/code-review/SKILL.md)             | Two-axis review (spec and standards) with a failure scenario and a fix for every finding, plus a reproduce-first loop for diagnosing bugs, flaky tests, and slowdowns. | `git`   |
| [`grounded-research`](skills/engineering/grounded-research/SKILL.md) | Primary-source research sized from one lookup to parallel subagents; writes a cited answer with an Unresolved list.                                                    | None    |

Written for kyoten from ideas in [pstack](https://github.com/cursor/plugins/tree/main/pstack) (MIT,
Lauren Tan), [mattpocock/skills](https://github.com/mattpocock/skills) (MIT, Matt Pocock), and
[google-gemini/demolab](https://github.com/google-gemini/demolab) `deep-research` (Apache-2.0).

### Creative (`skills/creative/`) — Opt-in

Not installed by default during `kyoten` initialization; install individually when needed.

| Skill                                                                       | Description                                                                                                                                                                                                                                                                                                                                                                        | Runtime                                                                                                        |
| --------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| [`transparent-background`](skills/creative/transparent-background/SKILL.md) | Turn flat-background images into clean transparent PNGs, fix halos/specks, and recolour separate shapes.                                                                                                                                                                                                                                                                           | `uv` >= 0.9.17 (Python 3.12 + Pillow, NumPy, SciPy)                                                            |
| [`game-image-extraction`](skills/creative/game-image-extraction/SKILL.md)   | Extract, convert, and verify images from Unity (`*_Data`/Addressables) and KiriKiri2/Z (`.xp3`/TLG/PSB-PIMG) games, with a strict metadata-only verification mode.                                                                                                                                                                                                                 | `uv` >= 0.9.17 (Python 3.12 + Pillow, optional `UnityPy`)                                                      |
| [`psd-flats-cleanup`](skills/creative/psd-flats-cleanup/SKILL.md)           | Clean up rough flats in a layered PSD so the paint follows the lineart; writes an editable PSD copy and a review PNG. By [staryume](https://github.com/staryume) ([Coloring Helper](https://github.com/staryume/ColoringHelper)).                                                                                                                                                  | `uv` >= 0.9.17 (Python 3.12 + `psd-tools`, Pillow, NumPy, SciPy)                                               |
| [`japanese-tts`](skills/creative/japanese-tts/SKILL.md)                     | Local Japanese speech and whispered ASMR with Drama-3-Japanese or Irodori-TTS v5 (RF, MF, PDD4, PDD2) and v4.1: `<soft>`/`<whisper>` separation, wet lip-sound & hypnotic pacing, 60 s continuation, `haas-ja-v1.5` QA, and benchmarks. For the standalone edition with CLI scripts and a demo, see [`shino369/japanese-tts-asmr`](https://github.com/shino369/japanese-tts-asmr). | `speech.cpp` (`0.20.0+` recommended) or `irodori-cpu` (Linux x86-64/arm64 or Apple silicon), optional `ffmpeg` |

## Available Hooks (`hooks/`) — Deprecated

> [!NOTE]
> `kyoten-voice` is **deprecated** and superseded by [`shino369/echan`](https://github.com/shino369/echan),
> which provides local Japanese speech replies, a transparent Live2D desktop avatar, and the `echan`
> and `asmr` skills. Prefer `pnpm plugin add --url shino369/echan --hook echan --skill echan asmr`
> for new installs.

Legacy install: `kyoten plugin add --url shino369/kyoten-skills --hook kyoten-voice`:

| Hook                                           | Description                                                                                                                                                                                                                                                                                                                                                                             | Runtime                                                                                                                   |
| ---------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------- |
| [`kyoten-voice`](hooks/kyoten-voice/README.md) | _(Deprecated)_ Stop-hook plugin that speaks the agent's final Japanese reply aloud with Drama-3-Japanese or Irodori-TTS (v4.1 / v5), built-in `echan` / `echan-calm` voices, custom sample import (`voice.js import`), automatic emotion tagging, `qwen3-asr-0.6b` / `cohere-transcribe-2.0` take verification, long-reply summaries, optional progress notes, and `"jev": false` mode. | `speech.cpp` (Metal / Vulkan), Drama-3-Japanese `Q4_K` (~22 GB) or Irodori-TTS (~1.1–3.9 GB), `ffmpeg`/`ffplay`, Node 24+ |

## Development & Verification

Requires **Node.js 24+**, **pnpm 12.14.0+** (`corepack enable`), and **`uv` >= 0.9.17** for the
Python skill test suites. Bundled Node.js and Python skill scripts maintain 100% test coverage:

```bash
pnpm install
pnpm check   # prettier --check + vitest run --coverage + pytest (100% branch coverage)
```

## License

[MIT](LICENSE)
