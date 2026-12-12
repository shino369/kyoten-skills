# Polishing a Built Model: Mouth, Eyes, Body, Review Rounds

Refine a PSD2Live model after its first build. Values are starting points; measure them on your
model.

## 0. Quality Bar

- **Crisp mouth up close.** Never scale one mouth sprite by a parameter; redraw the mouth at 4
  texels per canvas pixel (§2).
- **Clean transitions, not only clean poses.** Check every frame of expression cross-fades (0.5 s
  in VTube Studio and the web runtime), the first 0–0.16 of `ParamMouthOpenY`, and blinks. A shape
  at half opacity over another shape reads as a ghost or a double line (§3, §8).
- **Straight lines stay straight.** A tilted lid must not wave (§5).
- **The body follows the head** (§6).
- **Clean cut edges:** no fill outside an outline, no hard one-pixel rims (§7).
- **Toggles do what they say.** Tongue out shows no mouth at any vowel, lip press, or head angle
  (§4).

## 1. Work in Rounds

1. Reproduce each requested change as an image first: a pose sheet, a sweep sheet
   (`ParamMouthOpenY` 0 → 1 at several `ParamMouthForm` values), or frame captures of the live
   viewer.
2. Fix the generator, never the output. Keep a recipe script that derives the work folder
   (`layout.json`, `post_rig.json`, `expressions.json`, pose files, parts) from the previous base,
   and a build hook for edits that need the live MCP session. Never hand-edit `export_*` or the
   `.psd2live` file.
3. Add an assertion to the build for each fix (§8), so a regression fails the build.
4. Build each round into a new version folder (`v9`, `v10`, …). Compare export losses with the
   previous build (they must not grow), run `verify_web.mjs`, and report with before|after sheets.
5. Release the accepted build as `<name>_v1.0/` and zip it without `_mcp_*.log` and scratch files.

## 2. Layered High-Density Mouth

Replace Method A's single `["mouth", "open"]` sprite ([rig-patterns.md](rig-patterns.md) §4) with
parts redrawn from the artist's mouth at 4 texels per canvas pixel (draw supersampled, then
box-filter down). Back to front:

| Layer id          | Tags                     | Content                                                          |
| ----------------- | ------------------------ | ---------------------------------------------------------------- |
| `mouth_closed`    | `["mouth", "closed"]`    | one stroke corner to corner with a slight sag                    |
| `mouth_cavity`    | `["mouth", "open"]`      | fill inside the stroke centreline, grown to tuck under the lines |
| `mouth_tongue`    | `["tongue"]`             | mound on the cavity floor, clipped inside the cavity             |
| `mouth_fang`      | `["teeth", "upper"]`     | tooth hanging from the upper line, top tucked under it           |
| `mouth_lowerline` | `["mouth", "lowerline"]` | lower lip line                                                   |
| `mouth_upperline` | `["mouth", "upperline"]` | upper lip line                                                   |

- Trace the artist's stroke centreline, stroke width (minus the anti-aliased fringe), and
  colours. Make both arcs share exact corner points.
- Remove any `ParamMouthOpenY` scale axis left on the old sprite: `mouth/fitted` drives the parts
  (Form × OpenY × vowels A/I/U/E/O).
- **Narrow the shut and half-open mouth** with `rig_deform` scale residuals on every mouth mesh,
  only at `ParamMouthOpenY` keys the fitted mouth already has, repeated at every
  (`ParamMouthForm`, `ParamMouthPressLipOpen`) key. Schedule (OpenY, scale x, scale y):
  `(0, 0.5, 0.9)`, `(0.05, 0.52, 0.9)`, `(0.25, 0.66, 0.95)`, `(0.5, 0.84, 1.0)`. Pivots are in the
  parent warp's (`口デフォーマ`) normalised space: map the canvas mouth centre through one mesh's
  canvas bounds and its `mesh_get_topology` bounds.
- **Give each expression a mouth path** (exp3 entries; lip sync adds the opening on top):

  | Expression  | Entries                                                        | Path         |
  | ----------- | -------------------------------------------------------------- | ------------ |
  | default     | none                                                           | — → o → ᗜ    |
  | smile, smug | `MouthForm 1` OVERWRITE                                        | ‿ → ᗜ        |
  | surprised   | `U 1`, other vowels `0`, `MouthRestO 1` (OVERWRITE)            | o → U → ᗜ    |
  | flustered   | `MouthForm -0.15`, `O 0.45` OVERWRITE; `MouthOpenY 0.3` ADD    | o → ᗜ        |
  | angry       | `MouthForm -0.55`, `MouthShrug 0.35`, `MouthCaret 1` OVERWRITE | ^ → ロ       |
  | sad         | `MouthForm -0.35`, `MouthPuckerWiden -0.25` OVERWRITE          | へ → small o |

  An OVERWRITE vowel gives the whole path its shape; hold the other vowels at 0 so lip-sync vowels
  cannot override it. An ADD opening makes the mouth rest slightly open.

