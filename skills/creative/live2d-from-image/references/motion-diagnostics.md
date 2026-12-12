# Diagnose a Live2D model in motion

Start with the failing pose or recording. Save the approved build, tool version, outfit,
toggles, expression, input values, evaluated values, viewport, frame rate and time since the
last switch. Keep a neutral frame in the same outfit. Build into a separate folder.

| Observation                                     | First isolation test                                                                                          |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| The source and rest pose differ                 | Composite the registered layers with all motion off. Check [part preparation](nano-banana-workflow.md).       |
| Rest matches but a diagonal breaks              | Freeze time and gaze. Test both axes separately, together, then with roll.                                    |
| A still looks good but motion pauses            | Trace the final physics parameter and several vertices for the same frames.                                   |
| A change to clothes or a mouth shifted the face | Replay the same neutral and turned poses, then compare each landmark's displacement from its own rest.        |
| The web viewer works but another target differs | Compare the exported axes, losses, physics destinations and tracking inputs. Test that target when available. |

## Sample the evaluated pose

For a PSD2Live WebGL export exposing the following `P2LPlayer` methods, capture a frame
immediately after `player.update(dt)`. Use the actual player instance in your test harness.
Check `player.meshIds` first. Mesh names and the presence of a global player vary by build.

```js
function capturePose(player, meshIds) {
  const values = player.parameterValues();
  const params = Object.fromEntries(
    player.parameters.map((id, i) => [id, values[i]])
  );
  const verts = {};
  for (const id of meshIds) {
    const index = player.meshIds.indexOf(id);
    if (index < 0) throw new Error('Unknown mesh ' + id);
    verts[id] = Array.from(player.meshVertices(index));
  }
  return { params, verts };
}
```

Copy the vertices because a view into runtime memory can change on the next update.
For each mesh store its triangle indices once. Keep the same topology across frames.
If a rebuild changes vertices, match stable landmarks on the drawing instead of reusing
indices. In a video comparison, lock camera, timestamp and input sequence on both sides.

- **Pose test.** Stop playback, disable procedural behaviour, clear any clip and let
  expression fades settle. Restore the full baseline before each sample and reset
  simulation. Set the axes, evaluate, draw, then save the pixels and evaluated values.
  A viewer wrapper may reapply a toggle or a head sweep on every update. Disable it
  or drive the underlying player in a separate test page. Confirm that the requested
  pose actually survived evaluation.
- **Motion test.** Run a fixed warm-up once per sequence and retain simulation state
  between frames. Record actual time steps. Exercise the application's real input path
  too. A direct pose test bypasses microphone smoothing, pointer input and hotkeys.
- **Live parameter panel.** Read `parameterValues()` after the original update, once
  per visible frame. Map sliders by parameter ID, not group position. Update the
  thumb and numeric output without dispatching input events. During a drag, leave
  the thumb under the pointer. Keep manual inputs in a separate map and distinguish
  them visually. A held value can differ from the final value after breathing or an
  expression. Copy only the intended map, release overrides on reset or a competing
  toggle, and refresh immediately on reopening. Verify that opening the panel alone
  never pins motion.

## Measure the eyes in the face's coordinate system

1. Use a neutral unrolled reference with head X/Y/Z at zero and the same expression,
   gaze and eye opening as the test pose. Record a grid of reachable yaw and pitch
   values, including half steps and diagonals. Repeat with positive and negative
   roll. Test gaze and blink as separate passes so neither contaminates the fit.
2. Draw a line between the centres of the two whites, in consistent screen-left to
   screen-right order. Use its direction as horizontal and its perpendicular as down.
   Measure change relative to the neutral line. Head roll rotates both axes.
3. For a repeatable check, choose corresponding endpoints along the upper lash and
   a vertical pair of iris landmarks. Use the same pair on the same side in each
   pose. The helper below uses canvas pixels with positive Y down and returns the
   signed angle of a feature in the face frame.

```js
function featureAngle(left, right, a, b) {
  const x = right[0] - left[0],
    y = right[1] - left[1];
  const u = b[0] - a[0],
    v = b[1] - a[1];
  if (!Math.hypot(x, y) || !Math.hypot(u, v))
    throw new Error('Collapsed landmark pair');
  return (Math.atan2(x * v - y * u, x * u + y * v) * 180) / Math.PI;
}
```

4. Subtract the neutral feature angle and wrap the difference to ±180°. A rigid
   roll should leave the difference near zero. Compare the far eye's width, the
   crease-to-lash distance and the iris lean separately. For dense stable meshes,
   centre each vertex cloud, fit a least-squares linear map from neutral to pose,
   and compare its two transformed basis directions against the eye line. Track
   maximum error as well as RMS. Exclude invisible or fully closed eyes.
5. If the white follows the turn but the iris leans away, inspect any downstream
   iris-preservation warp. Correct its keys separately. Preserve gaze travel and
   the eye's narrowing. If the lash wing detaches, adjust its local attachment
   instead of rotating the whole eye. Check the brow after every pass. An extra
   correction that helps the iris can bend a thin brow.

### Fit the correction on the export

Inspect the target's parent chain, directly bound axes, keys and parameter ranges.
A key at 45 is unreachable in a runtime clamped to 30. Evaluate the interpolated
shape at 30. Keep any temporary authoring range changes out of the delivered rig.

