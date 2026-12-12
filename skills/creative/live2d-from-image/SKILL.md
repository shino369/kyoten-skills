---
name: live2d-from-image
description: Turn a single character illustration, multi-part character sprites (such as Unity/KiriKiri extracted parts), or a Nano Banana 3 (Gemini, Google Flow, Antigravity) parts set into a rigged Live2D Cubism v5 model (.moc3, VTube Studio package, WebGL viewer, GIF, and optional 60fps showcase video) using local See-through part decomposition or NB3 parts, registration and native-pixel re-projection, and PSD2Live headless MCP. Use whenever the user asks to turn an image, illustration, portrait, character sprites, or Nano Banana parts into Live2D, .moc3, VTube Studio, PSD2Live, See-through rig, fix Live2D blink/mouth/headdress 3D parallax, polish an auto-rigged model through review rounds (layered mouth, shut mouth shapes, tongue out, eyelids, body follow, expression cross-fade ghosts), upgrade a Live2D WebGL viewer with independent prop toggles or parameter sliders, or render a deterministic Live2D showcase video.
---

# Image to Live2D (See-through + PSD2Live Headless MCP)

Convert a character illustration, a multi-part sprite set, or a Nano Banana 3 (NB3) parts set into a clean, repeatable Live2D Cubism v5 model (`.moc3`, VTube Studio, WebGL viewer, GIF). Hidden areas come from See-through's local completion or from NB3's drawing; the source's own pixels are re-projected wherever a part is visible.

Two cross-platform CLI scripts handle the deterministic parts of the pipeline:

- `scripts/live2d_pipeline.py` — coordinate mapping, native-pixel re-projection, bilateral eye/brow splitting (front and three-quarter views), single-image Case 2B native-resolution alpha-residual recovery, cross-platform PSD2Live headless MCP rigging & multi-target export, independent-toggle WebGL viewer patching, export-loss auditing, and `.moc3` / `.model3.json` / `.physics3.json` validation. Run via `uv` (no global installs).
- `scripts/verify_web.mjs` — local static server + headless Playwright WebGL smoke test checking expressions, independent prop toggles, gaze tracking, optional screenshot capture, and zero console/page errors.

## Prerequisites

