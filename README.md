# kyoten-skills

Reusable [Agent Skills](https://skills.sh) and [`kyoten plugin`](https://github.com/shino369/kyoten/blob/main/docs/plugins.md)
hooks originally built for the `claude-code-personal-workspace` / `kyoten` workspace — organized
under `skills/` and `hooks/`:

- `skills/dependencies/` — pnpm dependency and security maintenance (included in `kyoten` by default)
- `skills/translation/` — EN ↔ JA ↔ zh-TW trilingual translation (included in `kyoten` by default)
- `skills/engineering/` — design and test-first coding, code review and bug diagnosis, and primary-source research (included in `kyoten` by default)
- `skills/creative/` — image cutout/recolouring, Unity/KiriKiri game image extraction, PSD flat-colour cleanup, image-to-Live2D rigging, and local Japanese TTS (opt-in)
- `hooks/` — opt-in lifecycle hook plugins for `kyoten plugin` (e.g. `kyoten-voice` Japanese speech Stop hook)

## Install

### In kyoten (recommended)

The default set (dependencies, translation, and engineering) is pinned in kyoten's `skills-lock.json` and installed
by `kyoten init` / `pnpm workspace:setup`. Add opt-in skills with
[`kyoten plugin`](https://github.com/shino369/kyoten/blob/main/docs/plugins.md); it records them in
the git-ignored `skills-lock.local.json`, links them for every harness, and keeps them across
`kyoten update`:

```bash
# from anywhere (the kyoten launcher)
kyoten plugin add --url shino369/kyoten-skills --skill transparent-background

# inside the kyoten workspace
pnpm plugin add --url shino369/kyoten-skills --skill game-image-extraction psd-flats-cleanup
pnpm plugin add --url shino369/kyoten-skills --skill live2d-from-image japanese-tts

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
(AGENTS.md, CONTRIBUTING.md) where they differ.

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

| Skill                                                                       | Description                                                                                                                                                                                                                                                                                                                                                                               | Runtime                                                                                                      |
| --------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| [`transparent-background`](skills/creative/transparent-background/SKILL.md) | Turn flat-background images into clean transparent PNGs, fix halos/specks, and recolour separate shapes.                                                                                                                                                                                                                                                                                  | `uv` (Python 3.12 + Pillow, NumPy, SciPy)                                                                    |
| [`game-image-extraction`](skills/creative/game-image-extraction/SKILL.md)   | Extract, convert, and verify images from Unity (`*_Data`/Addressables) and KiriKiri2/Z (`.xp3`/TLG/PSB-PIMG) games.                                                                                                                                                                                                                                                                       | `uv` (Python 3.12 + Pillow, optional `UnityPy`)                                                              |
| [`psd-flats-cleanup`](skills/creative/psd-flats-cleanup/SKILL.md)           | Clean up rough flats in a layered PSD so the paint follows the lineart; writes an editable PSD copy and a review PNG. By [staryume](https://github.com/staryume) ([Coloring Helper](https://github.com/staryume/ColoringHelper)).                                                                                                                                                         | `uv` (Python 3.12 + `psd-tools`, Pillow, NumPy, SciPy)                                                       |
| [`live2d-from-image`](skills/creative/live2d-from-image/SKILL.md)           | Turn illustrations or sprite parts into Live2D Cubism v5 models (`.moc3`, VTS, WebGL, GIF) via See-through + PSD2Live; polish them through review rounds.                                                                                                                                                                                                                                 | `uv` (Python 3.12 + Pillow, NumPy, SciPy, `psd-tools`), PSD2Live, Node 24+                                   |
| [`japanese-tts`](skills/creative/japanese-tts/SKILL.md)                     | Local Japanese TTS on `speech.cpp` and `irodori-cpu` (fast CPU-only Linux / Muse runtime) with Drama-3-Japanese (most expressive: anime voices, whispered ASMR) or Irodori-TTS v5 / v5-MF / v4.1 (fast, small, MIT): benchmarks, voice/style captions, Drama tags, v5 English tags & `<whisper>` / 60 s continuation, v4.1 emoji, shared `.voice.gguf` files, server & worker JSON Lines. | `speech.cpp` (Metal / Vulkan / CPU) or `irodori-cpu` (Linux x64 CPU), 1.7–22 GB of models, optional `ffmpeg` |

## Available Hooks (`hooks/`) — Opt-in

Install with `kyoten plugin add --url shino369/kyoten-skills --hook <name>`:

| Hook                                           | Description                                                                                                                                                                                                                                                                                                                                                                                                                                        | Runtime                                                                                      |
| ---------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------- |
| [`kyoten-voice`](hooks/kyoten-voice/README.md) | Stop-hook plugin that speaks the agent's final Japanese reply aloud with Drama-3-Japanese, custom sample-voice import (`voice.js import`), automatic emotion tagging (TypeSafe Jev / agent / `agy` / local / rules), ASR take verification, long-reply summaries, optional progress notes, and a `"jev": false` mode that rewrites every line with Haiku / Luna / Hydrogen. Manage it with `kyoten plugin run kyoten-voice on\|off\|status\|test`. | `speech.cpp` (Metal / Vulkan), Drama-3-Japanese `Q4_K` (~22 GB), `ffmpeg`/`ffplay`, Node 24+ |

## Development & Verification

Bundled skill scripts maintain 100% test coverage:

```bash
pnpm install
pnpm check
```

## License

[MIT](LICENSE)
