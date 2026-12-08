# Polishing an Auto-Rigged Model: Review Rounds, Mouth, Eyes, Body

Lessons from polishing one PSD2Live 3.8.4 model (a 1536×2752 catgirl rig first built by another
agent) through four user review rounds into a release. Every rule here comes from a defect the
user saw, reproduced as an image, fixed in the build scripts, and checked by an assertion in the
build. Numbers are starting points: measure them again on your model.

## 0. What reviewers notice

- **The mouth up close.** A single mouth sprite scaled by a parameter looks soft and blurry at
  the viewer's zoom. Lines must stay crisp: redraw the mouth at 4 texels per canvas pixel (§2).
- **Every frame of every transition, not only the poses.** Expression cross-fades (0.5 s in VTube
  Studio and the web runtime), the first 0–0.16 of `ParamMouthOpenY`, blinks. A shape at 50 %
  opacity over another shape reads as a ghost or a double line. Pose sheets miss this; capture
  frames (§8).
- **Straight lines stay straight.** A tilted lid that waves (an S-curve) looks broken.
- **The body follows the head.** A torso that barely moves reads as a floating head (§6).
- **Clean cut edges.** No flaps of fill outside an outline, no hard one-pixel rims (§7).
- **Toggles do what they say.** "Tongue out" means no mouth behind or through the tongue, at every
  vowel, lip press and head angle (§4).

## 1. The review-round loop

1. **Reproduce each point as an image before changing anything:** a pose sheet, a sweep sheet
   (`ParamMouthOpenY` 0 → 1 at several `ParamMouthForm` values), or frame-by-frame captures of
   the live viewer (talk demo, expression switch).
2. **Fix the generator, never the output.** Keep a recipe script that derives the work folder
   (`layout.json`, `post_rig.json`, `expressions.json`, pose files, parts) from the previous
   base, plus a build hook for edits that need the live PSD2Live session. Never hand-edit
   `export_*` folders or the `.psd2live` file. Build each round into a new version folder
   (`v9`, `v10`, …) so before/after stays comparable.
3. **Turn the acceptance into assertions inside the build** (pixel counts and differences of
   layers rendered alone, §8), so a regression fails the build instead of reaching the user.
4. **Re-run the checks every round:** `run-p2l` validation and export losses (compare with the
   previous build; they should not grow), `verify_web.mjs`, before|after compare sheets per pose.
5. **Release:** copy the accepted build to `<name>_v1.0/`, then zip it without `_mcp_*.log`, the
   MCP store, and scratch files.

## 2. A layered, high-density mouth

Replace Method A's single `["mouth", "open"]` sprite ([rig-patterns.md](rig-patterns.md) §4) with
parts redrawn from the artist's own mouth, at 4 texels per canvas pixel (draw supersampled, then
box-filter down for clean anti-aliasing). Back to front:

| Layer id          | Tags                     | Content                                                                    |
| ----------------- | ------------------------ | -------------------------------------------------------------------------- |
| `mouth_closed`    | `["mouth", "closed"]`    | one clean stroke corner to corner with a slight sag; shows only shut       |
| `mouth_cavity`    | `["mouth", "open"]`      | interior fill inside the stroke centreline, grown to tuck under both lines |
| `mouth_tongue`    | `["tongue"]`             | soft mound on the cavity floor, clipped inside the cavity                  |
| `mouth_fang`      | `["teeth", "upper"]`     | tooth hanging from the upper line, its top tucked under the line           |
| `mouth_lowerline` | `["mouth", "lowerline"]` | lower lip line                                                             |
| `mouth_upperline` | `["mouth", "upperline"]` | upper lip line (with the notch replaced by a smooth bridge)                |

- **Measure, don't guess:** trace the artist's stroke centreline, stroke width (minus the
  anti-aliased fringe), and colours; make both arcs share exact corner points.
- Remove any old `ParamMouthOpenY` scale axis on the old sprite: PSD2Live's `mouth/fitted` rig
  drives the parts (Form × OpenY × vowels A/I/U/E/O).
