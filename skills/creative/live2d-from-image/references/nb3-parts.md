# Case 3: Nano Banana 3 Parts → `layout.json`

Nano Banana 3 (NB3, Google's image model) can split a character into rig parts and draw the areas
other parts hide. This case turns such a parts set into the same `layout.json` that `l2d run-p2l`
rigs. The source's own pixels go back wherever a part is visible in the source; NB3's drawing
stays only where the source hides it.

The parts can come from the Gemini app or Google Flow by hand, from Antigravity's image
generator, or from the Gemini API through `l2d nb3-parts` (§2, API route). Every route uses the
prompts in §2.

## 1. Workflow

| Step | Who / command                              | Output                                                      |
| ---- | ------------------------------------------ | ----------------------------------------------------------- |
| 1    | `transparent-background` skill             | `source.png` (RGBA), one per look (outfit or hair style)    |
| 2    | agent, from §2                             | the prompt set for this character                           |
| 3    | user (Gemini app, Flow), or `nb3-parts`    | `nb3_raw/`: a PSD, or PNGs on any canvas size               |
| 4    | `l2d nb3-sheet nb3_raw/ -o work/`          | `contact_sheet.png`, `parts_map.template.json`              |
| 5    | agent edits the template                   | `parts_map.json`: names, tags, painter order, looks, splits |
| 6    | `l2d nb3-import …`                         | `layout.json`, `parts/`, `import_report.json`, `qa/`        |
| 7    | `l2d run-p2l --layout …`, `verify_web.mjs` | rigged model, exports, viewer with sliders                  |

Expect 2–3 rounds per part in step 3. NB3 rarely returns exactly the part you asked for: cut extra
pieces out (by rows or a mask), remove them, or leave them hidden under other parts before you
generate again. Re-projection fixes colours wherever the part shows, and the rig clips irises to
the sclera. Step 6 tells you which parts still need work.

## 2. Prompt Set

Send one part per request, always with the full source image (or the look's source) attached.
Requests for several parts at once drift more. Prepend the shared rules to every prompt.

**Shared rules**

```text
Keep the canvas size and aspect ratio of the input image exactly.
Do not move, resize, rotate, or recolour anything you keep: every kept pixel stays where it is.
Output only the requested part on a fully transparent background (no white, no checkerboard,
no drop shadow).
Draw the areas that other parts hide with the same line weight, colours, and shading as the
visible areas.
Add nothing that is not in the input: no new details, accessories, highlights, or text.
```

**Order.** Hairless base first, then hair, then the face kit, then clothes and accessories. Each
part's prompt names what covers it, so NB3 knows what to complete.

| Part                      | Prompt (after the shared rules)                                                                                                                                                  |
| ------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Base body                 | Output only the bare base body for rigging: skin, neck, arms, and legs in the same pose, with no clothes, hair, or accessories. Keep it non-explicit: simple smooth shapes only. |
| Face base                 | Output only the face and head skin with its outline. No eyes, brows, nose, mouth, blush, or hair: fill those areas with the surrounding skin tone.                               |
| Back-hair cap             | Output only the hair at the back of the head, directly behind the face, as it looks with the front hair and side locks removed.                                                  |
| Back hair                 | Output only the long back hair, complete where the body, arms, and front hair hide it.                                                                                           |
| Side locks                | Output only the side locks beside the face, complete where the face and front hair hide them.                                                                                    |
| Front hair                | Output only the front hair (bangs) exactly as drawn.                                                                                                                             |
| Ears, tail                | Output only the `<ears / tail>`, complete where the hair or the body hides them.                                                                                                 |
| Brows                     | Output only both eyebrows, complete where the bangs hide them.                                                                                                                   |
| Blush                     | Output only the blush marks as drawn, with their soft edges.                                                                                                                     |
| Nose                      | Output only the nose as drawn, with nothing around it: no skin patch or rectangle behind it.                                                                                     |
| Clothes (front / back)    | Output only the front piece of the `<garment>`: what is in front of the body. Then, separately: only its back piece, the inside and back that show behind the neck and body.     |
| Arm                       | Output only the character's `<right / left>` arm and hand with its sleeve, complete where the body hides it.                                                                     |
| Legwear, shoes, accessory | Output only the `<legwear / shoes / accessory>`, complete where other parts hide it.                                                                                             |

**Eye kit.** NB3 adds pupils and redraws eyelids unless told not to. Use these words as they are:

| Part              | Prompt (after the shared rules)                                                                                                                                                                                                                                  |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Sclera            | Output only the whites of both eyes, complete where the irises cover them. Keep the eye shape and the lid shadow exactly as drawn. Do not draw irises, pupils, lids, or lashes.                                                                                  |
| Iris              | Output only the irises of both eyes as complete shapes, including the top that the upper eyelid hides. Keep their colours, gradient, and highlights exactly as drawn. Do not add pupils or any dark centre that is not in the input. Do not draw lids or lashes. |
| Upper lid, lashes | Output only the upper eyelids, upper lashes, and eyelid crease lines of both eyes exactly as drawn, without the eyebrows. Do not change their shape, thickness, or angle.                                                                                        |
| Lower lashes      | Output only the lower lashes of both eyes exactly as drawn.                                                                                                                                                                                                      |

NB3 draws the iris taller than the lashes cover; that is fine, since the rig clips the iris to the
sclera. Asked for a crease line alone, NB3 returned the eyebrows: keep the crease with the upper lid
and split it off by rows if you need it as its own layer.

**Mouth kit.** A Method A mouth ([rig-patterns.md](rig-patterns.md) §4) needs an open mouth:

- Closed: "Output only the mouth exactly as drawn."
- Open: "Output only this character's mouth opened about halfway, in the same position, style, and
  line colour, with the dark inner cavity."
- Teeth, tongue: "Output only the `<upper teeth / tongue>` of the open mouth."
- Optional AIUEO: one open-mouth request per vowel shape.

Close-up sheets (several features on a square canvas, such as 2048×2048) are fine for mouth and
expression variants: register them with anchors (§3).

### API route: `l2d nb3-parts`

```bash
l2d nb3-parts --plan work/plan.json --source work/source.png --out work/nb3_raw --keychain-service gemini-api-key
```

`plan.json` lists the calls, run one at a time:

```json
[
  {
    "id": "iris",
    "prompt": "Output only the irises of both eyes as complete shapes, …"
  },
  {
    "id": "split",
    "mode": "layers",
    "prompt": "Decompose this image into 5 separate full-canvas registered layers, …"
  },
  {
    "id": "mouth_open",
    "prompt": "Output only this character's mouth opened about halfway, …",
    "refs": ["refs/mouth.png"]
  }
]
```

- `mode: "part"` (default) prepends the shared rules above and asks for a transparent PNG; it
  writes `<id>.png`. `mode: "layers"` sends the prompt as it is, for NB3's own 3–6 layer split
  (layer 0 is the background, empty for a cut-out source); it writes `<id>_<n>.png`. Name every
  layer in the prompt, back to front, as in the example below.
- `refs` are extra images sent after the source, as paths inside the plan file's folder (they are
  uploaded, so paths outside it, including through symlinks, are refused).
- Each call sends the source at 2K with the nearest NB3 aspect ratio. A 1530×2720 source is 9:16,
  and NB3 returns exactly that canvas, registered within 0.2 px. Other sizes get a warning, and
  `nb3-import` stretches the result back.
- The key comes from `GEMINI_API_KEY` or `--keychain-service <name>`; it is never printed, logged, or
  written, and error text is redacted, and redirects are refused so the key header is never resent elsewhere. Requests send `store: false`: by default the API keeps
  requests (with the artwork) for 55 days.
- `calls.jsonl` in `--out` records each call's time, images, usage, and list-price estimate. The run
  stops at the first failed call and prints `--only id,…` to retry the rest; an HTTP 402 means the
  project's prepaid credits are used up.
- Cost at list price (December 2026): each 2K image is $0.05, but thinking at `high` adds more. A
  part call was about $0.13 and 100 s; a 5-layer call was about $0.40 and 250 s.

A layers prompt that worked on a full-body character (IoU 0.9996 after `nb3-import`):

```text
Decompose this image into 5 separate full-canvas registered layers, keeping every element at its
EXACT original pixel coordinates and scale (do not re-center, enlarge, or crop any layer): (1) the
clean, fully inpainted background with the character removed, (2) the long back hair isolated on a
transparent background, complete where the body, face, and front hair hide it, (3) the body with
its clothes, legs, shoes, and tail isolated on a transparent background, complete where the hair
hides it, (4) the face, ears, and neck with the eyes, nose, mouth, and blush isolated on a
transparent background, complete where the front hair hides it, and (5) the front hair (bangs,
hair buns, side hair, and the star hair clip) isolated on a transparent background. Keep the
colours, line weight, and shading exactly as drawn. Add nothing that is not in the input.
```

Layers give the large groups in one call; the eye and mouth kits still need part calls.

## 3. `parts_map.json`

`l2d nb3-sheet` writes `parts_map.template.json` with every input (`psd:<i>` bottom to top, or the
PNG file name), its size, alpha box, and PSD visibility, plus `contact_sheet.png` with the same
keys. Edit the template into `parts_map.json`:

```json
{
  "format": "l2d-nb3-parts",
  "version": 1,
  "name": "echan",
  "canvas": "kareshirt",
  "looks": {
    "kareshirt": { "source": "src/kareshirt.png", "switch_id": 0 },
    "pop": { "source": "src/pop.png", "switch_id": 1 }
  },
  "look_parameter": "ParamOutfit",
  "parts": [
    { "input": "psd:7", "id": "body", "group": "body", "tags": ["body"] },
    {
      "input": "psd:3",
      "id": "hair_back_cap",
      "group": "head/hair",
      "tags": ["hair", "back"],
      "looks": ["kareshirt"]
    },
    { "input": "psd:19", "id": "face", "group": "head/face", "tags": ["face"] },
    {
      "input": "psd:24",
      "id": "eye_white",
      "group": "head/face",
      "tags": ["eye", "white"],
      "split": "lr"
    },
    {
      "input": "opened_mouth.png",
      "id": "mouth_open",
      "group": "head/face",
      "tags": ["mouth", "open"],
      "register": {
        "anchors": {
          "part": [
            [870, 980],
            [1190, 980]
          ],
          "source": [
            [655, 655],
            [795, 655]
          ]
        }
      },
      "reproject": false,
      "check": false
    }
  ]
}
```

- `parts` is in painter order, back to front. `id` uses letters, digits, and `_`.
- Look sources are paths relative to the map file. All must have the size of the `canvas` look.
- `looks` on a part lists the looks it belongs to (default: all). A part in one look becomes a
  `switch` variant on `look_parameter` with that look's `switch_id`; a part in two of three looks
  is written once per look as `id-look` (PSD2Live layer ids allow letters, digits, and `_.:#-`).
- `register`: `"canvas"` (default, §4), `"none"` (the input is already on the layout canvas), or
  `{"anchors": …}`: two points on the part and the same two points on the source, such as the eye
  centres read off the contact sheet.
- `split: "lr"` cuts a bilateral layer at the face midline into `<id>_r` (the character's right,
  the image's left) and `<id>_l`, adding the tags `right` and `left`. The midline is the centre
  of the first part tagged `face`, or `face_midline_x` at the top level.
- `check: false`: the part is not in the source (an open mouth, a closed eye). It is registered and
  written, but left out of the look composite, the occluders, colour match, re-projection, and
  every check. `reproject: false` keeps the part's own pixels on a part that is checked: no colour
  match and no re-projection. Set it on translucent overlays such as blush (the source pixel there
  already holds the overlay over the face, so re-projecting it applies the overlay twice), and on
  parts shared by looks whose sources differ, to keep one drawing in every look.
- `layout: false`: the opposite. The part is in the source and covers what is under it, but is not
  written to `layout.json`. A Method A mouth needs both: the closed mouth with `layout: false` (so
  the face base under it keeps NB3's skin instead of a re-projected closed mouth), and the open
  mouth, tagged `["mouth", "open"]`, with `check: false` and `reproject: false`. Anything else
  drawn on the closed-mouth layer (a dot under the nose, say) goes with it.
- `variant` passes a layout variant through to every layer of the part: an expression or prop
  switch such as `{"type": "switch", "parameter": "ParamEyeExpr", "switch_id": 1}` on an
  expression sheet's eyes, and `switch_id: 0` on the live eyes, brows, and mouth it replaces
  ([rig-patterns.md](rig-patterns.md) §3). Only parts in every look take one: a part in some
  looks already switches on `look_parameter`.
- `tags` and `group` pass through to `layout.json` ([PSD2Live semantic tags](https://github.com/tsunehimatoi/psd2live/blob/master/docs/en/spec/PSD_LAYER_SPEC.md#semantic-tags)).
  For NB3 sets: `["ear"]`, `["tail"]`, `["face", "detail"]` (blush), `["neck", "accessory"]`
  (choker), `["hair", "back"]` (back hair, cap, twin tails), `["hair", "front"]` (bangs, side
  locks), `["arm"]`, `["top"]`, `["bottom"]`, `["leg"]`, `["foot"]`; split bilateral layers with
  `split: "lr"`. A bare base body has no generator tag: use a user tag such as `["body"]`.

## 4. `l2d nb3-import`

```bash
l2d nb3-import "<work>/nb3_raw" "<work>/face_sheets" --map "<work>/parts_map.json" -o "<work>/layout"
```

Pass every PSD and PNG folder that holds the map's inputs; a key found in two of them is an error.

1. **Registration.** NB3 returns a slightly different canvas (1504×2695 for a 1530×2720 source).
   Each `canvas` part is stretched to the layout canvas, then refined with an OpenCV ECC affine on
   the pixels where the part and its look source are both opaque. The refine is kept only if the
   matching share rises by at least 0.5 points, scale stays within ±3%, rotation and shear stay
   under 1°, and the part moves less than 2% of the canvas. A rejected part takes the median
   accepted refine of its raw canvas size (one PSD, or PNGs of one size), unless that lowers its
   match below the plain stretch.
2. **Visible pixels.** Per look, a part's visible pixels are those no later checked part of that
   look covers (alpha > 0.1).
3. **Colour match** (`--no-color-match` to skip). A per-channel gain and offset fitted on the
   visible pixels, applied to the whole part, so hidden areas match the re-projected ones. The gain
   is held to 0.8–1.25; the fit is skipped under 2,000 visible pixels.
4. **Re-projection.** The look source's pixels replace NB3's on every visible pixel, feathered only
   towards occluders, so outlines and eyes come from the source. A part in several looks is
   re-projected for each, the `canvas` look last.
5. **Checks** in `import_report.json`. The import exits 1 when a look's alpha IoU against its
   source is under `--min-look-iou` (0.98), or a visible part matches under `--min-part-match`
   (0.80) before re-projection. Exit 2 is a bad map or input.

Outputs: `layout.json`, `parts/<nn>_<id>.png` (cropped with 8 px padding), `import_report.json`,
`qa/look_<name>.png` (source | composite | difference), and `qa/parts_sheet.png`.

| Report entry                                  | Meaning and fix                                                                                                            |
| --------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| `look <name>: alpha IoU … is under 0.98`      | A part is missing or misplaced. The red areas in `qa/look_<name>.png` show where: add the part, or fix its `register`.     |
| `part <id>: … match before re-projection`     | NB3 redrew the part. Generate it again with the §2 prompt; for eyes, check the no-pupil wording.                           |
| `registration.method: "resize"` with `reason` | The ECC refine was rejected and no group refine helped. Fine when the match is high; otherwise give the part anchors.      |
| flag `tiny-visible`                           | Under 1% of the part is visible, so re-projection does little: review its hidden drawing in `qa/parts_sheet.png`.          |
| flag `opaque-rect`                            | A small, almost fully opaque box, such as a nose on a skin patch. Generate it again with "nothing around it".              |
| flag `unused-input: <key>`                    | An input no part maps. Map it or ignore it.                                                                                |
| warning `… crosses the face midline`          | `split: "lr"` cut one connected piece in two (a fringe across the face). Remove the split or use a separate part per side. |

Re-projection copies whatever the source shows. If a part is missing from the map (ears, say),
its source pixels land on the part below it; the IoU check catches this.

## 5. Looks in the Viewer

Every look needs its own source (step 1), at the size of the `canvas` look. If Flow shifted the
character between looks, the shared parts fail the IoU check on that look: register that look's
source to the canvas look first.

Show the looks in the viewer as an exclusive toggle row on `look_parameter`
([web-qa-and-video.md](web-qa-and-video.md) §1):

```json
"toggles": [
  { "id": "look_pop", "label": "Pop", "parameter": "ParamOutfit", "on_value": 1, "off_value": 0, "exclusive_group": "look" }
]
```

## 6. Credits, Data, and Rights

- The approach was inspired by [liven](https://github.com/nakatsuka-k/liven) (MIT),
  [nano-live2d-studio](https://github.com/Return7-T/nano-live2d-studio) (MIT), and Keshin2D
  Unlimited's partsgen (MIT). The prompt wording here is our own. LangCore (AGPL-3.0) is not used.
- The artwork is uploaded to Google, and NB3 outputs carry a SynthID watermark. Ask the user before
  uploading, and make sure they hold the rights to the artwork.
