"""nb3_parts: import Nano Banana 3 (NB3) parts into a psd2live-layout manifest (Case 3).

Subcommands, reached through ``live2d_pipeline.py`` (the ``l2d`` helper in SKILL.md):
  nb3-sheet   List the parts in a PSD or a folder of PNGs, render a labelled contact sheet, and
              write a ``parts_map.template.json`` for the agent to fill in.

The parts map (format ``l2d-nb3-parts``, version 1) names each part, sets its painter order,
the looks (outfits or hair styles) it belongs to, and how it is registered onto the source.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw

import live2d_pipeline as lp

FORMAT = "l2d-nb3-parts"
VERSION = 1
ID_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
PSD_INPUT_RE = re.compile(r"^psd:(\d+)$")
ALPHA_EMPTY = 16
SHEET_LABEL_H = 18

# Registration (design §4). "Matching" = mean |RGB| difference under 16/255 where both are opaque.
ALPHA_OPAQUE = 229  # alpha > 0.9
MATCH_TOL = 16
ECC_MIN_PIXELS = 1000
ECC_CRITERIA = (3, 200, 1e-6)  # cv2.TERM_CRITERIA_EPS | COUNT, iterations, epsilon
REFINE_MIN_GAIN = 0.005  # +0.5 points of matching share
REFINE_MAX_SCALE = 0.03
REFINE_MAX_ANGLE_DEG = 1.0
REFINE_MAX_SHIFT = 0.02  # of the canvas width / height
AREA_PREFILTER_BELOW = 0.75  # pre-shrink with INTER_AREA when a warp scales below this
_EPS = 1e-9

_TOP_KEYS = {"format", "version", "name", "canvas", "looks", "look_parameter", "face_midline_x", "parts", "inputs"}
_LOOK_KEYS = {"source", "switch_id"}
_PART_KEYS = {"input", "id", "group", "tags", "looks", "register", "split", "reproject", "check"}


@dataclass
class RawInput:
    """One raw NB3 layer: a PSD layer on the PSD canvas, or one PNG on its own canvas."""

    key: str
    name: str
    image: np.ndarray
    visible: bool

    @property
    def size(self) -> tuple[int, int]:
        return (int(self.image.shape[1]), int(self.image.shape[0]))

    @property
    def bbox(self) -> tuple[int, int, int, int] | None:
        ys, xs = np.nonzero(self.image[:, :, 3] > ALPHA_EMPTY)
        if len(xs) == 0:
            return None
        return (int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1)


# ----------------------------------------------------------------------------- parts map


def _fail(where: str, msg: str) -> None:
    raise ValueError(f"parts map {where}: {msg}")


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _check_keys(obj: dict[str, Any], allowed: set[str], where: str) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        _fail(where, f"unknown key(s) {extra}")


def _parse_points(raw: Any, where: str) -> list[tuple[float, float]]:
    if not isinstance(raw, list) or len(raw) != 2:
        _fail(where, "anchors need exactly two [x, y] points")
    points: list[tuple[float, float]] = []
    for pt in raw:
        if not isinstance(pt, list) or len(pt) != 2 or not all(_is_number(c) for c in pt):
            _fail(where, "anchors need exactly two [x, y] points")
        points.append((float(pt[0]), float(pt[1])))
    if points[0] == points[1]:
        _fail(where, "anchor points must be distinct")
    return points


def _parse_register(raw: Any, where: str) -> Any:
    if raw in ("canvas", "none"):
        return raw
    if not isinstance(raw, dict) or set(raw) != {"anchors"}:
        _fail(where, 'must be "canvas", "none", or {"anchors": {...}}')
    anchors = raw["anchors"]
    if not isinstance(anchors, dict) or set(anchors) != {"part", "source"}:
        _fail(where, 'anchors must hold "part" and "source" point lists')
    return {
        "anchors": {
            "part": _parse_points(anchors["part"], f"{where}.anchors.part"),
            "source": _parse_points(anchors["source"], f"{where}.anchors.source"),
        }
    }


def _parse_input(raw: Any, where: str) -> str:
    if not isinstance(raw, str) or not raw:
        _fail(where, 'must be "psd:<index>" or a PNG path inside the raw folder')
    if raw.startswith("psd:"):
        if not PSD_INPUT_RE.match(raw):
            _fail(where, 'must be "psd:<index>" with a number')
        return raw
    pure = PurePosixPath(raw.replace("\\", "/"))
    if pure.is_absolute() or ".." in pure.parts or re.match(r"^[A-Za-z]:", raw):
        _fail(where, "must be a relative path inside the raw folder")
    return raw


def _parse_part(raw: Any, i: int, looks: dict[str, Any], seen: set[str]) -> dict[str, Any]:
    where = f"parts[{i}]"
    if not isinstance(raw, dict):
        _fail(where, "must be an object")
    _check_keys(raw, _PART_KEYS, where)
    part_id = raw.get("id")
    if not isinstance(part_id, str) or not ID_RE.match(part_id):
        _fail(f"{where}.id", "must start with a letter and use only letters, digits and _")
    if part_id in seen:
        _fail(f"{where}.id", f"duplicate id {part_id!r}")
    seen.add(part_id)
    group = raw.get("group", "")
    if not isinstance(group, str):
        _fail(f"{where}.group", "must be a string")
    tags = raw.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        _fail(f"{where}.tags", "must be a list of strings")
    part_looks = raw.get("looks")
    if part_looks is not None:
        if not isinstance(part_looks, list) or not part_looks or not all(isinstance(x, str) for x in part_looks):
            _fail(f"{where}.looks", "must be a non-empty list of look names")
        unknown = [x for x in part_looks if x not in looks]
        if unknown:
            _fail(f"{where}.looks", f"unknown look(s) {unknown}")
        if len(set(part_looks)) != len(part_looks):
            _fail(f"{where}.looks", "duplicate look")
    split = raw.get("split")
    if split not in (None, "lr"):
        _fail(f"{where}.split", 'must be "lr" or absent')
    flags = {}
    for key in ("reproject", "check"):
        val = raw.get(key, True)
        if not isinstance(val, bool):
            _fail(f"{where}.{key}", "must be true or false")
        flags[key] = val
    return {
        "input": _parse_input(raw.get("input"), f"{where}.input"),
        "id": part_id,
        "group": group,
        "tags": list(tags),
        "looks": list(part_looks) if part_looks is not None else None,
        "register": _parse_register(raw.get("register", "canvas"), f"{where}.register"),
        "split": split,
        "reproject": flags["reproject"],
        "check": flags["check"],
    }


def _parse_looks(raw: Any, base: Path) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict) or not raw:
        _fail("looks", "must be a non-empty object of look name -> {source, switch_id}")
    looks: dict[str, dict[str, Any]] = {}
    used_ids: set[int] = set()
    for name, look in raw.items():
        if not ID_RE.match(name):
            _fail("looks", f"invalid look name {name!r}")
        where = f"looks.{name}"
        if not isinstance(look, dict):
            _fail(where, "must be an object")
        _check_keys(look, _LOOK_KEYS, where)
        source = look.get("source")
        if not isinstance(source, str) or not source:
            _fail(f"{where}.source", "must be a path string")
        switch_id = look.get("switch_id")
        if not isinstance(switch_id, int) or isinstance(switch_id, bool) or switch_id < 0:
            _fail(f"{where}.switch_id", "must be a non-negative integer")
        if switch_id in used_ids:
            _fail(f"{where}.switch_id", f"switch_id {switch_id} is used twice")
        used_ids.add(switch_id)
        src_path = (base / source).resolve()
        if not src_path.is_file():
            _fail(f"{where}.source", f"file not found: {src_path}")
        looks[name] = {"source": src_path, "switch_id": switch_id}
    return looks


def load_parts_map(path: Path) -> dict[str, Any]:
    """Read and validate a parts map; fill defaults; resolve look sources next to the map file."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"parts map is not valid JSON: {exc}") from exc
    if not isinstance(data, dict):
        _fail("root", "must be a JSON object")
    _check_keys(data, _TOP_KEYS, "root")
    if data.get("format") != FORMAT:
        _fail("format", f"must be {FORMAT!r}")
    if data.get("version") != VERSION:
        _fail("version", f"must be {VERSION}")
    name = data.get("name")
    if not isinstance(name, str) or not name:
        _fail("name", "must be a non-empty string")
    looks = _parse_looks(data.get("looks"), Path(path).resolve().parent)
    canvas = data.get("canvas")
    if canvas not in looks:
        _fail("canvas", f"must name one of the looks {sorted(looks)}")
    look_parameter = data.get("look_parameter", "ParamOutfit")
    if not isinstance(look_parameter, str) or not ID_RE.match(look_parameter):
        _fail("look_parameter", "must be a parameter id such as ParamOutfit")
    midline = data.get("face_midline_x")
    if midline is not None and not _is_number(midline):
        _fail("face_midline_x", "must be a number")
    with Image.open(looks[canvas]["source"]) as img:
        canvas_size = img.size
    for look_name, look in looks.items():
        with Image.open(look["source"]) as img:
            if img.size != canvas_size:
                _fail(f"looks.{look_name}.source", f"size {img.size} differs from the canvas size {canvas_size}")
    raw_parts = data.get("parts")
    if not isinstance(raw_parts, list) or not raw_parts:
        _fail("parts", "must be a non-empty list in painter order (back to front)")
    seen: set[str] = set()
    parts = [_parse_part(p, i, looks, seen) for i, p in enumerate(raw_parts)]
    return {
        "name": name,
        "canvas": canvas,
        "canvas_size": canvas_size,
        "looks": looks,
        "look_parameter": look_parameter,
        "face_midline_x": float(midline) if midline is not None else None,
        "parts": parts,
    }