- **Narrow the shut and half-open mouth** with `rig_deform` scale residuals on every mouth mesh,
  only at `ParamMouthOpenY` keys the fitted mouth already has, repeated at every
  (`ParamMouthForm`, `ParamMouthPressLipOpen`) key so form and press keep working. Schedule used
  as (OpenY, scale x, scale y): `(0, 0.5, 0.9)`, `(0.05, 0.52, 0.9)`, `(0.25, 0.66, 0.95)`,
  `(0.5, 0.84, 1.0)`. Pivots are in the parent warp's (`口デフォーマ`) normalised space: map the
  canvas mouth centre through one mesh's canvas bounds and its `mesh_get_topology` bounds.
- **Mouth paths per expression** (exp3 entries; the lip-sync opening is added on top):

  | Expression  | Entries                                                        | Path         |
  | ----------- | -------------------------------------------------------------- | ------------ |
  | default     | none                                                           | — → o → ᗜ    |
  | smile, smug | `MouthForm 1` OVERWRITE                                        | ‿ → ᗜ        |
  | surprised   | `U 1`, other vowels `0`, `MouthRestO 1` (all OVERWRITE)        | o → U → ᗜ    |
  | flustered   | `MouthForm -0.15`, `O 0.45` OVERWRITE; `MouthOpenY 0.3` ADD    | o → ᗜ        |
  | angry       | `MouthForm -0.55`, `MouthShrug 0.35`, `MouthCaret 1` OVERWRITE | ^ → ロ       |
  | sad         | `MouthForm -0.35`, `MouthPuckerWiden -0.25` OVERWRITE          | へ → small o |

  An OVERWRITE vowel gives the whole path that shape; hold the other vowels at 0 so lip-sync
  vowels cannot override it. An ADD opening makes the mouth rest a little open.

- **VTube Studio vowels:** add `VoiceA`…`VoiceO` → `ParamA`…`ParamO` mappings to `*.vtube.json`
  so VTS advanced lip sync uses the fitted vowel shapes (keep the existing mappings).
- **Low openings:** the fitted mouth cross-fades its closed line into the open lips over
  `ParamMouthOpenY` 0–0.05, and a smoothed lip-sync level lingers there after each line, showing
  a faint double line. In players you control (viewer, video), snap the opening:
  `open < 0.025 ? 0 : Math.max(open, 0.05)`. Do not snap expressions that use a shut shape (§3).

## 3. Shut shapes: an "o" or "^" that is not the fitted mouth

For an expression whose closed mouth has a different shape (surprised "o", angry "^"):

1. **Draw the shape on a soft patch of the face's own skin**, copied from the face texture at the
   same density. The patch's opaque core must cover the fitted mouth in every path it is used
   with; its soft edge must stay clear of the chin line. The patch hides the mouth beneath.
2. **One parameter per shape** (`ParamMouthRestO`, `ParamMouthCaret`), created in Phase A
   `author_axes` with a no-op translate at value 1 on each sprite. The expression sets it to 1
   (OVERWRITE).
3. **Opening: a flip book, never a cross-fade.** A 50 % shape over a 50 % mouth is a double
   outline. Make N in-between frames from the drawing to a **pixel trace of the fitted mouth**
   at the hand-over opening: render the fitted mouth alone at `ParamMouthOpenY 0.14` at 4
   texels/px. Blend the signed distance fields of the two shapes, fill inside with the cavity
   colour, and draw the line as a constant-width band so it never breaks up. Frames switch at
   midpoints between stops spread over 0–0.12; at each switch the next frame (drawn above) turns
   on just before the current one turns off (ε = 0.002), so one opaque frame is always there.
   Then the patch fades out under the trace (0.12 → 0.14) and the trace fades out over the real
   mouth, which is identical by then (0.14 → 0.16). Re-render the trace whenever the fitted
   mouth rig changes.