1. **`uv` (Python 3.12 runtime)** — runs `scripts/live2d_pipeline.py` with isolated ephemeral packages (`pillow`, `numpy`, `scipy`, `psd-tools`).
2. **See-through** ([shitagaki-lab/see-through](https://github.com/shitagaki-lab/see-through)) — local layer decomposition into up to 23 semantic PSD layers:
   - Requires a CUDA GPU (~12–16 GB VRAM in bf16; `--group_offload` for 12 GB; `inference_psd_quantized.py` with `bitsandbytes` for 8 GB).
   - Auto-downloads HuggingFace weights on first run: `layerdifforg/seethroughv0.0.2_layerdiff3d`, `24yearsold/seethroughv0.0.1_marigold`, and `24yearsold/l2d_sam_iter2`.
   - Main CLI command (run from the See-through repo root):
     `python inference/scripts/inference_psd.py --srcp <input.png> --save_to_psd`
   - **macOS / Apple Silicon note:** Upstream See-through hard-codes CUDA. It can run on Apple Silicon via MPS after replacing the hard-coded `device='cuda'` (and optionally `torch.bfloat16`) in `common/utils/inference_utils.py` with a configurable device and setting `PYTORCH_ENABLE_MPS_FALLBACK=1`, but it is slow and memory-heavy (one 1280px run on an M4 Pro 48 GB: ~42 min, ~46 GB peak memory) and its layer quality has not been compared with CUDA output. Prefer a CUDA machine (local or cloud GPU) or the official HuggingFace Space / ModelScope demo (ask the user before uploading artwork).
3. **PSD2Live 3.8.4+** ([tsunehimatoi/psd2live releases](https://github.com/tsunehimatoi/psd2live/releases)) — headless MCP rigging & export:
   - Pass `--p2l-dir <path>` or set `PSD2LIVE_DIR`:
     - **Windows portable:** `<dir>` containing `app/`, `runtime/bin/java.exe`, and `mcp_proxy.py`
     - **macOS app bundle:** `/Applications/PSD2Live.app` (or `PSD2Live.app/Contents`, auto-probes `Contents/app/resources/mcp_proxy.py` and `Contents/runtime/Contents/Home/bin/java`)
     - **Linux portable:** `<dir>` containing `app/`, `runtime/bin/java`, and `mcp_proxy.py` (or `tools/mcp_proxy.py`)
4. **Node.js 24+ & Playwright** (for `scripts/verify_web.mjs`):
   - Install once in the calling workspace: `pnpm add -D playwright && pnpm exec playwright install chromium` (or pass `--channel chrome` to reuse an installed Chrome binary).

## Shell Helpers

Run `scripts/live2d_pipeline.py` through `uv` (no global installs) with the pinned versions below. Define the `l2d` helper in each shell command that uses it. Set `L2D_PY` to the absolute path of `scripts/live2d_pipeline.py` inside the folder that holds this SKILL.md (Claude Code shows it as the skill's base directory; a project install is `<workspace>/.agents/skills/live2d-from-image/`). Never derive it from the current directory: a repository you are inside could hold its own copy.

**Run `l2d` from the workspace root or another folder you trust, never from inside a folder of received artwork or extracted game files.** uv reads `pyproject.toml`, `uv.toml`, and `.venv` from the current folder and its parents, so an untrusted folder could change what gets installed and run. `--no-project --no-config` keeps the first two out; the folder rule covers the rest. Pass input and output files as absolute paths or paths relative to that folder.

PowerShell (`cmd.exe` has no functions, so use PowerShell or Git Bash):

```powershell
$L2D_PY = 'C:\absolute\path\to\live2d-from-image\scripts\live2d_pipeline.py'
function l2d { uv run --no-project --no-config --no-build --exclude-newer P7D --python 3.12 --with pillow==13.0.0 --with numpy==2.5.5 --with scipy==1.18.1 --with psd-tools==1.27.0 --with attrs==26.1.0 python -I $L2D_PY @args }
```

bash / zsh / Git Bash:

```bash
L2D_PY="/absolute/path/to/live2d-from-image/scripts/live2d_pipeline.py"
l2d() { uv run --no-project --no-config --no-build --exclude-newer P7D --python 3.12 --with pillow==13.0.0 --with numpy==2.5.5 --with scipy==1.18.1 --with psd-tools==1.27.0 --with attrs==26.1.0 python -I "$L2D_PY" "$@"; }
```

`--no-build` installs wheels only (all five packages have them for Python 3.12 on macOS, Linux, and Windows). `--exclude-newer P7D` makes uv ignore files uploaded in the last 7 days, so a file added later to a pinned release is not picked up; it needs uv 0.9.17 or later (`uv --version`). `--no-config` also skips your own uv settings, such as a private index. In PowerShell, quote comma-separated flags (`--rect '0,0,100,100'`, `--face-rect '200,40,700,600'`); bare commas are parsed as arrays and split into separate arguments.

## Choose the Right Mode

Inspect hidden PSD groups, existing variants and older clean parts before decomposing anything.
For layered extraction, face matrices, depth maps or missing surfaces, start with the
[Nano Banana workflow](references/nano-banana-workflow.md). Prefer it for difficult overlaps
when external processing is authorized. Use See-through for local decomposition. Either route
can deliver the same registered layout. The See-through setup applies only to that route.

For local preparation or an existing rig, choose the matching path.

| Input available                                                   | Mode                       | Pipeline                                                                                                                               |
| ----------------------------------------------------------------- | -------------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Single flat-background or transparent illustration                | **Case 2B (Single-Image)** | Cut out background (`transparent-background` skill) → See-through 1280px → `l2d recover-single` → `l2d run-p2l` → `verify_web.mjs`     |
| Multi-part character sprites (body, head, expression eyes, arms)  | **Case 1B v2 (Hybrid)**    | 2-pass See-through (armless body + 1280px head crop) → character builder script importing `live2d_pipeline` → `l2d run-p2l` → WebGL QA |
| Existing `.psd2live` or `layout.json` needing rig/QA/video polish | **Post-Rig / QA / Video**  | Edit `post_rig.json` / `expressions.json` → `l2d run-p2l` → `verify_web.mjs` → deterministic showcase renderer                         |

Read only the references relevant to the current stage:

- For visual examples, open the [six-layer split](assets/examples/layers.webp),
  [3 × 3 face matrix](assets/examples/face-matrix.webp), [eye study](assets/examples/eyes.webp),
  [depth estimate](assets/examples/depth.webp), [hair views](assets/examples/hair-profile.webp),
  [hidden hair repair](assets/examples/hair-repair.webp) or [ponytail motion](assets/examples/hair-motion.webp).
  These illustrate what to inspect. Use the current character's own artwork for generation.
- Map a request in English or Japanese to the right rig operation with [16 Live2D terms and production checks](references/rigging-checks.md). Use this before splitting parts or adding axes.
- For drifting eyes, hair that stalls or detaches, mouth transitions, moving seams and live parameter readouts, use [pose and motion diagnostics](references/motion-diagnostics.md).
- Rig architecture, Case 1B sprite placement/alignment, eye tagging, 3-layer headwear & clipped cast shadows, blink-driven eye physics, XY multi-chain hair physics, and character case-study appendix: [references/rig-patterns.md](references/rig-patterns.md)
- PSD2Live headless MCP setup (Windows/macOS/Linux), `layout.json` v1 & `post_rig.json` schemas with complete JSON examples, tag vocabulary link, strict ordering invariants, and export-loss / token-redaction rules: [references/psd2live-mcp.md](references/psd2live-mcp.md)
- Upgraded independent-toggle `export_web` viewer, automated Playwright WebGL QA, and deterministic 60fps 120Hz-substep C2-spring video rendering with BGM muxing: [references/web-qa-and-video.md](references/web-qa-and-video.md)
- Polishing a built model (quality bar, fix-the-generator rounds, layered high-density mouth, shut mouth shapes as a flip book with stepped cross-fades, tongue-out clipping mask, rigid eyelid tilts, body follow, cut clean-up, in-build pixel assertions, symptom → cause → fix table): [references/polish-playbook.md](references/polish-playbook.md)

## Workflow

### Step 1: Prepare Inputs & Decompose with See-through

1. Write all intermediate files and exports into the active task folder (e.g., `tasks/<task>/tmp/`), never into the repository root or source asset folders.
2. **Single-image input (Case 2B):**
   - If the illustration has a solid/flat background, remove it cleanly first (e.g., `transparent-background` skill's `imgalpha.py`) so alpha edges are halo-free.
   - Run local See-through at 1280px to produce a layered `.psd`.
   - Run `recover-single` to map See-through's 1280² layers back to the source image's **full native resolution**, re-project sharp native pixels onto visible areas, and recover parts See-through commonly drops (dark hats/headwear in the top band, shoes in the bottom band):

     ```bash
     l2d recover-single "<char_rgba.png>" "<seethrough.psd>" -o "<work_dir>" --name "<model_name>"
     ```

3. **Multi-part character input (Case 1B v2 Hybrid):**
   - Run See-through **twice** instead of once on the full body: once on the armless body (for back hair, neck, topwear, legwear, footwear) and once on a tight **head crop at full 1280px** so eyes, brows, nose, face, and front hair receive maximum resolution.
   - Because `python -I` (isolated mode) ignores `PYTHONPATH` and the current directory, add the skill's `scripts/` directory explicitly via `sys.path.insert(0, ...)` at the top of your per-character builder script:

     ```python
     import sys
     from pathlib import Path

     SCRIPTS_DIR = Path("<repo_root>/.agents/skills/live2d-from-image/scripts").resolve()
     sys.path.insert(0, str(SCRIPTS_DIR))

     from live2d_pipeline import (
         map_bbox,
         paste_onto_canvas,
         reproject_visible_pixels,
         split_eyes_and_brows,
         unpad_params,
     )
     ```

   - Follow [references/rig-patterns.md](references/rig-patterns.md) for sprite scale/placement calibration, variant alignment, whole-eye tagging pitfalls, Method A mouth, headwear parallax, and prop toggles, and refer to [PSD2Live semantic tags](https://github.com/tsunehimatoi/psd2live/blob/main/docs/en/spec/PSD_LAYER_SPEC.md#semantic-tags) when assigning `"tags"` in `layout.json`.

### Step 2: Rig, Post-Process & Export via Headless PSD2Live MCP

Run the deterministic headless pipeline from `layout.json` (or `--psd`):

```bash
l2d run-p2l \
  --layout "<work_dir>/layout.json" \
  --out "<out_dir>" \
  --name "<model_name>" \
  --p2l-dir "<path/to/psd2live>" \
  --post-rig "<work_dir>/post_rig.json" \
  --expressions "<work_dir>/expressions.json" \
  --extra-poses "<work_dir>/extra_poses.json" \
  --sabun-poses "<work_dir>/sabun_poses.json"
```

This picks a free ephemeral port by default (`--port 0`), starts PSD2Live MCP locally with a random per-run bearer token (authenticated JSON-RPC readiness probe + automatic token redaction from `_mcp_*.log`), imports the layout, generates the `modern-standard` rig, applies `post_rig.json` in PSD2Live's strict dependency order, appends `--extra-poses` onto the 6 default face poses (chunking at 9 per sheet), renders `poses_full.png` / `poses_face*.png` / `poses_sabun*.png` (removing sheets left by an earlier run), saves `<name>.psd2live`, exports `moc3`, `vtube-studio`, `web`, and `gif`, upgrades `export_web/index.html` when `web_ui` is configured, summarizes compiler `losses`, and strictly validates both `export_moc3` and `export_vtube-studio`.

> **Note on export losses:** `run-p2l` exits non-zero if any export target fails, if `.moc3` / `.model3.json` / `.vtube.json` validation fails, or if PSD2Live reports `handling: "dropped"` compiler losses (such as PSD2Live 3.8.4's known 64-byte `IdTruncated` modifier ID warnings). Inspect `export_report.json` (`export_losses` and `physics_unmatched_outputs`); pass `--allow-export-losses` only when you have reviewed and explicitly accept known upstream losses.

To validate an existing `.moc3` folder standalone:

```bash
l2d validate-moc3 "<out_dir>/export_moc3" --json
```

### Step 3: Visual & Live WebGL QA Loop

First save a reference pose with its evaluated parameters. Compare the same pose, intermediate
frames and motion in the new export. The [measurement guide](references/motion-diagnostics.md)
shows how to distinguish art, geometry, physics and export problems.

1. Inspect `export_report.json` (`moc3_validation.ok == true`, `vts_validation.ok == true`, zero unexpected `export_losses.total_dropped`, check `warnings` such as `physics_unmatched_outputs`) and review `poses_full.png`, `poses_face*.png`, and `poses_sabun*.png` for:
   - Eye blink alignment & closed-eye immunity on smile/gloom expressions
   - Live eye gaze on open-eye expressions
   - Unified mouth shape at rest (`MouthOpenY=0`) and open (`MouthOpenY=1`) with zero double lines
   - Headwear/headdress 3D perspective wrap without backwards stretch or floating parallax
   - Clean silhouettes when accessories are toggled OFF and correct foreground draw order for props
2. Run headless WebGL verification against `export_web`:

   ```bash
   node "<path/to/verify_web.mjs>" \
     --dir "<out_dir>/export_web" \
     --expression "exp_cry" \
     --toggle "Headdress OFF" \
     --screenshot "<out_dir>/verify_web_live.png" \
     --json
   ```

3. Check transitions frame by frame, not only static poses: expression switches (the runtimes cross-fade for 0.5 s), the first 0–0.16 of `ParamMouthOpenY`, and blinks. A shape at half opacity over another reads as a ghost.
4. Iterate on `post_rig.json` or the part builder script until both pose sheets and live WebGL pass with zero console errors. Turn each fixed defect into a pixel assertion inside the build ([references/polish-playbook.md](references/polish-playbook.md) §8).

### Step 4: Optional Showcase Video & Packaging

If the user wants a showcase or 3:4 portrait demo video, follow [references/web-qa-and-video.md](references/web-qa-and-video.md) to drive `P2LPlayer` deterministically in Playwright at 60fps (with 120Hz internal physics sub-stepping and C2 critically-damped springs) and encode via `imageio-ffmpeg`.

Before delivering or publishing third-party `.moc3` exports, remind the user to verify artwork rights and Live2D Cubism / VTube Studio licence terms for their intended use.

### Step 5: Review Rounds

When the user reviews the model and asks for changes, follow [references/polish-playbook.md](references/polish-playbook.md): reproduce each requested change as an image, fix the generator (recipe script and build hook, never the exports), add an assertion to the build, rebuild into a new version folder, and report with before|after sheets.

## Tests

When developing inside the skill repository, run both suites at 100% branch coverage:

```bash
pnpm test:coverage
pnpm test:python:live2d
```
