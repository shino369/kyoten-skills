# 16 Live2D terms as production checks

Use this index to turn a review comment into a change and a test. The linked terms
describe Cubism Editor operations. In a PSD2Live build, check which operations the
installed version exposes and verify the result in each required export.

| #   | Term                                                                                                                              | What to change                                                                                                        | What to inspect                                                                                                       |
| --- | --------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| 01  | 素材分け · Part separation                                                                                                        | Split at independent motion or visibility boundaries. Give each outline a single owner.                               | Hide each layer. Look for duplicate ink, baked-in ornaments and holes in the surface behind it.                       |
| 02  | 描き足し · Hidden-area completion                                                                                                 | Extend an occluded part past its worst exposed position. Keep the visible art registered.                             | Compare the rest composite, then displace the occluder. Check both sides of every seam.                               |
| 03  | アートメッシュ · ArtMesh                                                                                                          | Place vertices along the contour, attachment and bends. Add support around small lip corners and lash tips.           | Check thin triangles, folded edges and jagged silhouettes in motion. A sharp texture can still have a coarse outline. |
| 04  | [ワープデフォーマ · Warp deformer](https://docs.live2d.com/en/cubism-editor-manual/making-and-placement-of-warp-deformer/)        | Group layers that turn together under a shared grid. Keep local motion in children.                                   | Confirm that a child retains its shape and stays inside the useful grid at combined extremes.                         |
| 05  | [回転デフォーマ · Rotation deformer](https://docs.live2d.com/en/cubism-editor-manual/deformer/)                                   | Put the pivot on the anatomical or mechanical joint, such as the neck or a hanging bead.                              | A pinned point should stay fixed relative to its parent while the free end traces an arc.                             |
| 06  | [パラメータ · Parameter](https://docs.live2d.com/en/cubism-editor-manual/palametorpalatte/)                                       | Record ID, default, limits and every driver, including expression blends and physics.                                 | Compare requested and evaluated values. Check who writes last and whether an output clips.                            |
| 07  | [キーフォーム · Keyform](https://docs.live2d.com/en/cubism-editor-manual/edit-parameters/)                                        | Define shapes at chosen parameter values. Add intermediate keys where curvature or speed changes.                     | Scrub through the gaps. Check the centre after editing an endpoint.                                                   |
| 08  | [四隅のフォームを自動生成 · Generate four corners](https://docs.live2d.com/en/cubism-editor-manual/synthesize-corners/)           | Finish the four cardinal turns, check the reference centre, then synthesize diagonal forms where supported.           | Refine each diagonal by hand. Check the far iris, jaw, ear and hair roots again with roll.                            |
| 09  | [物理演算 · Physics](https://docs.live2d.com/cubism-editor-manual/physics-operation/)                                             | Map an input to a chain and its output to an actual keyed shape. Tune root and tip response separately.               | Test slow turns, reversals and a sudden stop. Plot driver and tip together.                                           |
| 10  | [グルー · Glue](https://docs.live2d.com/en/cubism-editor-manual/glue/)                                                            | Bind corresponding vertices across a seam and ease the weights away from it. Leave sliding layers free.               | Pull in both directions. If glue is unavailable, use a shared parent and overlapping artwork.                         |
| 11  | [クリッピングマスク · Clipping mask](https://docs.live2d.com/en/cubism-editor-manual/clipping-mask/)                              | Clip irises to whites, and tongue shading to the mouth interior. Keep unrelated facial lines outside the mask.        | Test a half-blink with extreme gaze, an open mouth under the nose and a tinted face.                                  |
| 12  | [描画順 · Draw order](https://docs.live2d.com/cubism-editor-manual/draworder/)                                                    | Read the overlaps at each crossing. Split a strand if it passes behind the face and in front of the shoulder.         | Watch for popping, double strings and lost edges as the head turns.                                                   |
| 13  | まばたき · Blink                                                                                                                  | Keep the live eye-open driver on normal expressions. Give a drawn closed-eye symbol its own visibility switch.        | Check zero, half and full opening during a smile, a gaze change and an expression fade.                               |
| 14  | リップシンク · Lip sync                                                                                                           | Separate the resting mouth shape, speech opening and vowel weights. Release vowel influence as the mouth closes.      | Check silence, quiet speech, a sustained vowel, release and tongue override.                                          |
| 15  | 表情 · Expression                                                                                                                 | Describe the intended brow, eye, cheek and mouth changes. Use independent toggles for props and poses.                | Change expressions while speaking and switching outfits. Verify that optional states survive or clear as designed.    |
| 16  | [乗算色・スクリーン色 · Multiply and screen colors](https://docs.live2d.com/en/cubism-editor-manual/multiply-color-screen-color/) | Multiply darkens and screen lightens. White and black respectively leave the source unchanged. Check inherited tints. | Compare the same skin and fabric patches in every look, at rest and at full blush.                                    |

## Build the head in depth

- **Eyes.** Use the artist's centre pose. Set the white, lash, iris and brow positions
  relative to the turned head. Compress the far eye mostly in width toward its outer
  corner. Preserve the lash wing's attachment, the iris design and the intended lid
  opening. Check a neutral gaze first, then corners of the gaze range. If a straight
  lid is part of the design, rotate the stroke as a unit for sad and angry looks and
  move the upper white with it. Keep the crease following the lid. Recheck the lid at
  final display size and at high zoom before requesting higher-resolution art.
- **Jaw and nose.** Keep a linked set of landmarks at the chin, cheek edges, nose
  tip and mouth corners. Examine the lower contour in a close crop. Smooth only
  uneven segments and keep the intended chin apex, line width and the neck behind
  it. A flat cut through the jaw during speech often comes from a patch or a mask.
  Hide the mouth group to isolate it before editing the jaw mesh.
- **Hair.** Compare the artist's front view to the isolated layers. Trace each lock
  from root to tip using a [profile and depth study](nano-banana-workflow.md). In a
  common arrangement, the fringe covers the temple, the cheek hides a long lock's
  inner edge, and the lock passes in front of the neck. Let each root follow its
  local head contour. Leave a narrow bridge of matching hair underneath the tie.
  Extend it only far enough to cover the gap when the head turns and rolls.
- **Side braid.** Separate the back cap, a small rear tuft and the foreground braid.
  Tuck the rear layer under the crown. Reveal a little more on the far side when
  looking down and sideways. Narrow the turning braid, curve its path around the
  shoulder and let the free end lag. Check that the back of the head does not
  become a second silhouette. Compare exposed areas on both down-diagonals.
- **Hair ornament.** Remove the baked-in copy. Attach the rigid star or pin to
  the same local warp as the bangs. Place cord roots under the pin with overlap.
  Swing only the cords and ornaments below it. Test the distance from the pin to
  nearby hair vertices with physics off and on, then check that no cord is visible
  through its centre.

## Share the body and keep controls independent

Make one continuous skin layer where possible, including enough neck under the chin.
Keep a collar and pendant separate when they move independently. A wardrobe change
should preserve skin colour, outline, collar alignment and all approved head poses.
Compare the pixels common to both views after excluding the changed clothing.

| Control            | Ownership and test                                                                                                                                                                                            |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Outfit             | Select one garment set. Share matching skin, hands and hair assets. Check all outfits at the same pose.                                                                                                       |
| Arms               | Keep the default pose explicit. Split moving forearms and hands from the torso. Leave the shoulder and upper arm behind each raised sleeve. Swing each side to both extremes.                                 |
| Covered hands      | In a design with optional long cuffs, show them only when the required shirt **and** raised hands are active. Test both activation orders, switching away and returning.                                      |
| Tongue             | Override every resting and speaking mouth, fang, lip line and vowel. Preserve eye expression and restore the current mouth on release.                                                                        |
| Cheeks and symbols | Share the blush control. Remove duplicate stripes from a blushing expression. A drawn `><` eye replaces the live eye group while active. Check brows for stray vertical cuts and test the return to blinking. |

A torso needs a held turn as well as delayed motion. Give the chest centre greater
lateral travel than the edges, let the far side compress, and taper the turn down
toward the hips. Apply the same field to skin, seams, jacket fasteners and collar,
with modest extra travel for hands in front. Let the upper arm follow the shoulder
and the hand trail at the wrist. Check both bare and covered hands. If a seam
opens, first hide the moving part and inspect the stationary backing. Trim fill
extending past the intended outline, remove duplicated seam ink and match sleeve
and torso colours in comparable regions. Keep the external silhouette intact.

## Choose one mouth path for each expression

Start from a contact sheet of resting, barely open, half-open and full-open mouths.
A smile and a smug look can share the mouth but differ in eye opening. A small angry
rest can grow into a larger speaking shape. If several expressions share the same
full opening, keep one drawing and tongue shade at that endpoint.

- For a round resting `o` that grows into a fanged mouth, try one deforming opening
  with corresponding points on the rim at each key. Start round, widen the upper
  rim, then introduce the notch. Keep line thickness and the inner tongue's lower
  arc consistent. Avoid overlapping the old closed stroke with the growing rim.
- A skin-coloured fang can be negative space. Move the top edge inward so the
  underlying cheek tint shows through the notch. A tooth with white enamel needs
  its own visible fill. Compare normal and flushed faces at the exact same pose.
- Where the silhouettes require different topology, use the
  [layered and stepped alternatives](polish-playbook.md). Bound any cover to the
  mouth region. Inspect every transitional frame for a second contour, an exposed
  rectangular patch or a missing piece of jaw.
- Test each vowel and silence while switching the tongue both ways. A fixed vowel
  in an expression can compete with the speaker's vowel weights. Decide which
  driver owns it and make that decision explicit in the viewer and native rig.

Use [motion diagnostics](motion-diagnostics.md) to separate a faulty drawing from
a deformer, an input range problem or a target-specific export change.