- **VTube Studio vowels:** add `VoiceA`…`VoiceO` → `ParamA`…`ParamO` to `*.vtube.json` so
  advanced lip sync uses the fitted vowel shapes.
- **Snap low openings in players you control.** The fitted mouth cross-fades its closed line into
  the open lips over `ParamMouthOpenY` 0–0.05, and a smoothed lip-sync level lingers there, showing
  a faint double line. Use `open < 0.025 ? 0 : Math.max(open, 0.05)`, except for expressions with a
  shut shape (§3).

## 3. Shut Shapes ("o", "^")

When a round rest and the speaking mouth share a contour, try
[one continuously deforming rim](rigging-checks.md#choose-one-mouth-path-for-each-expression)
first. It keeps a skin-coloured notch transparent when blush changes. The following
stepped approach suits distinct drawings that cannot share a clean deformation.

1. **Draw the shape on a soft patch of the face's own skin**, copied from the face texture at the
   same density. The patch's opaque core covers the fitted mouth in every path it is used with;
   its soft edge stays clear of the chin line.
2. **Give each shape a parameter** (`ParamMouthRestO`, `ParamMouthCaret`), created in Phase A
   `author_axes` with a no-op translate at value 1 on each sprite. The expression sets it to 1.
3. **Open with a flip book, never a cross-fade.** A 50 % shape over a 50 % mouth is a double
   outline. Make N in-between frames from the drawing to a **pixel trace of the fitted mouth**
   (the fitted mouth rendered alone at `ParamMouthOpenY 0.14`, 4 texels/px): blend the two shapes'
   signed distance fields, fill with the cavity colour, and draw the line as a constant-width band.
   Switch frames at the midpoints between stops spread over 0–0.12, turning the next frame on
   0.002 before the current one turns off, so one opaque frame always shows. Fade the patch out
   under the trace (0.12 → 0.14), then the trace over the identical real mouth (0.14 → 0.16).
   Re-render the trace whenever the fitted mouth rig changes.
4. **Step the shape on its own parameter.** An expression cross-fade moves the parameter through
   0…1, so linear opacity keys leave the shape half transparent mid-fade. Key every sprite of the
   shape at 0.048 → opacity 0 and 0.05 → opacity 1. Check 0.025 (hidden) and 0.1 (shown, mouth
   still covered).
5. **Budget three axes per mesh** for this PSD2Live export. Use the shape parameter,
   `ParamMouthOpenY` and `ParamTongue`. Check the patch at every cheek tint. If its edge
   appears, narrow the cover or use a shared tint on a parent with room for the axis.
6. **Draw order:** closed line, then the patches and frames, then the open-mouth parts, so a patch
   never covers an opening mouth. Put the nose and blush layers above the patches.

## 4. Tongue Out That Hides Every Mouth

Do not cover the mouth with a tongue sprite on a skin patch: the mouth shows around it when the
character talks. Instead:

- Add an invisible clipping mask over the mouth (`mouth_hide_mask`, an opaque rectangle keyed to
  opacity 0; masks clip by geometry). Set the cavity, both lip lines, and the closed line
  `masked_by` it (`rig_edit_structure`, `action: "static"`).
- Let `ParamTongue` move the mask far above the mouth: author a translate at 1 (with a nudge at
  0.95), render to measure where it went, and correct it with `rig_deform`
  ([psd2live-mcp.md](psd2live-mcp.md) "Authoring Pitfalls").
- At `ParamMouthPressLipOpen -1`, push the fang and inner tongue out of the cavity and key the
  fitted mouth meshes transparent. The tongue-out expression sets `ParamTongue 1`,
  `ParamMouthPressLipOpen -1`, and every vowel 0 (OVERWRITE).
- Create `ParamTongue` with `author_axes`, not a layout `variant` toggle: a variant parameter takes
  no keys on other axes.
- Check: with the tongue in, mouth pixel counts at extreme poses are unchanged (±3); with the
  tongue out, the mouth shows ≤ 3 px at every vowel, opening, and head angle.

## 5. Eyes

- **Tilt lids with one rigid `rotate` per lash.** Non-affine `landmarks` that "un-arch" a lash
  become an S-wave through the thin-plate spline. Angry: pivot ~32 % in from the outer corner, so
  the inner end drops. Sad: pivot ~78 % in from the outer corner, so the outer corner droops.
  Units are the parent eye warp's normalised space; angles read smaller on canvas (12.5° authored
  ≈ 9° seen).
