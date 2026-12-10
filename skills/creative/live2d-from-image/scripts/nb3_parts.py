"""nb3_parts: import Nano Banana 3 (NB3) parts into a psd2live-layout manifest (Case 3).

Subcommands, reached through ``live2d_pipeline.py`` (the ``l2d`` helper in SKILL.md):
  nb3-sheet   List the parts in a PSD or a folder of PNGs, render a labelled contact sheet, and
              write a ``parts_map.template.json`` for the agent to fill in.
  nb3-import  Register the parts onto the look sources, colour-match and re-project them, check
              them, and write ``layout.json``, ``parts/``, ``import_report.json`` and ``qa/``.
  nb3-parts   Generate parts with the Gemini API (Interactions, ``gemini-nano-banana-3``) from a
              plan of prompts, one call at a time, into a folder ``nb3-import`` reads.

The parts map (format ``l2d-nb3-parts``, version 1) names each part, sets its painter order,
the looks (outfits or hair styles) it belongs to, and how it is registered onto the source.
"""

from __future__ import annotations

import argparse
import base64
import http.client
import importlib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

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

# Import (design §5).
VISIBLE_ALPHA = 25  # alpha > 0.1: a pixel a later part covers, or a visible pixel
IOU_ALPHA = 127
COLOUR_MIN_PIXELS = 2000
COLOUR_GAIN_RANGE = (0.8, 1.25)  # NB3 drift is 6-9/255 MAE; far gains come from outliers on narrow colours
CROP_PAD = 8
MIN_LOOK_IOU = 0.98
MIN_PART_MATCH = 0.80
TINY_VISIBLE = 0.01
OPAQUE_RECT_FILL = 0.95
OPAQUE_RECT_MAX_AREA = 0.02
REPROJECT_DILATE = 3
REPROJECT_FEATHER = 1.5
QA_PANEL_H = 1000

_TOP_KEYS = {"format", "version", "name", "canvas", "looks", "look_parameter", "face_midline_x", "parts", "inputs"}
_LOOK_KEYS = {"source", "switch_id"}
_PART_KEYS = {"input", "id", "group", "tags", "looks", "register", "split", "reproject", "check", "layout", "variant"}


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


def _parse_variant(raw: Any, where: str, in_every_look: bool) -> dict[str, Any] | None:
    """An optional layout variant (expression or prop switch) for a part that is in every look."""
    if raw is None:
        return None
    if not isinstance(raw, dict) or raw.get("type") not in ("switch", "toggle"):
        _fail(where, 'must be {"type": "switch" | "toggle", "parameter": …}')
    _check_keys(raw, {"type", "parameter", "switch_id"}, where)
    if not isinstance(raw.get("parameter"), str) or not ID_RE.match(raw["parameter"]):
        _fail(f"{where}.parameter", "must be a parameter id such as ParamEyeExpr")
    switch_id = raw.get("switch_id")
    if raw["type"] == "switch" and (not isinstance(switch_id, int) or isinstance(switch_id, bool) or switch_id < 0):
        _fail(f"{where}.switch_id", "a switch needs an integer switch_id >= 0")
    if raw["type"] == "toggle" and "switch_id" in raw:
        _fail(f"{where}.switch_id", "a toggle takes no switch_id")
    if not in_every_look:
        _fail(where, "needs a part in every look (a part in some looks already switches on the look parameter)")
    return dict(raw)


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
    for key in ("reproject", "check", "layout"):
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
        "layout": flags["layout"],
        "variant": _parse_variant(raw.get("variant"), f"{where}.variant",
                                  part_looks is None or set(part_looks) == set(looks)),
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
    if not isinstance(canvas, str) or canvas not in looks:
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


# ----------------------------------------------------------------------------- import (design §5)
#
# Each part is warped onto the layout canvas and kept as an RGBA crop. Per look, a part's
# occluder is everything later parts of that look cover; its visible pixels are the rest.
# Parts with ``check: false`` (such as an open mouth the source does not show) are not in the
# source, so they are left out of the look composites, the occluders, and every check. Parts with
# ``layout: false`` (a closed mouth that a live open mouth replaces) are the opposite: they are in
# the source and cover what is under them, but are not written to layout.json.


@dataclass
class Placed:
    """One part on the layout canvas: an RGBA crop at ``box`` (x0, y0, x1, y1)."""

    part: dict[str, Any]
    looks: list[str]
    box: tuple[int, int, int, int]
    image: np.ndarray
    occluders: dict[str, np.ndarray] = field(default_factory=dict)

    def visible(self, look: str) -> np.ndarray:
        return (self.image[..., 3] > VISIBLE_ALPHA) & ~self.occluders[look]

    def source_crop(self, source: np.ndarray) -> np.ndarray:
        x0, y0, x1, y1 = self.box
        return source[y0:y1, x0:x1]


def _r6(v: float | None) -> float | None:
    return None if v is None else round(float(v), 6)