4. **Step the shape on its own parameter.** An expression cross-fade moves the shape parameter
   through 0…1; linear opacity keys make the shape (and the half-weighted vowel blend under it)
   half transparent mid-fade. Key every sprite of the shape at 0.048 → opacity 0 and
   0.05 → opacity 1, so it is either fully off or fully on and is on for almost the whole fade.
   Check at 0.025 (≤ 3 px shown) and 0.1 (> 60 px, and the mouth still hidden).
5. **At most three axes per mesh:** `.moc3` keyform grids take three. Key the sprites only on
   (shape parameter × `ParamMouthOpenY` × `ParamTongue`). Leave the blush tint unkeyed on the
   patch: at the expressions' `ParamCheek` 0.25–0.3 the difference stayed under 1.5 levels.
6. **Draw order:** closed line first, then the patches and frames directly above it and below the
   open-mouth parts, so a patch can never cover an opening mouth. Move the nose and blush layers
   above the patches.

## 4. Tongue out that hides every mouth

A tongue sprite with its own skin patch over the mouth still shows the mouth through or around it
when the character talks. Instead:

- Add an invisible clipping mask over the mouth (`mouth_hide_mask`, an opaque rectangle at
  1 texel/px; a mask clips by geometry, so key its opacity to 0 everywhere and it still clips).
  Set the cavity, both lip lines, and the closed line `masked_by` it (`rig_edit_structure`,
  `action: "static"`).
- `ParamTongue` moves the mask far above the mouth, which unclips nothing and so hides the
  mouth: author a translate at 1 (and a nudge at 0.95), then measure where the mask went and
  correct it with `rig_deform` (the units differ, see [psd2live-mcp.md](psd2live-mcp.md)
  "Authoring Pitfalls").
- At `ParamMouthPressLipOpen -1`, push the fang and inner tongue (clipped to the cavity) out of the
  cavity and key the fitted mouth meshes transparent. The tongue-out expression sets
  `ParamTongue 1`, `ParamMouthPressLipOpen -1`, and every vowel 0 (OVERWRITE).
- Create `ParamTongue` with `author_axes`, not a layout `variant` toggle: a variant parameter
  takes no keys on other axes.
- Checks: with the tongue in, the mask changes nothing (mouth pixel counts at extreme poses equal
  within ±3); with the tongue out, the mouth shows ≤ 3 px at every vowel, opening, and head angle.

## 5. Eyes

- **Tilted lids (angry, sad): one rigid `rotate` per lash.** Never "un-arch" a lash with non-affine
  `landmarks` before rotating: the thin-plate spline turns it into an S-wave. Angry: pivot about
  32 % in from the outer corner, so the inner end (by the nose) drops. Sad: pivot about 78 % in
  from the outer corner (near the inner corner), so the outer corner droops. Units are the parent
  eye warp's normalised space. Angles read smaller on canvas because the eye warp is
  anisotropic (12.5° authored ≈ 9° seen).
- **The sclera follows the lid:** the same pivot and angle with a `selection` rectangle over its
  top half (`feather: 0.3`), so no white corner peeks out; its lower half stays put.
- **Jitome / half-lidded lash:** translate the lash rigidly by the mean drop. Different drops per
  point bend it into a wave.
- **Smug half-closed eyes:** reuse the sleepy flat-lid path with `ParamEyeLOpen`/`ROpen` × 0.8 as
  MULTIPLY, so blinking still works.

## 6. Body follows the head

- PSD2Live's `body/legacy` at strength 0.48 turns the torso about 5.5° and tilts it 1.5°: barely
  visible. Strength 1.0 with tuning `turnDegrees 9`, `bodyZDegrees 4`, `hipShift 2.2`,
  `armSwingDegrees 4`, `breathLift 2.4`, `breathWiden 1.6`, `sink 2.2`, `rise 1.2` reads as one
  body.
- VTube Studio already maps FaceAngleX/Y/Z → `ParamBodyAngleX/Y/Z`. In the web viewer, set
  `BodyAngle = share × Angle` each frame with a 0.18 s lag (share X 0.28, Y 0.3, Z 0.33). The
  runtime's look behaviour already adds 0.12 × AngleX, so X totals about 0.4 like the VTS mapping
  (measured 0.417).