# ----------------------------------------------------------------------------- raw inputs


def _psd_inputs(psd: Any) -> list[RawInput]:
    w, h = int(psd.width), int(psd.height)
    out: list[RawInput] = []
    for layer in psd.descendants():
        if layer.is_group():
            continue
        canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        img = layer.topil()
        if img is not None:
            canvas.paste(img.convert("RGBA"), (int(layer.left), int(layer.top)))
        out.append(RawInput(f"psd:{len(out)}", str(layer.name), np.array(canvas), bool(layer.is_visible())))
    return out


def list_raw_inputs(raw: Path, *, psd_loader: Callable[[Path], Any] | None = None) -> list[RawInput]:
    """Raw NB3 layers: PSD pixel layers bottom to top (``psd:<i>``), or a folder's PNGs by name."""
    raw = Path(raw)
    if raw.is_file() and raw.suffix.lower() == ".psd":
        loader = psd_loader or lp._default_psd_loader
        inputs = _psd_inputs(loader(raw))
        if not inputs:
            raise ValueError(f"{raw} has no layers")
        return inputs
    if raw.is_dir():
        files = sorted(p for p in raw.iterdir() if p.is_file() and p.suffix.lower() == ".png")
        if not files:
            raise ValueError(f"{raw} has no PNG files")
        out = []
        for f in files:
            with Image.open(f) as img:
                out.append(RawInput(f.name, f.stem, np.array(img.convert("RGBA")), True))
        return out
    raise ValueError(f"{raw} must be a PSD file or a folder of PNG files")


