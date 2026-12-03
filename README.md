# kyoten-skills

Reusable [Agent Skills](https://skills.sh) originally built for the
`claude-code-personal-workspace` / `kyoten` workspace — organized by category under `skills/`:

- `skills/dependencies/` — pnpm dependency and security maintenance (included in `kyoten` by default)
- `skills/translation/` — EN ↔ JA ↔ zh-TW trilingual translation (included in `kyoten` by default)
- `skills/creative/` — image cutout/recolouring, Unity/KiriKiri game image extraction, PSD flat-colour cleanup, image-to-Live2D rigging, and expressive Japanese TTS (opt-in)

## Install

### In kyoten (recommended)

The default set (dependencies + translation) is pinned in kyoten's `skills-lock.json` and installed
by `kyoten init` / `pnpm workspace:setup`. Add opt-in skills with
[`kyoten plugin`](https://github.com/shino369/kyoten/blob/main/docs/plugins.md); it records them in
the git-ignored `skills-lock.local.json`, links them for every harness, and keeps them across
`kyoten update`:

```bash
# from anywhere (the kyoten launcher)
kyoten plugin add --url shino369/kyoten-skills --skill transparent-background

# inside the kyoten workspace
pnpm plugin add --url shino369/kyoten-skills --skill game-image-extraction psd-flats-cleanup
pnpm plugin add --url shino369/kyoten-skills --skill live2d-from-image drama3ja

kyoten plugin list --skill                      # what is installed
kyoten plugin remove --skill drama3ja           # undoable: moved to tasks/.trash/ for 7 days
```

### Other workspaces (skills.sh)

Without kyoten, install with [skills.sh](https://skills.sh):

```bash
# Interactive picker (choose which skills to install)
npx skills add shino369/kyoten-skills

# Pick specific skills
npx skills add shino369/kyoten-skills --skill dependency-update security-update translation-expertise
npx skills add shino369/kyoten-skills --skill transparent-background --agent claude-code codex -y

# with pnpm
pnpm dlx skills add shino369/kyoten-skills --skill drama3ja --agent claude-code codex -y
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

### Creative (`skills/creative/`) — Opt-in

Not installed by default during `kyoten` initialization; install individually when needed.

| Skill                                                                       | Description                                                                                                                                                                                                                       | Runtime                                                                    |
| --------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------- |
| [`transparent-background`](skills/creative/transparent-background/SKILL.md) | Turn flat-background images into clean transparent PNGs, fix halos/specks, and recolour separate shapes.                                                                                                                          | `uv` (Python 3.12 + Pillow, NumPy, SciPy)                                  |
| [`game-image-extraction`](skills/creative/game-image-extraction/SKILL.md)   | Extract, convert, and verify images from Unity (`*_Data`/Addressables) and KiriKiri2/Z (`.xp3`/TLG/PSB-PIMG) games.                                                                                                               | `uv` (Python 3.12 + Pillow, optional `UnityPy`)                            |
| [`psd-flats-cleanup`](skills/creative/psd-flats-cleanup/SKILL.md)           | Clean up rough flats in a layered PSD so the paint follows the lineart; writes an editable PSD copy and a review PNG. By [staryume](https://github.com/staryume) ([Coloring Helper](https://github.com/staryume/ColoringHelper)). | `uv` (Python 3.12 + `psd-tools`, Pillow, NumPy, SciPy)                     |
| [`live2d-from-image`](skills/creative/live2d-from-image/SKILL.md)           | Turn illustrations or sprite parts into Live2D Cubism v5 models (`.moc3`, VTS, WebGL, GIF) via See-through + PSD2Live.                                                                                                            | `uv` (Python 3.12 + Pillow, NumPy, SciPy, `psd-tools`), PSD2Live, Node 24+ |
| [`drama3ja`](skills/creative/drama3ja/SKILL.md)                             | Expressive Japanese TTS with Aratako/Drama-3-Japanese on speech.cpp: cute anime voices, whispered ASMR, inline delivery tags, fixed voice files, streaming server. Model under the Fish Audio Community License.                  | `speech.cpp` (Metal / Vulkan / CPU), ~22 GB GGUF, optional `ffmpeg`        |

## Development & Verification

Bundled skill scripts maintain 100% test coverage:

```bash
pnpm install
pnpm check
```

## License

[MIT](LICENSE)