- Do not use physics pendulums for body follow: they swing back instead of holding the turn.

## 7. Cut clean-up for parts another agent cut

- **Flaps:** the front hair carried bands of back-hair fill outside the long side bangs' dark
  outline. They match at rest but cover the chin, neck and shoulder lines as soon as the head
  moves. Detect fill regions bounded by the outline on one side and transparency on the other,
  remove them and any dark stubs farther than one outline width from the kept fill, and give the
  cut edge a one-pixel anti-aliasing ramp.
- **Rims:** the arm cuts carried a hard one-pixel rim beyond their soft edge (a dotted line at the
  shoulders). Clear pixels outside the soft edge.

## 8. Checking: assertions in the build and frame captures

Render layers alone in the build session and assert on the pixels:

- `view_render_poses` with `include_layer_ids`, `background: "transparent"`, and a
  `canvas_rect` viewport around the part. The image ends with a label bar: crop the rows above
  `ceil(height − viewport.height × scale) + 1`.
- Useful measures: opaque / dark-ink / cavity-colour pixel counts, the largest premultiplied
  colour difference between two layer sets, the canvas bounding box of opaque pixels, and the
  mean colour of a small skin rectangle (for tint checks).
- Thresholds that held: a shut shape hides the mouth (max difference ≤ 6 with and without the
  mouth layers); hand-over to the real mouth (mean difference ≤ 1.5, 99th percentile ≤ 40);
  patch edge invisible off the drawing (≤ 4); hidden means ≤ 3 px, shown means > 60 px.
- **Frame captures for transitions:** step the viewer's talk demo (or an expression switch) frame
  by frame in Playwright, crop the mouth, and tile the frames into one sheet. Ghost frames that no
  pose sheet shows appear there.

## 9. Symptom → cause → fix

| Symptom                                                 | Cause                                                                             | Fix                                                                             |
| ------------------------------------------------------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| Mouth blurry up close                                   | one low-res sprite scaled by OpenY                                                | layered mouth at 4 texels/px on `mouth/fitted` (§2)                             |
| Faint double line right after each spoken line          | lip-sync level lingers in OpenY 0–0.05 (closed/open cross-fade)                   | snap openings in the player (§2)                                                |
| "o" or "^" half transparent while switching expressions | linear opacity keys on the shape's own parameter during the 0.5 s fade            | step keys at 0.048 / 0.05 (§3)                                                  |
| Double outline as a shut shape starts to open           | cross-fading two different shapes                                                 | flip book ending in a pixel trace of the real mouth (§3)                        |
| Mouth visible behind "tongue out" when talking          | tongue drawn over the mouth on a patch                                            | clipping mask moved by `ParamTongue`, press −1 push-out (§4)                    |
| Angry/sad lid waves                                     | non-affine landmarks + thin-plate spline                                          | one rigid rotate per lash; sclera top follows (§5)                              |
| White corner above a tilted lid                         | sclera not rotated with the lash                                                  | same rotate on the sclera with a feathered top selection (§5)                   |
| Floating head                                           | `body/legacy` strength 0.48                                                       | strength 1.0 + tuning; viewer body share with lag (§6)                          |
| Fill bands over chin/neck lines when the head turns     | cut flaps outside the hair outline                                                | flap trim (§7)                                                                  |
| Dotted line at the shoulders                            | hard one-pixel rim on the arm cut                                                 | rim clear (§7)                                                                  |
| Keys or deforms authored in a hook silently missing     | keys on objects generated in the same session; first `rig_deform` on a seeded key | save and reopen before keying; verify every edit by rendering (psd2live-mcp.md) |
| A sprite keyed with `author_axis` stays invisible       | new keys do not start opaque                                                      | set opacity on the shown keys too (psd2live-mcp.md)                             |
| Recipe deformer names not found on another machine      | generated deformer names follow the JVM locale                                    | pin the locale (psd2live-mcp.md)                                                |