def resolve_inputs(pm: dict[str, Any], inputs: list[RawInput]) -> tuple[dict[str, RawInput], list[str]]:
    """Map each part id to its raw input; also list non-empty inputs no part uses."""
    by_key = {i.key: i for i in inputs}
    mapping: dict[str, RawInput] = {}
    for part in pm["parts"]:
        found = by_key.get(part["input"])
        if found is None:
            raise ValueError(f"part {part['id']!r}: input {part['input']!r} is not in the raw folder or PSD")
        mapping[part["id"]] = found
    used = {p["input"] for p in pm["parts"]}
    unused = [i.key for i in inputs if i.key not in used and i.bbox is not None]
    return mapping, unused


# ----------------------------------------------------------------------------- registration
#
# Every transform is a 2x3 affine from raw part pixels to layout canvas pixels (pixel centres at
# integer coordinates, as in cv2.warpAffine). Parts are warped once, with the composed matrix.


class RefineError(Exception):
    """The ECC refinement could not run or did not converge."""


@dataclass
class Registration:
    """How one part was placed on the layout canvas (design §4)."""

    method: str  # ecc | group | resize | anchors | none
    matrix: np.ndarray
    group: str | None = None
    match_resize: float | None = None
    match: float | None = None
    refine: dict[str, Any] | None = None
    reason: str | None = None

    def report(self) -> dict[str, Any]:
        def r(v: float | None) -> float | None:
            return None if v is None else round(float(v), 4)

        return {
            "method": self.method,
            "matrix": [[round(float(v), 5) for v in row] for row in self.matrix],
            "group": self.group,
            "match_resize": r(self.match_resize),
            "match": r(self.match),
            "refine": self.refine,
            "reason": self.reason,
        }


