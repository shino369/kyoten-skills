# Nano Banana for Live2D artwork

Use Nano Banana (NB3) for three distinct jobs. A **split** produces registered layers.
A **reference sheet** answers a question about shape or depth. A **completion** repairs a
part that will be exposed in motion. Keep the outputs separate. A convincing rotated
drawing can still be a poor replacement for a single frame of the original art.

## Decide what to send

1. Inventory the source PSD, including hidden layers, masks, groups and alternate poses.
   Check earlier exports for clean eyes, accessories, raised and lowered arms, and a complete
   neck or back of the head. Render isolated layers on contrasting backgrounds. File names
   can differ even when the RGBA data is identical.
2. Use intact artist layers directly. For a flat source with intertwined hair, overlapping
   sleeves or missing bases, prefer NB3 when the user permits remote image processing and
   its cost. It can draw a specific concealed surface in the same pass as the split.
   Use local See-through for offline work or a quick first pass. Compare the actual
   edges, colours and concealed areas before choosing between candidates.
3. Keep a full-resolution neutral composite for each outfit and hairstyle. Mark the
   canvas size, crop origin, left/right convention and a few fixed landmarks. Work on
   a copy. Upload only the approved images and references. Reuse successful results
   and retry only the failed part.

## Split up to six images in one request

On a Nano Banana interface with layered output, request **three to six separate
images** in one call. Include the background in the count if the interface returns it.
One production run used a five-layer split. The available output count varies by
interface and mode. Inspect the returned images before
assigning IDs. A single flattened contact sheet cannot supply registered transparent layers.

For example, give the model one full-body cutout and the following prompt.

```text
Separate this drawing into six individual, full-canvas images, listed from back to front.
Keep the exact input dimensions, subject position, pose, line weight, colours and shading.
All non-part pixels must be transparent. Keep a transparent background transparent.
Return one file per layer. Do not tile the images, label them or add shadows.

1. Background only. Leave it empty for this transparent source.
2. Rear hair including the hidden portion behind the head and torso.
3. Clothed torso and neck with uninterrupted shoulders, continuing under the hair.
4. Head with its facial features, complete forehead and both ear bases, without hair.
5. The two raised forearms, sleeves and hands, continuing to their elbow joins.
6. Bangs and face-framing strands, complete at the roots, without the rear hair.

Complete only the covered areas of each part. Recombining the six files at their
original coordinates should reproduce this drawing.
```

Adapt the list to the artwork. Keep one motion boundary per final part. This first pass
can group pieces that are easy to separate locally. Split disjoint arms by side and
keep their common coordinate system. If a bang crosses an arm in the wrong order, split
the bang at the crossing. For a face kit, use a registered head crop and request separate
face base, whites, irises, lashes, brows and mouth, accounting for any background slot.
Keep gaze and blink independent. Request one difficult item at a time if an eye changes
design, the model merges neighbours, or the set drifts.

**Tool choice.** A manual export of transparent PNGs or a layered PSD is sufficient.
Check `l2d --help` before using optional helpers. On installations that list them,
`nb3-parts` accepts a plan, `nb3-sheet` inventories the results and `nb3-import`
registers a reviewed parts map. Check each command's help and the installed plan
schema. In the NB3 helper used for this workflow, `mode: "layers"` sent the complete prompt verbatim
and allowed multiple returned images. `mode: "part"` added transparent cutout rules.
Use the verbatim route for reference sheets. The local pipeline can also take a
prepared [layout or PSD](psd2live-mcp.md) directly.

## Make references before changing a rig

Start from a clean front render with no controls or overlays. Use the same hair, expression,
framing and gaze in each cell. Request each of the following as **one** sheet or map.
Reserve these files for comparison, outside the rig's parts directory.

**Face matrix.** A 5 × 5 sheet makes the diagonals and the transition
into them easy to compare. The example studies used ±60° at the outside for exploration.
For a direct comparison, substitute the rig's reachable endpoints and half steps.