def part_looks(pm: dict[str, Any], part: dict[str, Any]) -> list[str]:
    """The looks a part belongs to, in the parts map's look order."""
    return [name for name in pm["looks"] if part["looks"] is None or name in part["looks"]]


def layer_variants(pm: dict[str, Any], part: dict[str, Any]) -> list[tuple[str, dict[str, Any] | None]]:
    """(id suffix, variant) per layer: the part's own variant (or none) for every look, one switch for
    one look, ``-look`` per look."""
    looks = part_looks(pm, part)
    if len(looks) == len(pm["looks"]):
        return [("", part.get("variant"))]

    def switch(name: str) -> dict[str, Any]:
        return {"type": "switch", "parameter": pm["look_parameter"], "switch_id": pm["looks"][name]["switch_id"]}

    if len(looks) == 1:
        return [("", switch(looks[0]))]
    return [(f"-{name}", switch(name)) for name in looks]  # PSD2Live layer ids allow [A-Za-z0-9_.:#-]


def fit_colour(part: np.ndarray, source: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per-channel least-squares gain and offset with ``source ≈ gain * part + offset`` (N x 3 inputs).

    The gain is clamped to COLOUR_GAIN_RANGE; the offset then keeps the means equal.
    """
    p, s = np.asarray(part, np.float64), np.asarray(source, np.float64)
    p_mean, s_mean = p.mean(axis=0), s.mean(axis=0)
    var = ((p - p_mean) ** 2).mean(axis=0)
    cov = ((p - p_mean) * (s - s_mean)).mean(axis=0)
    flat = var <= 1e-6
    gain = np.clip(np.where(flat, 1.0, cov / np.where(flat, 1.0, var)), *COLOUR_GAIN_RANGE)
    return gain, s_mean - gain * p_mean


def alpha_iou(a: np.ndarray, b: np.ndarray) -> float:
    """IoU of the two RGBA images' alpha masks (alpha > 0.5)."""
    ma, mb = a[..., 3] > IOU_ALPHA, b[..., 3] > IOU_ALPHA
    union = int((ma | mb).sum())
    return 1.0 if union == 0 else int((ma & mb).sum()) / union


def _crop_box(alpha: np.ndarray, limit: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """Alpha bounding box (alpha > 0), padded by CROP_PAD and clipped to ``limit`` (w, h)."""
    ys, xs = np.nonzero(alpha > 0)
    if len(xs) == 0:
        return None
    return (
        max(0, int(xs.min()) - CROP_PAD),
        max(0, int(ys.min()) - CROP_PAD),
        min(limit[0], int(xs.max()) + 1 + CROP_PAD),
        min(limit[1], int(ys.max()) + 1 + CROP_PAD),
    )


def _load_rgba(path: Path) -> np.ndarray:
    with Image.open(path) as img:
        return np.array(img.convert("RGBA"))


def read_inputs(paths: list[Path]) -> list[RawInput]:
    """Raw inputs from several PSD files and PNG folders; a key may appear only once."""
    out: list[RawInput] = []
    seen: set[str] = set()
    for path in paths:
        for item in list_raw_inputs(path):
            if item.key in seen:
                raise ValueError(f"input {item.key!r} appears in more than one raw path")
            seen.add(item.key)
            out.append(item)
    return out


def place_parts(
    pm: dict[str, Any], mapping: dict[str, RawInput], regs: dict[str, Registration]
) -> list[Placed]:
    """Warp every part onto the canvas with its registration, drop trace alpha, crop to its alpha box."""
    canvas = tuple(pm["canvas_size"])
    placed: list[Placed] = []
    for part in pm["parts"]:
        raw, reg = mapping[part["id"]], regs[part["id"]]
        full = raw.image if reg.method == "none" else warp_rgba(raw.image, reg.matrix, canvas)
        # NB3 leaves alpha 1-15 specks across the canvas (the API docs say to treat them as empty);
        # kept, they stretch the crop to the whole canvas and shift the face midline.
        full = np.where((full[..., 3] < ALPHA_EMPTY)[..., None], 0, full).astype(np.uint8)
        box = _crop_box(full[..., 3], canvas)
        if box is None:
            raise ValueError(f"part {part['id']!r} is empty after registration: check its input and register")
        x0, y0, x1, y1 = box
        placed.append(Placed(part, part_looks(pm, part), box, full[y0:y1, x0:x1].copy()))
    return placed


def _fill_occluders(pm: dict[str, Any], placed: list[Placed]) -> None:
    w, h = pm["canvas_size"]
    for look in pm["looks"]:
        covered = np.zeros((h, w), bool)
        for p in reversed(placed):
            if look not in p.looks or not p.part["check"]:
                continue
            x0, y0, x1, y1 = p.box
            p.occluders[look] = covered[y0:y1, x0:x1].copy()
            covered[y0:y1, x0:x1] |= p.image[..., 3] > VISIBLE_ALPHA


def _visible_match(p: Placed, look: str, source: np.ndarray) -> float | None:
    src = p.source_crop(source)
    both = p.visible(look) & (p.image[..., 3] > ALPHA_OPAQUE) & (src[..., 3] > ALPHA_OPAQUE)
    if not both.any():
        return None
    diff = np.abs(p.image[..., :3].astype(np.int16) - src[..., :3].astype(np.int16)).mean(axis=-1)
    return float((diff[both] < MATCH_TOL).mean())


def _colour_match(p: Placed, sources: dict[str, np.ndarray], enabled: bool) -> dict[str, Any]:
    if not p.part["check"]:
        return {"applied": False, "reason": "check is off"}
    if not p.part["reproject"]:  # the part keeps its own pixels, so its colours stay too
        return {"applied": False, "reason": "reproject is off"}
    if not enabled:
        return {"applied": False, "reason": "off"}
    part_px, src_px = [], []
    for look in p.looks:
        src = p.source_crop(sources[look])
        m = p.visible(look) & (p.image[..., 3] > ALPHA_OPAQUE) & (src[..., 3] > ALPHA_OPAQUE)
        part_px.append(p.image[..., :3][m])
        src_px.append(src[..., :3][m])
    n = sum(len(a) for a in part_px)
    if n < COLOUR_MIN_PIXELS:
        return {"applied": False, "reason": f"{n} visible pixels < {COLOUR_MIN_PIXELS}"}
    gain, offset = fit_colour(np.concatenate(part_px), np.concatenate(src_px))
    p.image[..., :3] = np.clip(np.round(p.image[..., :3] * gain + offset), 0, 255).astype(np.uint8)
    return {"applied": True, "pixels": n, "gain": [round(float(g), 4) for g in gain],
            "offset": [round(float(o), 2) for o in offset]}


def _reproject(pm: dict[str, Any], p: Placed, sources: dict[str, np.ndarray]) -> None:
    """Put each look's source pixels back where the part is visible in that look; canvas look last."""
    h, w = p.image.shape[:2]
    for look in sorted(p.looks, key=lambda name: name == pm["canvas"]):
        p.image = lp.reproject_visible_pixels(
            p.image,
            (0, 0, w, h),
            p.source_crop(sources[look]),
            p.occluders[look],
            dilate_iters=REPROJECT_DILATE,
            feather_sigma=REPROJECT_FEATHER,
            feather_occluders_only=True,
        )


def _part_flags(p: Placed, canvas: tuple[int, int]) -> list[str]:
    alpha = p.image[..., 3]
    ys, xs = np.nonzero(alpha > ALPHA_EMPTY)
    area = (int(xs.max()) - int(xs.min()) + 1) * (int(ys.max()) - int(ys.min()) + 1) if len(xs) else 0
    opaque = int((alpha > ALPHA_OPAQUE).sum())
    small = area < OPAQUE_RECT_MAX_AREA * canvas[0] * canvas[1]
    return ["opaque-rect"] if area and small and opaque >= OPAQUE_RECT_FILL * area else []


def _composite(pm: dict[str, Any], placed: list[Placed], look: str) -> np.ndarray:
    w, h = pm["canvas_size"]
    acc = np.zeros((h, w, 4), np.float32)
    for p in placed:
        if look not in p.looks or not p.part["check"]:
            continue
        x0, y0, x1, y1 = p.box
        img = p.image.astype(np.float32)
        a = img[..., 3:4] / 255.0
        region = acc[y0:y1, x0:x1]
        region[..., :3] = img[..., :3] * a + region[..., :3] * (1 - a)
        region[..., 3:4] = img[..., 3:4] + region[..., 3:4] * (1 - a)
    alpha = acc[..., 3:4]
    rgb = np.where(alpha > 0, acc[..., :3] * 255.0 / np.where(alpha > 0, alpha, 1.0), 0.0)
    return np.round(np.concatenate([rgb, alpha], axis=-1)).clip(0, 255).astype(np.uint8)


def _midline(pm: dict[str, Any], placed: list[Placed]) -> float:
    if pm["face_midline_x"] is not None:
        return pm["face_midline_x"]
    face = next((p for p in placed if "face" in p.part["tags"]), None)
    if face is None:
        raise ValueError('a part has split "lr", but no part is tagged "face": set face_midline_x in the parts map')
    xs = np.nonzero((face.image[..., 3] > 0).any(axis=0))[0]
    return face.box[0] + float(xs.min() + xs.max()) / 2


def _split_lr(p: Placed, midline: float) -> tuple[list[tuple[str, str, np.ndarray, tuple]], int]:
    """Cut a part at the midline into (_r, right) and (_l, left) pieces; count the pieces it cuts."""
    x0, y0, x1, y1 = p.box
    right = (np.arange(x0, x1) < midline)[None, :]  # the character's right is the image's left
    alpha = p.image[..., 3] > 0
    labels, _ = ndimage.label(alpha)
    on_right = set(np.unique(labels[alpha & right]).tolist())
    on_left = set(np.unique(labels[alpha & ~right]).tolist())
    halves = []
    for suffix, tag, side in (("_r", "right", right), ("_l", "left", ~right)):
        img = p.image.copy()
        img[~np.broadcast_to(side, alpha.shape)] = 0
        box = _crop_box(img[..., 3], (x1 - x0, y1 - y0))
        if box is not None:
            bx0, by0, bx1, by1 = box
            halves.append((suffix, tag, img[by0:by1, bx0:bx1], (x0 + bx0, y0 + by0, x0 + bx1, y0 + by1)))
    return halves, len(on_right & on_left)


def _qa_look(source: np.ndarray, composite: np.ndarray, out_png: Path) -> None:
    """source | composite | diff heat map (red: colour or alpha difference), on grey."""
    h, w = source.shape[:2]
    scale = min(1.0, QA_PANEL_H / h)
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    grey = Image.new("RGBA", (w, h), (128, 128, 128, 255))
    both = (source[..., 3] > ALPHA_OPAQUE) & (composite[..., 3] > ALPHA_OPAQUE)
    rgb_diff = np.abs(source[..., :3].astype(np.int16) - composite[..., :3].astype(np.int16)).mean(axis=-1)
    a_diff = np.abs(source[..., 3].astype(np.int16) - composite[..., 3].astype(np.int16))
    heat = np.clip(np.maximum(np.where(both, rgb_diff, 0), a_diff) * 4, 0, 255).astype(np.uint8)
    heat_img = np.zeros((h, w, 3), np.uint8)
    heat_img[..., 0] = heat
    panels = [Image.alpha_composite(grey, Image.fromarray(x)).convert("RGB") for x in (source, composite)]
    panels.append(Image.fromarray(heat_img))
    sheet = Image.new("RGB", (size[0] * 3, size[1]))
    for i, panel in enumerate(panels):
        sheet.paste(panel.resize(size, Image.LANCZOS), (i * size[0], 0))
    sheet.save(out_png)


def _thumb(crop: np.ndarray, box: tuple[int, int, int, int], canvas: tuple[int, int], tile_h: int) -> np.ndarray:
    scale = tile_h / canvas[1]
    thumb = Image.new("RGBA", (max(1, round(canvas[0] * scale)), tile_h), (0, 0, 0, 0))
    size = (max(1, round(crop.shape[1] * scale)), max(1, round(crop.shape[0] * scale)))
    at = (round(box[0] * scale), round(box[1] * scale))
    thumb.alpha_composite(Image.fromarray(crop).resize(size, Image.LANCZOS), at)
    return np.array(thumb)


def import_parts(
    pm: dict[str, Any],
    inputs: list[RawInput],
    out_dir: Path,
    *,
    color_match: bool = True,
    min_look_iou: float = MIN_LOOK_IOU,
    min_part_match: float = MIN_PART_MATCH,
    ecc: Callable[[np.ndarray, np.ndarray], np.ndarray] | None = None,
) -> dict[str, Any]:
    """Run design §4-§5 and write layout.json, parts/, import_report.json and qa/ under ``out_dir``."""
    canvas = tuple(pm["canvas_size"])
    sources = {name: _load_rgba(look["source"]) for name, look in pm["looks"].items()}
    mapping, unused = resolve_inputs(pm, inputs)
    regs = register_parts(pm, mapping, sources, ecc=ecc)
    placed = place_parts(pm, mapping, regs)
    _fill_occluders(pm, placed)

    parts: dict[str, dict[str, Any]] = {}
    part_failures: list[str] = []
    for p in placed:
        pid, checked = p.part["id"], p.part["check"]
        rep: dict[str, Any] = {"looks": p.looks, "registration": regs[pid].report(), "flags": _part_flags(p, canvas)}
        look = _register_look(pm, p.part)
        if checked:
            vis = p.visible(look)
            rep["visible_fraction"] = _r6(vis.sum() / max(1, int((p.image[..., 3] > VISIBLE_ALPHA).sum())))
            rep["match_before"] = _r6(_visible_match(p, look, sources[look]))
        else:
            rep["visible_fraction"] = rep["match_before"] = None
        rep["colour"] = _colour_match(p, sources, color_match)
        if checked and p.part["reproject"]:
            _reproject(pm, p, sources)
        rep["match_after"] = _r6(_visible_match(p, look, sources[look])) if checked else None
        tiny = checked and rep["visible_fraction"] < TINY_VISIBLE
        if tiny:
            rep["flags"].append("tiny-visible")
        before = rep["match_before"]
        if checked and not tiny and before is not None and before < min_part_match:
            part_failures.append(
                f"part {pid}: {before:.1%} of its visible pixels match before re-projection "
                f"(under {min_part_match:.0%}): generate it again"
            )
        parts[pid] = rep

    out_dir = Path(out_dir)
    (out_dir / "qa").mkdir(parents=True, exist_ok=True)
    looks: dict[str, dict[str, Any]] = {}
    look_failures: list[str] = []
    for name in pm["looks"]:
        composite = _composite(pm, placed, name)
        iou = alpha_iou(composite, sources[name])
        looks[name] = {"iou": _r6(iou), "parts": sum(1 for p in placed if name in p.looks and p.part["check"])}
        if iou < min_look_iou:
            look_failures.append(
                f"look {name}: alpha IoU {iou:.4f} is under {min_look_iou:g} (a part is missing or misplaced)"
            )
        _qa_look(sources[name], composite, out_dir / "qa" / f"look_{name}.png")

    midline = _midline(pm, placed) if any(p.part["split"] for p in placed) else None
    warnings: list[str] = []
    layers: list[dict[str, Any]] = []
    thumbs: list[RawInput] = []
    parts_dir = out_dir / "parts"
    parts_dir.mkdir(parents=True, exist_ok=True)
    for p in placed:
        pid = p.part["id"]
        if not p.part["layout"]:  # in the source only: it covers what is under it, but is not a layer
            parts[pid]["layers"] = []
            continue
        pieces = [("", None, p.image, p.box)]
        if p.part["split"]:
            pieces, cut = _split_lr(p, midline)
            if cut:
                warnings.append(
                    f"{pid}: {cut} {'piece crosses' if cut == 1 else 'pieces cross'} the face midline "
                    f"x={midline:.1f} and {'is' if cut == 1 else 'are'} cut in two"
                )
        ids = []
        for side, tag, crop, (x0, y0, x1, y1) in pieces:
            for suffix, variant in layer_variants(pm, p.part):
                layer_id = f"{pid}{side}{suffix}"
                file = f"{len(layers):02d}_{lp.sanitize_layer_stem(layer_id)}.png"
                Image.fromarray(crop).save(parts_dir / file)
                layer: dict[str, Any] = {
                    "id": layer_id,
                    "name": layer_id,
                    "image": {"path": f"parts/{file}", "width": int(x1 - x0), "height": int(y1 - y0)},
                    "rect": {"left": float(x0), "top": float(y0), "width": float(x1 - x0), "height": float(y1 - y0)},
                }
                if p.part["group"]:
                    layer["group"] = p.part["group"]
                tags = p.part["tags"] + ([tag] if tag else [])
                if tags:
                    layer["tags"] = tags
                if variant:
                    layer["variant"] = variant
                layer.update({"visible": True, "opacity": 1.0})
                layers.append(layer)
                ids.append(layer_id)
                thumbs.append(RawInput(layer_id, regs[pid].method, _thumb(crop, (x0, y0, x1, y1), canvas, 340), True))
        parts[pid]["layers"] = ids

    groups = list(dict.fromkeys(lay["group"] for lay in layers if "group" in lay))
    layout = {
        "format": "psd2live-layout",
        "version": 1,
        "name": pm["name"],
        "canvas": {"width": canvas[0], "height": canvas[1]},
        "groups": [{"path": g, "visible": True, "opacity": 1.0} for g in groups],
        "layers": layers,
    }
    (out_dir / "layout.json").write_text(json.dumps(layout, indent=2, ensure_ascii=False) + "\n", "utf-8")
    render_contact_sheet(thumbs, out_dir / "qa" / "parts_sheet.png")
    failures = look_failures + part_failures
    report = {
        "name": pm["name"],
        "canvas": list(canvas),
        "ok": not failures,
        "failures": failures,
        "flags": [f"unused-input: {key}" for key in unused],
        "warnings": warnings,
        "thresholds": {"min_look_iou": min_look_iou, "min_part_match": min_part_match},
        "midline_x": midline,
        "looks": looks,
        "parts": parts,
        "unused_inputs": unused,
    }
    (out_dir / "import_report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", "utf-8")
    return report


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


# ----------------------------------------------------------------------------- API route (design §8)

API_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_MODEL = "gemini-nano-banana-3"
API_REVISION = "2026-05-20"
API_IMAGE_SIZE = "2K"
API_THINKING = "high"
API_TIMEOUT = 600  # seconds; a 5-layer call took 254 s in the spike
# NB3 aspect ratios (image-generation docs); 9:16 at 2K is 1530x2720, the size of the Flow sources.
ASPECT_RATIOS = ("1:1", "1:4", "1:8", "2:3", "3:2", "3:4", "4:1", "4:3", "4:5", "5:4", "8:1", "9:16", "16:9", "21:9")
ASPECT_TOLERANCE = 0.01  # |log(source / ratio)|; beyond it NB3 returns another canvas
# List prices per 1M tokens (Gemini API pricing, standard tier, 2026-12-10). Thinking bills as text output.
PRICE_INPUT, PRICE_IMAGE, PRICE_TEXT = 1.50, 30.00, 7.50
IMAGE_MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
_PLAN_KEYS = {"id", "prompt", "mode", "refs"}
_KEY_RE = re.compile(r"[A-Za-z0-9_\-]+")  # anything else (a line break) cannot go in an HTTP header
# references/nb3-parts.md §2: prepended to every part prompt (not to layers prompts).
SHARED_RULES = (
    "Keep the canvas size and aspect ratio of the input image exactly.\n"
    "Do not move, resize, rotate, or recolour anything you keep: every kept pixel stays where it is.\n"
    "Output only the requested part on a fully transparent background (no white, no checkerboard,\n"
    "no drop shadow).\n"
    "Draw the areas that other parts hide with the same line weight, colours, and shading as the\n"
    "visible areas.\n"
    "Add nothing that is not in the input: no new details, accessories, highlights, or text."
)


class ApiError(RuntimeError):
    """A failed Interactions API call; the message never holds the API key."""


def _image_mime(path: Path) -> str:
    mime = IMAGE_MIME.get(Path(path).suffix.lower())
    if mime is None:
        raise ValueError(f"unsupported image type {Path(path).suffix!r} for {path} (use PNG, JPEG, or WebP)")
    return mime


def load_plan(path: Path) -> list[dict[str, Any]]:
    """Read a plan: a JSON list of {id, prompt, mode ("part" | "layers"), refs (paths next to the plan)}."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path.name} is not valid JSON: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise ValueError("plan must be a non-empty JSON list of {id, prompt, mode, refs}")
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()
    for i, raw in enumerate(data):
        where = f"plan[{i}]"
        if not isinstance(raw, dict):
            raise ValueError(f"{where} must be an object")
        extra = sorted(set(raw) - _PLAN_KEYS)
        if extra:
            raise ValueError(f"{where}: unknown key {extra[0]!r}")
        pid = raw.get("id")
        if not isinstance(pid, str) or not ID_RE.match(pid):
            raise ValueError(f"{where}: id {pid!r} must start with a letter and use letters, digits, and _")
        if pid in seen:
            raise ValueError(f"{where}: duplicate id {pid!r}")
        seen.add(pid)
        prompt = raw.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"{where}: prompt must be a non-empty string")
        mode = raw.get("mode", "part")
        if mode not in ("part", "layers"):
            raise ValueError(f"{where}: mode must be 'part' or 'layers'")
        refs = raw.get("refs", [])
        if not isinstance(refs, list) or not all(isinstance(r, str) for r in refs):
            raise ValueError(f"{where}: refs must be a list of image paths")
        # Refs are uploaded to Google: keep them inside the plan's folder (symlinks resolved).
        ref_paths = [(path.parent / r).resolve() for r in refs]
        for raw_ref, ref in zip(refs, ref_paths):
            if not ref.is_relative_to(path.parent.resolve()):
                raise ValueError(f"{where}: ref must be inside the plan's folder: {raw_ref}")
            if not ref.is_file():
                raise ValueError(f"{where}: ref not found: {ref}")
            _image_mime(ref)
        entries.append({"id": pid, "prompt": prompt, "mode": mode, "refs": ref_paths})
    return entries


def aspect_ratio(size: tuple[int, int]) -> tuple[str, float]:
    """The supported aspect ratio nearest to ``size`` (w, h), and |log| of their ratio."""
    w, h = size

    def err(name: str) -> float:
        a, b = (int(v) for v in name.split(":"))
        return abs(math.log((w / h) / (a / b)))

    best = min(ASPECT_RATIOS, key=err)
    return best, err(best)


def _image_block(path: Path) -> dict[str, str]:
    mime = _image_mime(path)
    return {"type": "image", "mime_type": mime, "data": base64.b64encode(Path(path).read_bytes()).decode("ascii")}


def build_request(entry: dict[str, Any], source: Path, ratio: str) -> dict[str, Any]:
    """The Interactions request body: source, refs, then the prompt (shared rules first for parts)."""
    text = entry["prompt"] if entry["mode"] == "layers" else f"{SHARED_RULES}\n\n{entry['prompt']}"
    return {
        "model": API_MODEL,
        "input": [_image_block(source), *(_image_block(r) for r in entry["refs"]), {"type": "text", "text": text}],
        "response_format": {
            "type": "image",
            # Layers need "auto": "transparent" would also clear layer 0, the inpainted background.
            "background": "auto" if entry["mode"] == "layers" else "transparent",
            "mime_type": "image/png",
            "aspect_ratio": ratio,
            "image_size": API_IMAGE_SIZE,
        },
        "generation_config": {"thinking_level": API_THINKING},
        "store": False,  # otherwise the API keeps the request and the artwork for 55 days
    }


def _run_command(cmd: list[str]) -> tuple[int, str]:
    out = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return out.returncode, out.stdout


def read_api_key(
    keychain_service: str | None,
    *,
    env: dict[str, str] | Any = os.environ,
    runner: Callable[[list[str]], tuple[int, str]] | None = None,
) -> str:
    """The API key from the macOS keychain (``keychain_service``) or ``GEMINI_API_KEY``; never printed."""
    if keychain_service:
        if keychain_service.startswith("-"):
            raise ValueError(f"keychain service {keychain_service!r} must not start with '-'")
        code, out = (runner or _run_command)(["security", "find-generic-password", "-s", keychain_service, "-w"])
        key = out.strip() if code == 0 else ""
        if not key:
            raise ValueError(f"no key in keychain service {keychain_service!r} (security exit {code})")
    else:
        key = (env.get("GEMINI_API_KEY") or "").strip()
        if not key:
            raise ValueError("no API key: set GEMINI_API_KEY or pass --keychain-service <name>")
    if not _KEY_RE.fullmatch(key):
        raise ValueError("the API key holds characters an HTTP header cannot carry (a line break?); it is not shown")
    return key


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects: urllib would resend the x-goog-api-key header to the new host."""

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _urlopen_read(req: Any, timeout: float) -> bytes:
    with _OPENER.open(req, timeout=timeout) as resp:
        return resp.read()


def _redact(text: str, key: str) -> str:
    return text.replace(key, "[REDACTED]")


def call_api(
    body: dict[str, Any], key: str, *, opener: Callable[[Any, float], bytes] | None = None
) -> tuple[list[bytes], dict[str, Any]]:
    """POST one interaction; return the output images (in order) and the usage fields."""
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body).encode("utf-8"),
        method="POST",
        headers={"Content-Type": "application/json", "Api-Revision": API_REVISION, "x-goog-api-key": key},
    )
    try:
        raw = (opener or _urlopen_read)(req, API_TIMEOUT)
    except urllib.error.HTTPError as exc:  # also a refused redirect
        detail = _redact(exc.read().decode("utf-8", "replace"), key)[:1000]  # redact before cutting
        raise ApiError(f"HTTP {exc.code}: {detail}") from None
    except (OSError, ValueError, http.client.HTTPException) as exc:  # URLError, timeouts, bad header values
        raise ApiError(_redact(f"request failed: {exc}", key)) from None
    try:
        data = json.loads(raw)
    except ValueError:
        raise ApiError("the response is not JSON") from None
    status = data.get("status")
    if status != "completed":
        message = (data.get("error") or {}).get("message", "")
        raise ApiError(_redact(f"interaction status {status!r}: {message}".rstrip(": "), key))
    blocks = [b for step in data.get("steps", []) if step.get("type") == "model_output" for b in step.get("content", [])]
    images = [base64.b64decode(b["data"]) for b in blocks if b.get("type") == "image" and b.get("data")]
    if not images:
        texts = " ".join(b.get("text", "") for b in blocks if b.get("type") == "text")
        raise ApiError(f"no image in the response: {_redact(texts, key)[:500]}")
    return images, data.get("usage") or {}