def _cv2() -> Any:
    try:
        return importlib.import_module("cv2")
    except ImportError as exc:
        raise ValueError(
            "OpenCV is missing: run through the l2d helper, which pins opencv-python-headless (SKILL.md)"
        ) from exc


def _to3(m: np.ndarray) -> np.ndarray:
    return np.vstack([np.asarray(m, np.float64), [0.0, 0.0, 1.0]])


def compose_affine(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """The affine that applies ``b`` first, then ``a``."""
    return (_to3(a) @ _to3(b))[:2]


def invert_affine(m: np.ndarray) -> np.ndarray:
    return np.linalg.inv(_to3(m))[:2]


def resize_matrix(src_size: tuple[int, int], dst_size: tuple[int, int]) -> np.ndarray:
    """Stretch one canvas onto another (axes scale independently), like ``cv2.resize``."""
    sx, sy = dst_size[0] / src_size[0], dst_size[1] / src_size[1]
    return np.array([[sx, 0.0, 0.5 * (sx - 1)], [0.0, sy, 0.5 * (sy - 1)]])


def similarity_from_anchors(
    part_pts: list[tuple[float, float]], source_pts: list[tuple[float, float]]
) -> np.ndarray:
    """The similarity (scale, rotation, shift) that maps two part points onto two source points."""
    p1, p2 = complex(*part_pts[0]), complex(*part_pts[1])
    q1, q2 = complex(*source_pts[0]), complex(*source_pts[1])
    z = (q2 - q1) / (p2 - p1)
    t = q1 - z * p1
    return np.array([[z.real, -z.imag, t.real], [z.imag, z.real, t.imag]])


def warp_rgba(image: np.ndarray, matrix: np.ndarray, canvas_size: tuple[int, int]) -> np.ndarray:
    """Warp an RGBA image onto a canvas with premultiplied alpha (no colour fringes)."""
    cv2 = _cv2()
    m = np.asarray(matrix, np.float64)
    img = image.astype(np.float32)
    pre = np.concatenate([img[..., :3] * (img[..., 3:4] / 255.0), img[..., 3:4]], axis=-1)
    scale = math.sqrt(abs(float(np.linalg.det(m[:, :2]))))
    if scale < AREA_PREFILTER_BELOW:
        h, w = image.shape[:2]
        small = (max(1, round(w * scale)), max(1, round(h * scale)))
        pre = cv2.resize(pre, small, interpolation=cv2.INTER_AREA)
        m = compose_affine(m, resize_matrix(small, (w, h)))
    out = cv2.warpAffine(
        pre, m, tuple(canvas_size), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=0
    )
    alpha = np.clip(out[..., 3], 0.0, 255.0)
    rgb = np.clip(out[..., :3], 0.0, alpha[..., None])
    safe = np.where(alpha > 0, alpha, 1.0)[..., None]
    rgb = np.where(alpha[..., None] > 0, rgb * 255.0 / safe, 0.0)
    return np.round(np.concatenate([rgb, alpha[..., None]], axis=-1)).astype(np.uint8)


def match_share(part: np.ndarray, source: np.ndarray) -> tuple[float, int]:
    """Share of pixels within 16/255 mean RGB of the source, where both are opaque; and their count."""
    both = (part[..., 3] > ALPHA_OPAQUE) & (source[..., 3] > ALPHA_OPAQUE)
    n = int(both.sum())
    if n == 0:
        return 0.0, 0
    diff = np.abs(part[..., :3].astype(np.int16) - source[..., :3].astype(np.int16)).mean(axis=-1)
    return float((diff[both] < MATCH_TOL).mean()), n


def describe_refine(refine: np.ndarray, centre: tuple[float, float]) -> dict[str, Any]:
    """Split a refine affine into axis scales, rotation, shear, and the shift of ``centre``."""
    (a, b, tx), (c, d, ty) = np.asarray(refine, np.float64).tolist()
    sx = math.hypot(a, c)
    sy = (a * d - b * c) / sx
    m = (a * b + c * d) / sx
    cx, cy = centre
    return {
        "scale": [round(sx, 6), round(sy, 6)],
        "rotation_deg": round(math.degrees(math.atan2(c, a)), 6),
        "shear_deg": round(math.degrees(math.atan2(m, sy)), 6),
        "shift": [round(a * cx + b * cy + tx - cx, 4), round(c * cx + d * cy + ty - cy, 4)],
    }


def refine_rejection(desc: dict[str, Any], gain: float, canvas_size: tuple[int, int]) -> str | None:
    """Why an ECC refine is rejected (design §4 acceptance rules), or None when it is kept."""
    sx, sy = desc["scale"]
    if max(abs(sx - 1), abs(sy - 1)) > REFINE_MAX_SCALE + _EPS:
        return f"scale {sx:.4f} x {sy:.4f} is beyond ±{REFINE_MAX_SCALE:.0%}"
    if abs(desc["rotation_deg"]) >= REFINE_MAX_ANGLE_DEG:
        return f"rotation {desc['rotation_deg']:.2f}° is not under {REFINE_MAX_ANGLE_DEG:g}°"
    if abs(desc["shear_deg"]) >= REFINE_MAX_ANGLE_DEG:
        return f"shear {desc['shear_deg']:.2f}° is not under {REFINE_MAX_ANGLE_DEG:g}°"
    dx, dy = desc["shift"]
    if abs(dx) >= REFINE_MAX_SHIFT * canvas_size[0] or abs(dy) >= REFINE_MAX_SHIFT * canvas_size[1]:
        return f"shift ({dx:.1f}, {dy:.1f}) px is not under {REFINE_MAX_SHIFT:.0%} of the canvas"
    if gain < REFINE_MIN_GAIN - _EPS:
        return f"match gain {gain * 100:+.2f} points is under {REFINE_MIN_GAIN * 100:g}"
    return None


def ecc_refine(part: np.ndarray, source: np.ndarray, *, min_pixels: int = ECC_MIN_PIXELS) -> np.ndarray:
    """ECC affine (part -> source, canvas pixels) on the pixels where both are opaque.

    Runs on the overlap's bounding box, padded by the largest accepted shift, to stay fast on
    full-size canvases.
    """
    cv2 = _cv2()
    mask = (part[..., 3] > ALPHA_OPAQUE) & (source[..., 3] > ALPHA_OPAQUE)
    n = int(mask.sum())
    if n < min_pixels:
        raise RefineError(f"too few overlapping opaque pixels ({n} < {min_pixels})")
    h, w = mask.shape
    pad = math.ceil(REFINE_MAX_SHIFT * max(w, h))
    ys, xs = np.nonzero(mask)
    x0, y0 = max(0, int(xs.min()) - pad), max(0, int(ys.min()) - pad)
    x1, y1 = min(w, int(xs.max()) + 1 + pad), min(h, int(ys.max()) + 1 + pad)

    def gray(img: np.ndarray) -> np.ndarray:
        rgb = np.ascontiguousarray(img[y0:y1, x0:x1, :3])
        return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0

    warp = np.eye(2, 3, dtype=np.float32)
    crop_mask = np.ascontiguousarray(mask[y0:y1, x0:x1].astype(np.uint8))
    try:
        _, warp = cv2.findTransformECC(
            gray(source), gray(part), warp, cv2.MOTION_AFFINE, ECC_CRITERIA, crop_mask, 5
        )
    except cv2.error as exc:
        raise RefineError("ECC did not converge") from exc
    # ECC maps template (source) crop pixels to input (part) crop pixels; move to canvas pixels.
    shift, back = np.array([[1.0, 0, x0], [0, 1.0, y0]]), np.array([[1.0, 0, -x0], [0, 1.0, -y0]])
    return invert_affine(compose_affine(shift, compose_affine(warp, back)))


def _register_look(pm: dict[str, Any], part: dict[str, Any]) -> str:
    looks = part["looks"]
    return pm["canvas"] if looks is None or pm["canvas"] in looks else looks[0]


def _bbox_centre(img: np.ndarray, canvas_size: tuple[int, int]) -> tuple[float, float]:
    ys, xs = np.nonzero(img[..., 3] > ALPHA_EMPTY)
    if len(xs) == 0:
        return (canvas_size[0] / 2, canvas_size[1] / 2)
    return (float(xs.min() + xs.max()) / 2, float(ys.min() + ys.max()) / 2)


def register_parts(
    pm: dict[str, Any],
    mapping: dict[str, RawInput],
    sources: dict[str, np.ndarray],
    *,
    ecc: Callable[[np.ndarray, np.ndarray], np.ndarray] | None = None,
) -> dict[str, Registration]:
    """Place every part on the layout canvas (design §4); ``sources`` maps look -> RGBA array.

    ``canvas`` parts: resize the raw canvas, refine with ECC, keep the refine only if it passes
    the acceptance rules; rejected parts take the median accepted refine of their raw canvas
    size, unless that lowers their match below the plain resize. ``anchors`` parts get a
    two-point similarity; ``none`` parts are used as they are.
    """
    ecc = ecc or ecc_refine
    canvas = tuple(pm["canvas_size"])
    regs: dict[str, Registration] = {}
    accepted: dict[str, list[np.ndarray]] = {}
    for part in pm["parts"]:
        raw = mapping[part["id"]]
        source = sources[_register_look(pm, part)]
        how = part["register"]
        if how == "none":
            if raw.size != canvas:
                raise ValueError(
                    f"part {part['id']!r}: register \"none\" needs the canvas size {canvas}, got {raw.size}"
                )
            regs[part["id"]] = Registration("none", np.eye(2, 3), match=match_share(raw.image, source)[0])
            continue
        if isinstance(how, dict):
            m = similarity_from_anchors(how["anchors"]["part"], how["anchors"]["source"])
            regs[part["id"]] = Registration("anchors", m, match=match_share(warp_rgba(raw.image, m, canvas), source)[0])
            continue
        resize = resize_matrix(raw.size, canvas)
        on_canvas = warp_rgba(raw.image, resize, canvas)
        before = match_share(on_canvas, source)[0]
        reg = Registration("resize", resize, group=f"{raw.size[0]}x{raw.size[1]}", match_resize=before, match=before)
        try:
            refine = ecc(on_canvas, source)
        except RefineError as exc:
            reg.reason = str(exc)
        else:
            m = compose_affine(refine, resize)
            after = match_share(warp_rgba(raw.image, m, canvas), source)[0]
            reg.refine = describe_refine(refine, _bbox_centre(on_canvas, canvas))
            reg.reason = refine_rejection(reg.refine, after - before, canvas)
            if reg.reason is None:
                reg.method, reg.matrix, reg.match = "ecc", m, after
                accepted.setdefault(reg.group, []).append(refine)
        regs[part["id"]] = reg
    for part in pm["parts"]:
        reg = regs[part["id"]]
        if reg.method == "resize" and reg.group in accepted:
            m = compose_affine(np.median(np.stack(accepted[reg.group]), axis=0), reg.matrix)
            source = sources[_register_look(pm, part)]
            match = match_share(warp_rgba(mapping[part["id"]].image, m, canvas), source)[0]
            if match >= reg.match_resize:
                reg.method, reg.matrix, reg.match = "group", m, match
            else:  # separate NB3 calls drift differently; never make a part worse than the resize
                reg.reason += f"; group median lowers the match to {match * 100:.1f}%"
    return regs


# ----------------------------------------------------------------------------- template and sheet


def _template_id(raw: RawInput, taken: set[str]) -> str:
    stem = lp.sanitize_layer_stem(raw.name, fallback="").replace("-", "_")
    if not stem:
        stem = "part_" + raw.key.split(":")[-1].split(".")[0]
    elif not stem[0].isalpha():
        stem = "p_" + stem
    candidate, n = stem, 2
    while candidate in taken:
        candidate, n = f"{stem}_{n}", n + 1
    taken.add(candidate)
    return candidate


def build_template(inputs: list[RawInput], name: str) -> dict[str, Any]:
    """A parts map skeleton: every input listed under ``inputs``, every non-empty one as a part."""
    taken: set[str] = set()
    parts = [
        {"input": i.key, "id": _template_id(i, taken), "group": "", "tags": []} for i in inputs if i.bbox is not None
    ]
    return {
        "format": FORMAT,
        "version": VERSION,
        "name": name,
        "canvas": "default",
        "looks": {"default": {"source": "source.png", "switch_id": 0}},
        "look_parameter": "ParamOutfit",
        "inputs": [
            {
                "input": i.key,
                "name": i.name,
                "size": list(i.size),
                "bbox": list(i.bbox) if i.bbox is not None else None,
                "visible": i.visible,
            }
            for i in inputs
        ],
        "parts": parts,
    }


def render_contact_sheet(inputs: list[RawInput], out_png: Path, *, cols: int = 8, tile_h: int = 340) -> Path:
    """Each input scaled to ``tile_h`` on a checkerboard, labelled with its key, name and visibility."""
    tw = max(1, round(inputs[0].size[0] * tile_h / inputs[0].size[1]))
    rows = (len(inputs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * tw, rows * (tile_h + SHEET_LABEL_H)), (40, 40, 40))
    yy, xx = np.mgrid[0:tile_h, 0:tw]
    checker = np.where(((yy // 10 + xx // 10) % 2) == 0, 200, 150).astype(np.uint8)
    checker_img = Image.fromarray(np.stack([checker] * 3, axis=-1)).convert("RGBA")
    draw = ImageDraw.Draw(sheet)
    for n, raw in enumerate(inputs):
        tile = checker_img.copy()
        tile.alpha_composite(Image.fromarray(raw.image).resize((tw, tile_h), Image.LANCZOS))
        x, y = (n % cols) * tw, (n // cols) * (tile_h + SHEET_LABEL_H)
        sheet.paste(tile.convert("RGB"), (x, y + SHEET_LABEL_H))
        draw.text((x + 3, y + 3), f"{raw.key} {raw.name} {'V' if raw.visible else 'hidden'}", fill=(255, 255, 255))
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_png)
    return out_png


# ----------------------------------------------------------------------------- CLI


def add_subcommands(sub: Any) -> None:
    p_sheet = sub.add_parser("nb3-sheet", help="Contact sheet + parts_map template for NB3 parts (PSD or PNG folder)")
    p_sheet.add_argument("raw", type=Path, help="NB3 parts: a PSD file or a folder of PNGs")
    p_sheet.add_argument("-o", "--out", type=Path, required=True)
    p_sheet.add_argument("--name", default="model")


def run(args: argparse.Namespace) -> int:
    """Run an ``nb3-*`` subcommand; errors are raised as ValueError / FileNotFoundError."""
    inputs = list_raw_inputs(args.raw)
    args.out.mkdir(parents=True, exist_ok=True)
    sheet = render_contact_sheet(inputs, args.out / "contact_sheet.png")
    template = args.out / "parts_map.template.json"
    template.write_text(json.dumps(build_template(inputs, args.name), indent=2, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps({"inputs": len(inputs), "sheet": str(sheet), "template": str(template)}, ensure_ascii=False))
    return 0