```text
Draw this exact character in a 5 by 5 head-and-shoulders grid, same camera, scale,
lighting, expression and eye opening in all cells. Centre cell matches the input.
Columns turn the nose toward screen left through front to screen right, in order
−30, −15, 0, +15, +30 degrees. Rows show chin up through level to chin down,
+20, +10, 0, −10, −20 degrees. Keep head roll zero and eyes on the viewer.
Show the far eye narrowing, the cheek contour, the fringe crossing the forehead
and the strands resting against the jaw. Preserve eye colours, pupil design and
the exact number of accessories. Plain background, no labels or borders.
```

- **Eye close-ups.** Repeat as a 3 × 3 grid with only endpoints and centre. Frame both
  brows, both eyes, nose bridge and cheek tops together. Ask for the source's eye
  opening explicitly. For round eyes, say “wide open in every cell”. For a straight
  upper lid, specify a straight stroke with the original wing. Reject invented pupils,
  closed lids or changed expressions. Check the whites and irises separately.
- **Depth map.** Ask for “one grayscale image on the unchanged input canvas and pose.
  White is closest, black is farthest. Use smooth shading across the face and a clear
  step at every overlap of bangs, cheek locks, jaw, ears, neck, braid and back hair.
  Omit text, line art and colour.” Use it to propose which edge covers which. A pale
  decoration may be bright because of its colour. Confirm each crossing against the
  source. Do not use brightness as a displacement field.
- **Hair structure.** Ask for “front, three-quarter and profile views side by side.
  Reveal where each lock starts relative to the ear, where it crosses the jaw and
  where it gathers at the nape.” For a side braid, specify the sweep from crown to
  the named screen side and the gathering point. A generic rear view can turn a
  braid into a bob.

Compare the rig and sheet row by row. First check whether the generated left and right
views actually differ and agree with the requested directions. Use consistent evidence
about overlap and curvature. Generated angles and eye-width ratios are rough guidance.
Keep the artist's front view and measure motion on the [exported model](motion-diagnostics.md).

## Complete a missing part without replacing the visible drawing

Find the gap at the worst combined pose first. Measure how far the seam opens, map
that distance into source pixels, then add a small overlap margin. Attach the original
look for context and, if useful, a second approved reference showing the same feature.

```text
Return only the screen-left side lock, on the original transparent canvas. Preserve
every visible strand in its exact location and colour. Continue the root behind
the ear to the marked hairline with a rounded end, matching the surrounding
gradient and stroke width. Do not draw the ear, face, ribbon or other hair.
```

Change the end condition for the defect. Continue the shoulder underneath a cuff,
close an ear base below the hairline, draw clean bangs under a removable clip, or
restore an uninterrupted nape under a braid. To repair a ragged cut, request the
isolated drawing cleaned of holes, stray marks and colour fringes while preserving
the silhouette. Check narrow negative spaces before filling holes.

## Register and reassemble

1. **Align before cropping.** Check dimensions and aspect ratio. Restore the crop
   offset, align by stable landmarks and refine translation against the visible
   contour. Compare masks using intersection over union (IoU), the overlap area
   divided by the combined area. Inspect individual
   landmarks too. A missing charm barely changes full-body IoU. Reject a candidate
   that needs a large non-rigid warp to fit.
2. **Limit the edit.** Composite the layers above the part in the current look to
   get an occlusion mask. For a shared part, use the intersection of the hidden
   regions across its approved rest looks. Paste the registered completion only
   inside that mask and the intended extension region. Preserve original visible
   pixels and the existing sharp contour. Feather toward the hidden side only.
3. **Restore colour with care.** Sample matching opaque, unshaded areas to correct
   fill colour and compare the outline separately. Re-project native pixels only
   where the source shows this very part. Copying the flattened face onto a clean
   hair layer can bake the accessory back in. For alternate hands or clean plates
   with no matching visible source, preserve the new drawing.
4. **Place and verify.** Export padded crops with their original canvas rectangles,
   stable IDs and back-to-front order. Check each outfit separately against its
   neutral reference, then inspect the isolated parts and the composite at both
   turn extremes, with the occluder displaced or hidden. Test on white, dark and
   a contrasting colour. If the rest image matches but a hole opens, inspect
   the backing layer and the joint weights before regenerating anything.