Apply a small known displacement to a scratch key, export and measure its effect in
canvas pixels. For one axis, use `gain = measured change / authored change`. Apply a
bounded fraction of `(desired − measured) / gain`, then export and remeasure. If two
axes interact, probe X and Y separately and use their two response vectors as the
columns of a 2 × 2 matrix. Stop when the response is tiny, unstable or reversed and
check target, bounds, clamp and inherited transforms. Use a fresh baseline when
retesting an additive correction.

On the 3.8.4 handover rig, a rotation in a rectangular normalized warp sheared an
eye, and landmark targets did not produce a uniform affine change between handles.
Try a pixel-space correction mapped back through the parent bounds. Check the
actual interior vertices and both corners. Confirm supported point counts in the
installed tool schema. Editor previews and exported motion can have different gain.

## Hair, ears, limbs and tail

Separate three questions. Does the root stay attached? Does the keyed shape bend
smoothly? Does the physics driver traverse the keys without hitting its limits?

![Ponytail mesh sketch and measured motion at 15 points from tie to tip.](../assets/examples/hair-motion.webp)

The left panel is an NB3 sketch. Build the actual triangles around the silhouette
and keep the gap inside the loop open. The graph uses **measured vertices** from
an exported rig at two fixed swing values. Each dot is the horizontal displacement
from rest at that height. The tie stays in place, the middle moves about 38 model
pixels each way and the sampled tip moves about 152. Compare the shape of the
curves when tuning a different model. The distances depend on scale and hair length.

- **Attachment.** Track root, first quarter, middle and tip relative to the moving
  parent. Test turns, down-diagonals and roll with swing at both ends. Scan a short
  strip across the tie or shoulder against a contrasting background. Ignore genuine
  holes such as the space inside a loop. Verify the gap stays covered even with the
  occluder at its farthest position.
- **Shape.** Scrub the swing parameter directly. On a long tail of hair let `s` be
  normalized distance along the strand from tie to tip. Pin a short interval `p`
  around the tie. Try `u = clamp((s − p) / (1 − p), 0, 1)` and lateral displacement
  `A × u^1.76`. This example starts with zero slope at the pin. Rotate cross-sections
  gently with the tangent and lift the tip a little on large swings to limit stretch.
  Use distance along a curved braid rather than screen height. Inspect the bend
  immediately below the tie at intermediate keys. A hard hinge often forms there.
- **Timing.** Log head input, evaluated swing and tip position through slow turns,
  quick reversals, release and tilt at 30, 60 and 120 fps. Count consecutive samples
  within a small tolerance of each output limit and divide by fps. A sustained flat
  value near a limit while the input changes suggests saturation. Reduce output
  scale, then recover the desired visual travel with more gain near the centre of
  the keyed curve. If the driver moves and the tip stalls, inspect the keys, parent
  cancellation and mesh weights. A smooth reversal naturally reaches zero speed.
- **Example.** On one normalized ±1 hair driver, the positive input-to-travel pairs
  `(0, 0), (0.14, 0.323), (0.29, 0.60), (0.53, 0.846), (1, 1)` restored visible motion
  after reducing gain in the simulation. Mirror them only if the negative swing is
  symmetric. Tune against the recorded sweep and available space for each model.
- **Secondary motion.** A soft ear flick can share an idle parameter on a parent
  warp. Stagger peaks between ears, keep the bases still and preserve any droop or
  tilt on the children. A breath-driven curve traverses its keys in reverse on
  exhale. Check the full cycle. For an animal tail, pivot near the rump, increase
  curl toward the tip and layer turn follow-through on the idle motion. For a
  sleeve, keep the cuff and underlying hand on the same side's driver.

## Regression and delivery

- Sample intermediate values between keys. For each triangle compare the sign of
  `(B − A) × (C − A)` in 2D against rest. Inspect near-zero area or flipped triangles
  on visible meshes. Also inspect pixels. Geometry alone misses transparent seams.
- For speech, step opening from 0 to 1, sampling densely near closure. Check the
  number of outline crossings on a centre scanline, opening size and colour of the
  full-open tongue. Compare against the same face with the mouth hidden to catch
  masks cutting the nose or jaw. Repeat on blushed skin and during expression fades.
- When adding an axis, capture the previous key grid and verify each old combination
  with the new parameter at its default. In a PSD2Live 3.10.0 build, adding an axis
  could rebuild existing shapes. Compare displacements as well as the key count.
  A fourth bound axis also produced `parameter_grid` approximations in the native
  exports. Moving idle ear motion to an existing shared parent preserved the three
  child axes. Check the parent's own grid before moving work there.
- Compare `exports.*.result.losses` by target, object, feature and handling. Check
  approximations even when zero features were dropped. Reopen the saved editor
  project, validate both native folders, verify physics destination IDs and check
  tracking, expression and hotkey mappings. See [export checks](psd2live-mcp.md)
  and [WebGL verification](web-qa-and-video.md).
- Unpack the final archive into a fresh directory. Run the included viewer there.
  Distinguish browser playback, structural validation and real desktop playback
  in the delivery notes. Preserve the working rig and the last accepted release.