def estimate_usd(usage: dict[str, Any]) -> float:
    """List-price estimate: input, image output, and the rest of the output plus thinking as text."""
    image = sum(m.get("tokens", 0) for m in usage.get("output_tokens_by_modality", []) if m.get("modality") == "image")
    text = usage.get("total_output_tokens", 0) - image + usage.get("total_thought_tokens", 0)
    return (usage.get("total_input_tokens", 0) * PRICE_INPUT + image * PRICE_IMAGE + text * PRICE_TEXT) / 1e6


def _save_images(entry: dict[str, Any], images: list[bytes], out_dir: Path) -> list[str]:
    pid = entry["id"]
    names = [f"{pid}_{n}.png" for n in range(len(images))]
    if entry["mode"] == "part":
        names[0] = f"{pid}.png"
    for name, blob in zip(names, images):
        (out_dir / name).write_bytes(blob)
    return names


def run_plan(
    plan: list[dict[str, Any]],
    source: Path,
    out_dir: Path,
    key: str,
    *,
    only: list[str] | None = None,
    opener: Callable[[Any, float], bytes] | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Run the plan's calls one at a time; stop at the first failure. Appends to ``calls.jsonl``."""
    ids = [e["id"] for e in plan]
    for pid in only or []:
        if pid not in ids:
            raise ValueError(f"--only: unknown id {pid!r} (the plan has {', '.join(ids)})")
    todo = [e for e in plan if not only or e["id"] in only]
    with Image.open(source) as im:
        size = im.size
    ratio, err = aspect_ratio(size)
    warnings: list[str] = []
    if err > ASPECT_TOLERANCE:
        warnings.append(
            f"source {size[0]}x{size[1]} is not a supported aspect ratio; NB3 returns {ratio}: "
            "nb3-import stretches it onto the canvas"
        )
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    log_path = out_dir / "calls.jsonl"
    summary: dict[str, Any] = {"calls": 0, "images": 0, "usd": 0.0, "failed": None, "error": None,
                               "remaining": [], "warnings": warnings, "log": str(log_path)}
    for i, entry in enumerate(todo):
        body = build_request(entry, source, ratio)
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        t0 = clock()
        record: dict[str, Any] = {"id": entry["id"], "mode": entry["mode"], "started": started}
        summary["calls"] += 1
        try:
            images, usage = call_api(body, key, opener=opener)
        except ApiError as exc:
            record.update(elapsed_s=round(clock() - t0, 1), error=str(exc))
            _append_jsonl(log_path, record)
            summary.update(failed=entry["id"], error=str(exc), remaining=[e["id"] for e in todo[i:]])
            print(f"nb3-parts: {entry['id']} failed: {exc}; retry with --only {','.join(summary['remaining'])}",
                  file=sys.stderr)
            break
        elapsed = clock() - t0
        names = _save_images(entry, images, out_dir)
        usd = estimate_usd(usage)
        record.update(elapsed_s=round(elapsed, 1), images=names, usage=usage, usd=round(usd, 4))
        _append_jsonl(log_path, record)
        if entry["mode"] == "part" and len(names) > 1:
            warnings.append(
                f"{entry['id']}: {len(names)} images came back for one part; the extra ones are {', '.join(names[1:])}"
            )
        summary["images"] += len(names)
        summary["usd"] += usd
        print(f"nb3-parts: {entry['id']} ({entry['mode']}): {len(names)} image{'s' if len(names) != 1 else ''}, "
              f"{elapsed:.0f} s, about ${usd:.2f}", file=sys.stderr)
    summary["usd"] = round(summary["usd"], 4)
    return summary


def _append_jsonl(path: Path, record: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


# ----------------------------------------------------------------------------- CLI


def add_subcommands(sub: Any) -> None:
    p_sheet = sub.add_parser("nb3-sheet", help="Contact sheet + parts_map template for NB3 parts (PSD or PNG folder)")
    p_sheet.add_argument("raw", type=Path, help="NB3 parts: a PSD file or a folder of PNGs")
    p_sheet.add_argument("-o", "--out", type=Path, required=True)
    p_sheet.add_argument("--name", default="model")

    p_imp = sub.add_parser("nb3-import", help="Register, colour-match, re-project and check NB3 parts -> layout.json")
    p_imp.add_argument("raw", type=Path, nargs="+", help="PSD files and/or PNG folders with the parts map's inputs")
    p_imp.add_argument("--map", type=Path, required=True, dest="parts_map", help="parts_map.json")
    p_imp.add_argument("-o", "--out", type=Path, required=True)
    p_imp.add_argument("--no-color-match", action="store_true", help="Keep NB3's colours in hidden areas")
    p_imp.add_argument("--min-look-iou", type=float, default=MIN_LOOK_IOU)
    p_imp.add_argument("--min-part-match", type=float, default=MIN_PART_MATCH)

    p_gen = sub.add_parser("nb3-parts", help="Generate NB3 parts with the Gemini API from a plan of prompts")
    p_gen.add_argument("--plan", type=Path, required=True, help="plan.json: [{id, prompt, mode, refs}]")
    p_gen.add_argument("--source", type=Path, required=True, help="The look source (RGBA PNG) sent with every call")
    p_gen.add_argument("--out", type=Path, required=True, help="Folder for <id>.png, <id>_<n>.png and calls.jsonl")
    p_gen.add_argument("--only", help="Comma-separated plan ids to run (retry single parts)")
    p_gen.add_argument("--keychain-service", help="Read the key from this macOS keychain service, not GEMINI_API_KEY")


def run(args: argparse.Namespace) -> int:
    """Run an ``nb3-*`` subcommand; errors are raised as ValueError / FileNotFoundError."""
    if args.cmd == "nb3-sheet":
        inputs = list_raw_inputs(args.raw)
        args.out.mkdir(parents=True, exist_ok=True)
        sheet = render_contact_sheet(inputs, args.out / "contact_sheet.png")
        template = args.out / "parts_map.template.json"
        template.write_text(json.dumps(build_template(inputs, args.name), indent=2, ensure_ascii=False) + "\n", "utf-8")
        print(json.dumps({"inputs": len(inputs), "sheet": str(sheet), "template": str(template)}, ensure_ascii=False))
        return 0
    if args.cmd == "nb3-parts":
        plan = load_plan(args.plan)
        only = [v.strip() for v in args.only.split(",") if v.strip()] if args.only else None
        key = read_api_key(args.keychain_service)
        summary = run_plan(plan, args.source, args.out, key, only=only)
        del key
        for msg in summary["warnings"]:
            print(f"WARNING: {msg}", file=sys.stderr)
        print(f"nb3-parts: {summary['images']} images from {summary['calls']} calls, "
              f"list price about ${summary['usd']:.2f}", file=sys.stderr)
        print(json.dumps(summary, ensure_ascii=False))
        return 0 if summary["failed"] is None else 1
    pm = load_parts_map(args.parts_map)
    report = import_parts(
        pm,
        read_inputs(args.raw),
        args.out,
        color_match=not args.no_color_match,
        min_look_iou=args.min_look_iou,
        min_part_match=args.min_part_match,
    )
    for msg in report["flags"] + report["warnings"]:
        print(f"WARNING: {msg}", file=sys.stderr)
    for msg in report["failures"]:
        print(f"FAIL: {msg}", file=sys.stderr)
    summary = {
        "ok": report["ok"],
        "layers": sum(len(p["layers"]) for p in report["parts"].values()),
        "looks": {name: round(look["iou"], 4) for name, look in report["looks"].items()},
        "flags": report["flags"],
        "warnings": report["warnings"],
        "failures": report["failures"],
        "report": str(Path(args.out) / "import_report.json"),
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if report["ok"] else 1