- **Rotate the sclera's top with the lid:** same pivot and angle with a `selection` rectangle over
  its top half (`feather: 0.3`), so no white corner shows.
- **Half-lidded (jitome) lash:** translate it rigidly by the mean drop; per-point drops bend it.
- **Smug half-closed eyes:** multiply `ParamEyeLOpen`/`ROpen` by 0.8 (MULTIPLY) on the flat-lid
  close path, so blinking still works.

## 6. Body Follows the Head

- Set `body/legacy` strength 1.0 (0.48 turns the torso only ~5.5°) with tuning `turnDegrees 9`,
  `bodyZDegrees 4`, `hipShift 2.2`, `armSwingDegrees 4`, `breathLift 2.4`, `breathWiden 1.6`,
  `sink 2.2`, `rise 1.2`.
- VTube Studio already maps FaceAngleX/Y/Z → `ParamBodyAngleX/Y/Z`. In the web viewer, set
  `BodyAngle = share × Angle` each frame with a 0.18 s lag (share X 0.28, Y 0.3, Z 0.33); with the
  runtime's own 0.12 × AngleX, X totals ~0.4 like VTS.
- Do not use physics pendulums for body follow: they swing back instead of holding the turn.

## 7. Clean Up Cut Parts

- **Flaps:** remove fill regions bounded by an outline on one side and transparency on the other
  (for example back-hair fill outside the side bangs' outline, which covers the chin and neck lines
  when the head turns), plus dark stubs farther than one outline width from the kept fill. Give the
  cut a one-pixel anti-aliasing ramp.
- **Rims:** clear hard one-pixel rims outside a part's soft edge (they show as dotted lines at the
  joints).

## 8. Checks in the Build

Render layers alone in the MCP session and assert on the pixels:

- `view_render_poses` with `include_layer_ids`, `background: "transparent"`, and a `canvas_rect`
  viewport. Crop the label bar: keep the rows below `ceil(height − viewport.height × scale) + 1`.
- Measures: opaque / dark / cavity-colour pixel counts, largest premultiplied colour difference
  between two layer sets, canvas bounding box of opaque pixels, mean colour of a skin rectangle.
- Thresholds: hidden ≤ 3 px, shown > 60 px; a shut shape hides the mouth (max difference ≤ 6 with
  and without the mouth layers); hand-over to the real mouth (mean ≤ 1.5, 99th percentile ≤ 40);
  patch edge invisible off the drawing (≤ 4).
- **Frame captures for transitions:** step the viewer's talk demo or an expression switch frame by
  frame in Playwright, crop the mouth, and tile the frames. Ghost frames show up there.

## 9. Symptom → Cause → Fix

| Symptom                                                | Cause                                                            | Fix                                                       |
| ------------------------------------------------------ | ---------------------------------------------------------------- | --------------------------------------------------------- |
| Blurry mouth up close                                  | one low-res sprite scaled by OpenY                               | layered 4 texels/px mouth on `mouth/fitted` (§2)          |
| Faint double line after each spoken line               | lip-sync level lingers in OpenY 0–0.05                           | snap openings in the player (§2)                          |
| "o" / "^" half transparent while switching expressions | linear opacity keys on the shape's parameter during the fade     | step keys at 0.048 / 0.05 (§3)                            |
| Double outline as a shut shape opens                   | cross-fading two different shapes                                | flip book ending in a trace of the real mouth (§3)        |
| Mouth visible behind tongue out                        | tongue drawn over the mouth on a patch                           | clipping mask moved by `ParamTongue`, press −1 (§4)       |
| Tilted lid waves                                       | non-affine landmarks + thin-plate spline                         | one rigid rotate per lash (§5)                            |
| White corner above a tilted lid                        | sclera not rotated with the lash                                 | same rotate on the sclera's top (§5)                      |
| Floating head                                          | `body/legacy` strength 0.48                                      | strength 1.0 + tuning, viewer body share (§6)             |
| Fill over chin/neck lines when the head turns          | flaps outside the hair outline                                   | trim flaps (§7)                                           |
| Dotted line at a joint                                 | hard one-pixel rim on the cut                                    | clear the rim (§7)                                        |
| Keys or deforms authored in a hook are missing         | keys on objects generated in the same session; seeded-key deform | save and reopen first; verify each edit (psd2live-mcp.md) |
| Sprite keyed with `author_axis` stays invisible        | new keys do not start opaque                                     | set opacity on the shown keys too (psd2live-mcp.md)       |
| Recipe deformer names not found on another machine     | deformer names follow the JVM locale                             | pin the locale (psd2live-mcp.md)                          |
