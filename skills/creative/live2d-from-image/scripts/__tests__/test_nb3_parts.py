"""Tests for nb3_parts.py (100% branch coverage)."""

from __future__ import annotations

import copy
import re
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import live2d_pipeline as lp  # noqa: E402
import nb3_parts as nb  # noqa: E402


# ----------------------------------------------------------------------------- helpers


def _rgba(w: int, h: int, box: tuple[int, int, int, int] | None = None, color=(200, 80, 60)) -> np.ndarray:
    """A transparent w x h canvas with an opaque rectangle (x0, y0, x1, y1, exclusive)."""
    arr = np.zeros((h, w, 4), np.uint8)
    if box is not None:
        x0, y0, x1, y1 = box
        arr[y0:y1, x0:x1] = (*color, 255)
    return arr


def _save(path: Path, arr: np.ndarray) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(arr).save(path)
    return path


def _base_map(tmp_path: Path, *, w: int = 40, h: int = 60) -> dict:
    _save(tmp_path / "src" / "a.png", _rgba(w, h, (5, 5, 30, 50)))
    _save(tmp_path / "src" / "b.png", _rgba(w, h, (5, 5, 30, 50)))
    return {
        "format": "l2d-nb3-parts",
        "version": 1,
        "name": "hero",
        "canvas": "a",
        "looks": {"a": {"source": "src/a.png", "switch_id": 0}, "b": {"source": "src/b.png", "switch_id": 1}},
        "parts": [
            {"input": "psd:0", "id": "body", "group": "body", "tags": ["body"]},
            {"input": "hair.png", "id": "hair_back", "looks": ["a"]},
        ],
    }


def _write_map(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "parts_map.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    return p


class _FakeLayer:
    def __init__(self, name, image, left=0, top=0, visible=True, group=False):
        self.name = name
        self._image = image
        self.left = left
        self.top = top
        self._visible = visible
        self._group = group

    def is_group(self):
        return self._group

    def is_visible(self):
        return self._visible

    def topil(self):
        return self._image


def _fake_psd(layers, w=40, h=30):
    return SimpleNamespace(width=w, height=h, descendants=lambda: iter(layers))


# ----------------------------------------------------------------------------- load_parts_map


def test_should_fill_defaults_and_resolve_sources_when_map_is_valid(tmp_path):
    pm = nb.load_parts_map(_write_map(tmp_path, _base_map(tmp_path)))

    assert pm["name"] == "hero"
    assert pm["canvas"] == "a"
    assert pm["canvas_size"] == (40, 60)
    assert pm["look_parameter"] == "ParamOutfit"
    assert pm["face_midline_x"] is None
    assert pm["looks"]["b"] == {"source": (tmp_path / "src" / "b.png").resolve(), "switch_id": 1}
    body, hair = pm["parts"]
    assert body == {
        "input": "psd:0",
        "id": "body",
        "group": "body",
        "tags": ["body"],
        "looks": None,
        "register": "canvas",
        "split": None,
        "reproject": True,
        "check": True,
        "layout": True,
        "variant": None,
    }
    assert hair["looks"] == ["a"]
    assert hair["group"] == "" and hair["tags"] == []


def test_should_accept_anchor_registration_and_optional_fields(tmp_path):
    data = _base_map(tmp_path)
    data["look_parameter"] = "ParamLook"
    data["face_midline_x"] = 20
    data["inputs"] = [{"input": "psd:0"}]
    data["parts"][1].update(
        {
            "register": {"anchors": {"part": [[1, 2], [30, 2]], "source": [[3, 4], [20, 4.5]]}},
            "split": "lr",
            "reproject": False,
            "check": False,
        }
    )

    pm = nb.load_parts_map(_write_map(tmp_path, data))

    hair = pm["parts"][1]
    assert hair["register"] == {"anchors": {"part": [(1.0, 2.0), (30.0, 2.0)], "source": [(3.0, 4.0), (20.0, 4.5)]}}
    assert hair["split"] == "lr" and hair["reproject"] is False and hair["check"] is False
    assert pm["look_parameter"] == "ParamLook" and pm["face_midline_x"] == 20.0


def test_should_accept_register_none(tmp_path):
    data = _base_map(tmp_path)
    data["parts"][0]["register"] = "none"

    pm = nb.load_parts_map(_write_map(tmp_path, data))

    assert pm["parts"][0]["register"] == "none"


def _mutations():
    """(label, mutate(data), expected message fragment)."""

    def setter(path, value):
        def apply(d):
            cur = d
            for k in path[:-1]:
                cur = cur[k]
            cur[path[-1]] = value

        return apply

    def deleter(path):
        def apply(d):
            cur = d
            for k in path[:-1]:
                cur = cur[k]
            del cur[path[-1]]

        return apply

    return [
        ("not-object", lambda d: d.clear() or d.update({"__root_list__": True}), "unknown key"),
        ("format", setter(["format"], "psd2live-layout"), "format"),
        ("version", setter(["version"], 2), "version"),
        ("name-type", setter(["name"], 3), "name"),
        ("name-empty", setter(["name"], ""), "name"),
        ("unknown-top", setter(["extra"], 1), "unknown key"),
        ("looks-type", setter(["looks"], []), "looks"),
        ("looks-empty", setter(["looks"], {}), "looks"),
        ("look-key", setter(["looks", "9bad"], {"source": "src/a.png", "switch_id": 5}), "look name"),
        ("look-type", setter(["looks", "b"], "src/b.png"), "looks.b"),
        ("look-unknown-key", setter(["looks", "b", "extra"], 1), "looks.b"),
        ("look-source-type", setter(["looks", "b", "source"], 5), "looks.b.source"),
        ("look-source-missing", setter(["looks", "b", "source"], "src/none.png"), "not found"),
        ("switch-type", setter(["looks", "b", "switch_id"], "1"), "switch_id"),
        ("switch-bool", setter(["looks", "b", "switch_id"], True), "switch_id"),
        ("switch-neg", setter(["looks", "b", "switch_id"], -1), "switch_id"),
        ("switch-dup", setter(["looks", "b", "switch_id"], 0), "switch_id"),
        ("canvas-unknown", setter(["canvas"], "zzz"), "canvas"),
        ("canvas-type", setter(["canvas"], ["a"]), "canvas"),
        ("look-param", setter(["look_parameter"], "Param Outfit"), "look_parameter"),
        ("midline-type", setter(["face_midline_x"], "20"), "face_midline_x"),
        ("midline-bool", setter(["face_midline_x"], True), "face_midline_x"),
        ("parts-type", setter(["parts"], {}), "parts"),
        ("parts-empty", setter(["parts"], []), "parts"),
        ("part-type", setter(["parts", 0], "body"), "parts[0]"),
        ("part-unknown", setter(["parts", 0, "colour"], 1), "parts[0]"),
        ("input-missing", deleter(["parts", 0, "input"]), "parts[0].input"),
        ("input-type", setter(["parts", 0, "input"], 3), "parts[0].input"),
        ("input-psd", setter(["parts", 0, "input"], "psd:x"), "parts[0].input"),
        ("input-abs", setter(["parts", 0, "input"], "/etc/passwd.png"), "parts[0].input"),
        ("input-dotdot", setter(["parts", 0, "input"], "../x.png"), "parts[0].input"),
        ("input-empty", setter(["parts", 0, "input"], ""), "parts[0].input"),
        ("id-missing", deleter(["parts", 0, "id"]), "parts[0].id"),
        ("id-bad", setter(["parts", 0, "id"], "body@a"), "parts[0].id"),
        ("id-dup", setter(["parts", 1, "id"], "body"), "duplicate"),
        ("group-type", setter(["parts", 0, "group"], 1), "parts[0].group"),
        ("tags-type", setter(["parts", 0, "tags"], "body"), "parts[0].tags"),
        ("tags-item", setter(["parts", 0, "tags"], ["body", 2]), "parts[0].tags"),
        ("looks-part-type", setter(["parts", 1, "looks"], "a"), "parts[1].looks"),
        ("looks-part-empty", setter(["parts", 1, "looks"], []), "parts[1].looks"),
        ("looks-part-unknown", setter(["parts", 1, "looks"], ["c"]), "unknown look"),
        ("looks-part-dup", setter(["parts", 1, "looks"], ["a", "a"]), "duplicate"),
        ("register-str", setter(["parts", 0, "register"], "sift"), "parts[0].register"),
        ("register-obj", setter(["parts", 0, "register"], {"points": 1}), "parts[0].register"),
        ("anchors-type", setter(["parts", 0, "register"], {"anchors": []}), "anchors"),
        ("anchors-keys", setter(["parts", 0, "register"], {"anchors": {"part": [[0, 0], [1, 1]]}}), "anchors"),
        (
            "anchors-count",
            setter(["parts", 0, "register"], {"anchors": {"part": [[0, 0]], "source": [[0, 0], [1, 1]]}}),
            "anchors",
        ),
        (
            "anchors-point",
            setter(["parts", 0, "register"], {"anchors": {"part": [[0, 0], [1]], "source": [[0, 0], [1, 1]]}}),
            "anchors",
        ),
        (
            "anchors-number",
            setter(["parts", 0, "register"], {"anchors": {"part": [[0, 0], [1, "a"]], "source": [[0, 0], [1, 1]]}}),
            "anchors",
        ),
        (
            "anchors-same",
            setter(["parts", 0, "register"], {"anchors": {"part": [[2, 2], [2, 2]], "source": [[0, 0], [1, 1]]}}),
            "distinct",
        ),
        ("split", setter(["parts", 0, "split"], "tb"), "parts[0].split"),
        ("reproject", setter(["parts", 0, "reproject"], "yes"), "parts[0].reproject"),
        ("check", setter(["parts", 0, "check"], 1), "parts[0].check"),
        ("layout", setter(["parts", 0, "layout"], "no"), "parts[0].layout"),
        ("variant-type", setter(["parts", 0, "variant"], "ParamEyeExpr"), "parts[0].variant"),
        ("variant-kind", setter(["parts", 0, "variant"], {"type": "blend", "parameter": "P"}), "parts[0].variant"),
        ("variant-keys", setter(["parts", 0, "variant"], {"type": "toggle", "parameter": "P", "x": 1}), "parts[0].variant"),
        ("variant-param", setter(["parts", 0, "variant"], {"type": "toggle", "parameter": "Param X"}), "parameter"),
        ("variant-no-id", setter(["parts", 0, "variant"], {"type": "switch", "parameter": "P"}), "switch_id"),
        ("variant-neg-id", setter(["parts", 0, "variant"], {"type": "switch", "parameter": "P", "switch_id": -1}),
         "switch_id"),
        ("variant-bool-id", setter(["parts", 0, "variant"], {"type": "switch", "parameter": "P", "switch_id": True}),
         "switch_id"),
        ("variant-toggle-id", setter(["parts", 0, "variant"], {"type": "toggle", "parameter": "P", "switch_id": 1}),
         "switch_id"),
        ("variant-one-look", setter(["parts", 1, "variant"], {"type": "toggle", "parameter": "P"}), "every look"),
    ]


@pytest.mark.parametrize("label,mutate,fragment", _mutations(), ids=[m[0] for m in _mutations()])
def test_should_reject_invalid_parts_map(tmp_path, label, mutate, fragment):
    data = _base_map(tmp_path)
    mutate(data)
    if label == "not-object":
        path = tmp_path / "parts_map.json"
        path.write_text("[1, 2]", encoding="utf-8")
        fragment = "object"
    else:
        path = _write_map(tmp_path, data)

    with pytest.raises(ValueError, match=re.escape(fragment)):
        nb.load_parts_map(path)


def test_should_reject_source_with_another_canvas_size(tmp_path):
    data = _base_map(tmp_path)
    _save(tmp_path / "src" / "b.png", _rgba(41, 60))

    with pytest.raises(ValueError, match="size"):
        nb.load_parts_map(_write_map(tmp_path, data))


def test_should_report_invalid_json_as_value_error(tmp_path):
    path = tmp_path / "parts_map.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(ValueError, match="JSON"):
        nb.load_parts_map(path)


# ----------------------------------------------------------------------------- raw inputs


def test_should_read_psd_layers_bottom_to_top_on_full_canvas(tmp_path):
    psd_file = tmp_path / "x.psd"
    psd_file.write_bytes(b"8BPS")
    small = Image.fromarray(_rgba(4, 3, (0, 0, 4, 3)))
    layers = [
        _FakeLayer("Background", None),
        _FakeLayer("grp", None, group=True),
        _FakeLayer("Layer 1", small, left=10, top=5, visible=False),
    ]

    inputs = nb.list_raw_inputs(psd_file, psd_loader=lambda p: _fake_psd(layers))

    assert [i.key for i in inputs] == ["psd:0", "psd:1"]
    assert inputs[0].name == "Background" and inputs[0].bbox is None and inputs[0].visible is True
    assert inputs[1].size == (40, 30)
    assert inputs[1].bbox == (10, 5, 14, 8)
    assert inputs[1].visible is False


def test_should_use_pipeline_psd_loader_by_default(tmp_path, monkeypatch):
    psd_file = tmp_path / "x.psd"
    psd_file.write_bytes(b"8BPS")
    seen = []
    monkeypatch.setattr(lp, "_default_psd_loader", lambda p: seen.append(p) or _fake_psd([]))

    with pytest.raises(ValueError, match="no layers"):
        nb.list_raw_inputs(psd_file)

    assert seen == [psd_file]


def test_should_read_png_folder_sorted_as_rgba(tmp_path):
    raw = tmp_path / "raw"
    _save(raw / "b.png", _rgba(8, 6, (1, 1, 3, 3)))
    Image.new("RGB", (8, 6), (9, 9, 9)).save(raw / "A.PNG")
    (raw / "notes.txt").write_text("x", encoding="utf-8")

    inputs = nb.list_raw_inputs(raw)

    assert [i.key for i in inputs] == ["A.PNG", "b.png"]
    assert inputs[0].image.shape == (6, 8, 4)
    assert inputs[0].bbox == (0, 0, 8, 6)
    assert inputs[1].name == "b" and inputs[1].bbox == (1, 1, 3, 3)


def test_should_reject_empty_folder(tmp_path):
    (tmp_path / "raw").mkdir()

    with pytest.raises(ValueError, match="no PNG"):
        nb.list_raw_inputs(tmp_path / "raw")


def test_should_reject_path_that_is_neither_psd_nor_folder(tmp_path):
    other = tmp_path / "x.png"
    _save(other, _rgba(2, 2))

    with pytest.raises(ValueError, match="PSD file or a folder"):
        nb.list_raw_inputs(other)


def test_should_map_parts_to_inputs_and_list_unused(tmp_path):
    pm = nb.load_parts_map(_write_map(tmp_path, _base_map(tmp_path)))
    inputs = [
        nb.RawInput("psd:0", "Layer 0", _rgba(4, 4, (0, 0, 2, 2)), True),
        nb.RawInput("hair.png", "hair", _rgba(4, 4, (0, 0, 2, 2)), True),
        nb.RawInput("extra.png", "extra", _rgba(4, 4, (0, 0, 2, 2)), True),
        nb.RawInput("empty.png", "empty", _rgba(4, 4), True),
    ]

    mapping, unused = nb.resolve_inputs(pm, inputs)

    assert mapping["body"].key == "psd:0" and mapping["hair_back"].key == "hair.png"
    assert unused == ["extra.png"]


def test_should_reject_part_whose_input_is_missing(tmp_path):
    pm = nb.load_parts_map(_write_map(tmp_path, _base_map(tmp_path)))

    with pytest.raises(ValueError, match="hair.png"):
        nb.resolve_inputs(pm, [nb.RawInput("psd:0", "L", _rgba(4, 4), True)])


# ----------------------------------------------------------------------------- template and sheet


def test_should_build_template_with_unique_ids_for_non_empty_inputs():
    inputs = [
        nb.RawInput("psd:0", "Background", _rgba(4, 4), True),
        nb.RawInput("psd:1", "Layer 1", _rgba(4, 4, (0, 0, 1, 1)), False),
        nb.RawInput("psd:2", "Layer-1", _rgba(4, 4, (0, 0, 1, 1)), True),
        nb.RawInput("9tail.png", "9tail", _rgba(4, 4, (0, 0, 1, 1)), True),
        nb.RawInput("psd:4", "###", _rgba(4, 4, (0, 0, 1, 1)), True),
    ]

    tpl = nb.build_template(inputs, "hero")

    assert tpl["format"] == "l2d-nb3-parts" and tpl["version"] == 1 and tpl["name"] == "hero"
    assert tpl["canvas"] == "default" and tpl["looks"] == {"default": {"source": "source.png", "switch_id": 0}}
    assert [i["input"] for i in tpl["inputs"]] == ["psd:0", "psd:1", "psd:2", "9tail.png", "psd:4"]
    assert tpl["inputs"][0] == {"input": "psd:0", "name": "Background", "size": [4, 4], "bbox": None, "visible": True}
    assert [p["id"] for p in tpl["parts"]] == ["Layer_1", "Layer_1_2", "p_9tail", "part_4"]
    assert tpl["parts"][0] == {"input": "psd:1", "id": "Layer_1", "group": "", "tags": []}


def test_should_render_labelled_contact_sheet(tmp_path):
    inputs = [nb.RawInput(f"psd:{i}", f"L{i}", _rgba(20, 40, (2, 2, 10, 10)), i % 2 == 0) for i in range(3)]

    out = nb.render_contact_sheet(inputs, tmp_path / "sheet.png", cols=2, tile_h=40)

    img = Image.open(out)
    assert img.size == (2 * 20, 2 * (40 + nb.SHEET_LABEL_H))


def test_cli_nb3_sheet_should_write_template_and_sheet(tmp_path, capsys):
    raw = tmp_path / "raw"
    _save(raw / "hair.png", _rgba(20, 30, (2, 2, 9, 9)))
    out = tmp_path / "out"

    code = lp.main(["nb3-sheet", str(raw), "-o", str(out), "--name", "hero"])

    assert code == 0
    tpl = json.loads((out / "parts_map.template.json").read_text(encoding="utf-8"))
    assert tpl["name"] == "hero" and tpl["parts"][0]["input"] == "hair.png"
    assert (out / "contact_sheet.png").is_file()
    summary = json.loads(capsys.readouterr().out)
    assert summary == {
        "inputs": 1,
        "sheet": str(out / "contact_sheet.png"),
        "template": str(out / "parts_map.template.json"),
    }


def test_cli_nb3_sheet_should_exit_2_on_bad_input(tmp_path, capsys):
    code = lp.main(["nb3-sheet", str(tmp_path / "missing"), "-o", str(tmp_path / "out")])

    assert code == 2
    assert "ERROR" in capsys.readouterr().err


def test_template_round_trip_should_validate_after_editing_source(tmp_path):
    inputs = [nb.RawInput("hair.png", "hair", _rgba(40, 60, (1, 1, 5, 5)), True)]
    tpl = copy.deepcopy(nb.build_template(inputs, "hero"))
    _save(tmp_path / "source.png", _rgba(40, 60, (1, 1, 5, 5)))

    pm = nb.load_parts_map(_write_map(tmp_path, tpl))

    assert pm["parts"][0]["id"] == "hair"


def test_pipeline_should_add_script_folder_to_sys_path_when_missing(monkeypatch):
    here = str(SCRIPTS_DIR)
    monkeypatch.setattr(sys, "path", [p for p in sys.path if p != here])

    mod = lp._load_nb3()

    assert mod is nb and sys.path[0] == here


# ----------------------------------------------------------------------------- registration


def _texture(w: int, h: int, box: tuple[int, int, int, int] | None = None) -> np.ndarray:
    """A smooth colour texture (ECC needs gradients), opaque inside ``box`` (default: all)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = 0.5 + 0.25 * np.sin(xx / 3) * np.cos(yy / 4) + 0.2 * np.sin((xx + yy) / 6)
    rgb = np.stack([base, 1 - base, 0.5 + 0.4 * np.sin(xx / 5)], axis=-1)
    arr = np.zeros((h, w, 4), np.uint8)
    arr[..., :3] = np.clip(rgb * 255, 0, 255).astype(np.uint8)
    x0, y0, x1, y1 = box or (0, 0, w, h)
    arr[y0:y1, x0:x1, 3] = 255
    return arr


def _shift(dx: float, dy: float) -> np.ndarray:
    return np.array([[1.0, 0.0, dx], [0.0, 1.0, dy]])


def _apply(m: np.ndarray, pts: list[tuple[float, float]]) -> np.ndarray:
    p = np.array(pts, np.float64)
    return p @ np.asarray(m)[:, :2].T + np.asarray(m)[:, 2]


def _pm(parts: list[dict], canvas=(200, 300), looks=None) -> dict:
    """An in-memory parts map like load_parts_map returns (sources are passed separately)."""
    full = []
    for p in parts:
        full.append({"group": "", "tags": [], "looks": None, "register": "canvas", "split": None,
                     "reproject": True, "check": True, "layout": True, **p})
    return {"name": "hero", "canvas": "a", "canvas_size": canvas, "looks": looks or {"a": {}, "b": {}},
            "look_parameter": "ParamOutfit", "face_midline_x": None, "parts": full}


def _raw_from_source(source: np.ndarray, truth: np.ndarray, raw_size: tuple[int, int]) -> np.ndarray:
    """The raw NB3 part whose true raw -> canvas transform is ``truth``."""
    inverse = nb.invert_affine(truth)
    return nb.warp_rgba(source, inverse, raw_size)


def _fake_ecc(outcomes):
    """An injected ECC: returns (or raises) the next outcome per call; records the sources it saw."""
    it = iter(outcomes)
    seen = []

    def ecc(part, source):
        seen.append(source)
        out = next(it)
        if isinstance(out, Exception):
            raise out
        return out

    ecc.seen = seen
    return ecc


def test_resize_matrix_should_map_pixel_centres_like_cv2_resize():
    m = nb.resize_matrix((100, 50), (200, 150))

    corners = _apply(m, [(-0.5, -0.5), (99.5, 49.5)])

    np.testing.assert_allclose(corners, [[-0.5, -0.5], [199.5, 149.5]])


def test_compose_and_invert_affine_should_round_trip():
    a = np.array([[1.1, 0.1, 3.0], [-0.05, 0.9, -2.0]])
    b = _shift(5, 7)

    ab = nb.compose_affine(a, b)

    np.testing.assert_allclose(_apply(ab, [(1, 2)]), _apply(a, _apply(b, [(1, 2)])))
    np.testing.assert_allclose(nb.compose_affine(nb.invert_affine(ab), ab), np.eye(2, 3), atol=1e-12)


def test_similarity_from_anchors_should_map_both_points():
    part = [(870.0, 980.0), (1190.0, 980.0)]
    source = [(655.0, 655.0), (795.0, 700.0)]

    m = nb.similarity_from_anchors(part, source)

    np.testing.assert_allclose(_apply(m, part), source, atol=1e-9)
    assert m[0, 0] == pytest.approx(m[1, 1]) and m[0, 1] == pytest.approx(-m[1, 0])


def test_warp_rgba_should_keep_identity_and_not_bleed_transparent_colour():
    img = np.zeros((20, 20, 4), np.uint8)
    img[..., 1] = 255  # transparent green must not leak into the edge
    img[5:15, 5:15] = (255, 0, 0, 255)

    same = nb.warp_rgba(img, np.eye(2, 3), (20, 20))
    moved = nb.warp_rgba(img, _shift(0.5, 0), (20, 20))

    np.testing.assert_array_equal(same[img[..., 3] > 0], img[img[..., 3] > 0])
    edge = moved[10, 5]
    assert 0 < edge[3] < 255 and edge[0] >= 250 and edge[1] <= 5
    assert moved[0, 0, 3] == 0 and tuple(moved[0, 0, :3]) == (0, 0, 0)


def test_warp_rgba_should_area_filter_strong_downscales():
    stripes = np.zeros((64, 64, 4), np.uint8)
    stripes[:, ::2, :3] = 255
    stripes[..., 3] = 255

    small = nb.warp_rgba(stripes, nb.similarity_from_anchors([(0, 0), (64, 0)], [(0, 0), (16, 0)]), (16, 16))

    inner = small[3:13, 3:13, 0].astype(int)
    assert abs(inner.mean() - 127.5) < 6 and inner.std() < 6


def test_match_share_should_count_close_opaque_pixels():
    src = _rgba(10, 10, (0, 0, 10, 10), color=(100, 100, 100))
    part = src.copy()
    part[:5, :, :3] = 140  # 40/255 off: no match
    part[9, :, 3] = 128  # semi-transparent: not counted

    share, n = nb.match_share(part, src)

    assert n == 90 and share == pytest.approx(40 / 90)
    assert nb.match_share(_rgba(10, 10), src) == (0.0, 0)


def test_describe_refine_should_split_scale_rotation_shear_and_shift():
    theta = np.radians(2.0)
    rot = np.array([[np.cos(theta), -np.sin(theta), 0.0], [np.sin(theta), np.cos(theta), 0.0]])
    shear = np.array([[1.0, np.tan(np.radians(1.5)), 0.0], [0.0, 1.0, 0.0]])
    scale = np.array([[1.02, 0.0, 0.0], [0.0, 0.97, 0.0]])
    m = nb.compose_affine(_shift(4, -3), nb.compose_affine(rot, nb.compose_affine(scale, shear)))

    d = nb.describe_refine(m, (0.0, 0.0))

    assert d["scale"] == pytest.approx([1.02, 0.97], abs=1e-6)
    assert d["rotation_deg"] == pytest.approx(2.0, abs=1e-6)
    assert d["shear_deg"] == pytest.approx(np.degrees(np.arctan(1.02 * np.tan(np.radians(1.5)) / 0.97)), abs=1e-6)
    assert d["shift"] == pytest.approx([4.0, -3.0])
    assert nb.describe_refine(_shift(1, 2), (50.0, 80.0))["shift"] == pytest.approx([1.0, 2.0])


@pytest.mark.parametrize(
    "desc,gain,fragment",
    [
        ({"scale": [1.031, 1.0], "rotation_deg": 0, "shear_deg": 0, "shift": [0, 0]}, 0.1, "scale"),
        ({"scale": [1.0, 0.969], "rotation_deg": 0, "shear_deg": 0, "shift": [0, 0]}, 0.1, "scale"),
        ({"scale": [1.0, 1.0], "rotation_deg": -1.0, "shear_deg": 0, "shift": [0, 0]}, 0.1, "rotation"),
        ({"scale": [1.0, 1.0], "rotation_deg": 0, "shear_deg": 1.0, "shift": [0, 0]}, 0.1, "shear"),
        ({"scale": [1.0, 1.0], "rotation_deg": 0, "shear_deg": 0, "shift": [4.0, 0]}, 0.1, "shift"),
        ({"scale": [1.0, 1.0], "rotation_deg": 0, "shear_deg": 0, "shift": [0, -6.0]}, 0.1, "shift"),
        ({"scale": [1.0, 1.0], "rotation_deg": 0, "shear_deg": 0, "shift": [0, 0]}, 0.0049, "gain"),
    ],
)
def test_refine_rejection_should_enforce_each_rule(desc, gain, fragment):
    assert fragment in nb.refine_rejection(desc, gain, (200, 300))


def test_refine_rejection_should_accept_within_limits():
    desc = {"scale": [1.03, 0.97], "rotation_deg": 0.99, "shear_deg": -0.99, "shift": [3.9, -5.9]}

    assert nb.refine_rejection(desc, 0.005, (200, 300)) is None


def test_ecc_refine_should_recover_a_shift_on_a_cropped_region():
    src = _texture(200, 300, (40, 60, 160, 240))
    part = nb.warp_rgba(src, _shift(-2.5, 1.5), (200, 300))

    refine = nb.ecc_refine(part, src)

    np.testing.assert_allclose(_apply(refine, [(100, 150)]), [[102.5, 148.5]], atol=0.2)


def test_ecc_refine_should_raise_when_overlap_is_too_small_or_ecc_fails():
    src = _texture(60, 60)
    tiny = _rgba(60, 60, (0, 0, 5, 5))
    flat = _rgba(60, 60, (0, 0, 60, 60), color=(90, 90, 90))

    with pytest.raises(nb.RefineError, match="too few"):
        nb.ecc_refine(tiny, src)
    with pytest.raises(nb.RefineError, match="ECC"):
        nb.ecc_refine(flat, src)


def test_register_should_recover_non_uniform_scale_and_shift_within_half_a_pixel():
    canvas = (200, 300)
    src = _texture(*canvas, (30, 40, 170, 260))
    raw_size = (188, 291)
    truth = nb.compose_affine(_shift(2.6, -1.8), nb.resize_matrix(raw_size, canvas))
    raw = _raw_from_source(src, truth, raw_size)
    pm = _pm([{"input": "body.png", "id": "body"}], canvas)

    regs = nb.register_parts(pm, {"body": nb.RawInput("body.png", "body", raw, True)}, {"a": src, "b": src})

    reg = regs["body"]
    assert reg.method == "ecc" and reg.reason is None and reg.group == "188x291"
    corners = [(0, 0), (raw_size[0], 0), (0, raw_size[1]), raw_size]
    assert np.abs(_apply(reg.matrix, corners) - _apply(truth, corners)).max() < 0.5
    assert reg.match > reg.match_resize + 0.005


def test_register_should_reject_a_worse_refine_and_fall_back_to_the_group_median():
    canvas = (200, 300)
    src = _texture(*canvas, (30, 40, 170, 260))
    raw_size = (190, 295)
    resize = nb.resize_matrix(raw_size, canvas)
    off_a, off_b, off_c = _shift(1.0, 0.0), _shift(2.0, 1.0), _shift(3.0, 2.0)
    truths = {"a": off_a, "b": off_b, "c": off_c, "hidden": off_b, "aligned": np.eye(2, 3)}
    raws = {k: _raw_from_source(src, nb.compose_affine(t, resize), raw_size) for k, t in truths.items()}
    mapping = {k: nb.RawInput(f"{k}.png", k, v, True) for k, v in raws.items()}
    pm = _pm([{"input": f"{k}.png", "id": k} for k in raws], canvas)
    # "hidden": ECC fails; "aligned": ECC returns a shift that makes it worse.
    ecc = _fake_ecc([off_a, off_b, off_c, nb.RefineError("ECC did not converge"), _shift(3.0, 0.0)])

    regs = nb.register_parts(pm, mapping, {"a": src, "b": src}, ecc=ecc)

    assert [regs[k].method for k in "abc"] == ["ecc"] * 3
    hidden = regs["hidden"]
    assert hidden.method == "group" and hidden.reason == "ECC did not converge"
    np.testing.assert_allclose(hidden.matrix, nb.compose_affine(off_b, resize))  # median of a, b, c
    assert hidden.match > hidden.match_resize
    report = hidden.report()
    assert report["method"] == "group" and report["group"] == "190x295" and len(report["matrix"]) == 2
    json.dumps(report)


def test_register_should_keep_plain_resize_when_the_group_median_lowers_the_match():
    canvas = (200, 300)
    src = _texture(*canvas, (30, 40, 170, 260))
    raw_size = (190, 295)
    resize = nb.resize_matrix(raw_size, canvas)
    truths = {"a": _shift(2.0, 1.0), "aligned": np.eye(2, 3)}
    raws = {k: _raw_from_source(src, nb.compose_affine(t, resize), raw_size) for k, t in truths.items()}
    mapping = {k: nb.RawInput(f"{k}.png", k, v, True) for k, v in raws.items()}
    pm = _pm([{"input": f"{k}.png", "id": k} for k in raws], canvas)
    ecc = _fake_ecc([_shift(2.0, 1.0), _shift(3.0, 0.0)])

    regs = nb.register_parts(pm, mapping, {"a": src, "b": src}, ecc=ecc)

    aligned = regs["aligned"]
    assert aligned.method == "resize" and aligned.match == aligned.match_resize
    assert "gain" in aligned.reason and "group median" in aligned.reason
    assert aligned.refine["shift"] == pytest.approx([3.0, 0.0])
    np.testing.assert_allclose(aligned.matrix, resize)


def test_register_should_keep_plain_resize_when_no_part_in_the_group_is_accepted():
    canvas = (200, 300)
    src = _texture(*canvas)
    raw = _raw_from_source(src, nb.resize_matrix((190, 295), canvas), (190, 295))
    other = _raw_from_source(src, nb.resize_matrix((180, 280), canvas), (180, 280))
    mapping = {
        "hair": nb.RawInput("hair.png", "hair", raw, True),
        "shoe": nb.RawInput("shoe.png", "shoe", other, True),
    }
    pm = _pm([{"input": "hair.png", "id": "hair"}, {"input": "shoe.png", "id": "shoe"}], canvas)
    ecc = _fake_ecc([nb.RefineError("ECC did not converge"), np.eye(2, 3)])

    regs = nb.register_parts(pm, mapping, {"a": src, "b": src}, ecc=ecc)

    assert regs["hair"].method == "resize" and regs["hair"].reason == "ECC did not converge"
    assert regs["hair"].refine is None
    np.testing.assert_allclose(regs["hair"].matrix, nb.resize_matrix((190, 295), canvas))
    assert regs["shoe"].method == "resize" and "gain" in regs["shoe"].reason


def test_register_should_measure_an_empty_part_around_the_canvas_centre_and_reject_it():
    canvas = (40, 60)
    pm = _pm([{"input": "e.png", "id": "empty"}], canvas)
    ecc = _fake_ecc([_shift(0.5, 0.0)])
    empty = nb.RawInput("e.png", "e", _rgba(*canvas), True)

    regs = nb.register_parts(pm, {"empty": empty}, {"a": _texture(*canvas)}, ecc=ecc)

    assert regs["empty"].method == "resize" and "gain" in regs["empty"].reason
    assert regs["empty"].refine["shift"] == pytest.approx([0.5, 0.0])
    json.dumps(regs["empty"].report())


def test_register_should_use_the_part_look_source():
    canvas = (40, 60)
    src_a, src_b = _texture(*canvas), _texture(*canvas)[::-1].copy()
    part = nb.RawInput("p.png", "p", _texture(*canvas), True)
    pm = _pm(
        [
            {"input": "p.png", "id": "every"},
            {"input": "p.png", "id": "only_b", "looks": ["b"]},
            {"input": "p.png", "id": "both", "looks": ["b", "a"]},
        ],
        canvas,
    )
    ecc = _fake_ecc([nb.RefineError("x")] * 3)

    nb.register_parts(pm, {"every": part, "only_b": part, "both": part}, {"a": src_a, "b": src_b}, ecc=ecc)

    assert [s is src_a for s in ecc.seen] == [True, False, True]


def test_register_should_place_anchor_and_none_parts_without_ecc():
    canvas = (200, 300)
    src = _texture(*canvas)
    sheet = nb.warp_rgba(src, nb.similarity_from_anchors([(60, 80), (140, 80)], [(0, 0), (160, 0)]), (256, 256))
    anchors = {"anchors": {"part": [(0.0, 0.0), (160.0, 0.0)], "source": [(60.0, 80.0), (140.0, 80.0)]}}
    pm = _pm(
        [
            {"input": "face.png", "id": "mouth", "register": anchors},
            {"input": "psd:0", "id": "body", "register": "none"},
        ],
        canvas,
    )
    mapping = {"mouth": nb.RawInput("face.png", "face", sheet, True), "body": nb.RawInput("psd:0", "b", src, True)}

    regs = nb.register_parts(pm, mapping, {"a": src, "b": src}, ecc=_fake_ecc([]))

    mouth, body = regs["mouth"], regs["body"]
    assert mouth.method == "anchors" and mouth.group is None and mouth.match > 0.9
    np.testing.assert_allclose(_apply(mouth.matrix, [(160, 0)]), [[140, 80]])
    assert body.method == "none" and body.match == 1.0
    np.testing.assert_array_equal(body.matrix, np.eye(2, 3))


def test_register_none_should_reject_a_part_on_another_canvas():
    pm = _pm([{"input": "x.png", "id": "x", "register": "none"}], (40, 60))

    with pytest.raises(ValueError, match="register"):
        nb.register_parts(pm, {"x": nb.RawInput("x.png", "x", _rgba(30, 60), True)}, {"a": _rgba(40, 60)})


def test_should_explain_how_to_get_opencv_when_it_is_missing(monkeypatch):
    real = nb.importlib.import_module

    def fake(name):
        if name == "cv2":
            raise ImportError("no cv2")
        return real(name)

    monkeypatch.setattr(nb.importlib, "import_module", fake)

    with pytest.raises(ValueError, match="opencv-python-headless"):
        nb.warp_rgba(_rgba(2, 2), np.eye(2, 3), (2, 2))


# ----------------------------------------------------------------------------- import (design §5)

W, H = 120, 160
BODY = (20, 30, 100, 150)
HAIR = (30, 10, 90, 70)
HAIR_RGB = (90, 60, 200)


def _paint(arr: np.ndarray, box, rgb=None, texture: np.ndarray | None = None) -> np.ndarray:
    x0, y0, x1, y1 = box
    if texture is not None:
        arr[y0:y1, x0:x1, :3] = texture[y0:y1, x0:x1, :3]
    else:
        arr[y0:y1, x0:x1, :3] = rgb
    arr[y0:y1, x0:x1, 3] = 255
    return arr


def _scene(tmp_path: Path, parts: list[dict], looks: dict[str, np.ndarray], canvas: str = "a", **extra) -> dict:
    """Write look sources and a parts map; return the loaded parts map."""
    spec = {}
    for i, (name, arr) in enumerate(looks.items()):
        _save(tmp_path / "src" / f"{name}.png", arr)
        spec[name] = {"source": f"src/{name}.png", "switch_id": i}
    data = {"format": "l2d-nb3-parts", "version": 1, "name": "hero", "canvas": canvas, "looks": spec,
            "parts": parts, **extra}
    return nb.load_parts_map(_write_map(tmp_path, data))


def _body_hair_scene(tmp_path: Path, *, hair_raw: np.ndarray | None = None, with_hair: bool = True):
    tex = _texture(W, H)
    source = _paint(_paint(np.zeros((H, W, 4), np.uint8), BODY, texture=tex), HAIR, HAIR_RGB)
    drift = np.zeros((H, W, 4), np.uint8)
    drifted = tex.copy()
    drifted[..., :3] = np.round((tex[..., :3].astype(np.float64) + 12) / 1.1).astype(np.uint8)
    body_raw = _paint(drift, BODY, texture=drifted)  # NB3 colour drift: source = 1.1 * raw - 12
    hair = hair_raw if hair_raw is not None else _paint(np.zeros((H, W, 4), np.uint8), HAIR, HAIR_RGB)
    parts = [{"input": "body.png", "id": "body", "group": "body", "tags": ["body"], "register": "none"}]
    if with_hair:
        parts.append({"input": "hair.png", "id": "hair", "group": "head/hair", "tags": ["hair"], "register": "none"})
    pm = _scene(tmp_path, parts, {"a": source})
    inputs = [nb.RawInput("body.png", "body", body_raw, True), nb.RawInput("hair.png", "hair", hair, True)]
    return pm, inputs, source


def test_layer_variants_should_follow_the_looks_rule():
    pm = {"looks": {"a": {"switch_id": 0}, "b": {"switch_id": 1}, "c": {"switch_id": 4}}, "look_parameter": "ParamLook"}

    def variants(looks):
        return nb.layer_variants(pm, {"looks": looks})

    assert variants(None) == [("", None)]
    assert variants(["c", "a", "b"]) == [("", None)]
    assert variants(["b"]) == [("", {"type": "switch", "parameter": "ParamLook", "switch_id": 1})]
    assert variants(["c", "a"]) == [
        ("-a", {"type": "switch", "parameter": "ParamLook", "switch_id": 0}),
        ("-c", {"type": "switch", "parameter": "ParamLook", "switch_id": 4}),
    ]


def test_fit_colour_should_recover_gain_and_offset():
    part = _texture(80, 60)[..., :3].reshape(-1, 3).astype(np.float64)
    source = part * np.array([1.1, 0.9, 1.0]) + np.array([-12.0, 8.0, 3.0])

    gain, offset = nb.fit_colour(part, source)

    np.testing.assert_allclose(gain, [1.1, 0.9, 1.0], atol=1e-6)
    np.testing.assert_allclose(offset, [-12.0, 8.0, 3.0], atol=1e-4)


def test_fit_colour_should_shift_a_flat_channel_without_a_gain():
    part = np.full((100, 3), 50.0)
    source = np.full((100, 3), 70.0)

    gain, offset = nb.fit_colour(part, source)

    np.testing.assert_allclose(gain, [1, 1, 1])
    np.testing.assert_allclose(offset, [20, 20, 20])


def test_fit_colour_should_clamp_a_gain_that_is_not_colour_drift():
    part = _texture(80, 60)[..., :3].reshape(-1, 3).astype(np.float64)
    source = part * np.array([0.4, 2.0, 1.0]) + 30.0  # dark, narrow parts: outliers drag the gain

    gain, offset = nb.fit_colour(part, source)

    np.testing.assert_allclose(gain, [0.8, 1.25, 1.0], atol=1e-6)
    np.testing.assert_allclose(gain * part.mean(axis=0) + offset, source.mean(axis=0))


def test_import_should_colour_match_reproject_and_write_the_layout(tmp_path):
    pm, inputs, source = _body_hair_scene(tmp_path)
    out = tmp_path / "out"

    report = nb.import_parts(pm, inputs, out)

    assert report["ok"] is True and report["failures"] == []
    assert report["looks"]["a"]["iou"] == pytest.approx(1.0)
    body = report["parts"]["body"]
    assert body["registration"]["method"] == "none"
    assert body["colour"]["applied"] is True and body["colour"]["pixels"] == 7200
    assert body["colour"]["gain"] == pytest.approx([1.1] * 3, abs=0.01)
    assert body["visible_fraction"] == pytest.approx(7200 / 9600)
    assert body["match_before"] > 0.99 and body["match_after"] == pytest.approx(1.0)
    assert body["flags"] == [] and body["layers"] == ["body"]
    layout = json.loads((out / "layout.json").read_text(encoding="utf-8"))
    assert layout["format"] == "psd2live-layout" and layout["canvas"] == {"width": W, "height": H}
    assert layout["groups"] == [
        {"path": "body", "visible": True, "opacity": 1.0},
        {"path": "head/hair", "visible": True, "opacity": 1.0},
    ]
    first = layout["layers"][0]
    assert first["id"] == "body" and first["tags"] == ["body"] and first["group"] == "body"
    assert first["rect"] == {"left": 12.0, "top": 22.0, "width": 96.0, "height": 136.0}
    assert first["image"] == {"path": "parts/00_body.png", "width": 96, "height": 136}
    assert "variant" not in first
    body_png = np.array(Image.open(out / "parts" / "00_body.png"))
    visible_px = body_png[140 - 22, 50 - 12]  # canvas (50, 140): visible body
    assert tuple(visible_px) == tuple(source[140, 50])
    hidden_px = body_png[50 - 22, 50 - 12].astype(int)  # canvas (50, 50): under the hair, colour-matched NB3
    assert np.abs(hidden_px[:3] - _texture(W, H)[50, 50, :3].astype(int)).max() <= 2  # the body, not the hair
    saved = json.loads((out / "import_report.json").read_text(encoding="utf-8"))
    assert saved["parts"]["hair"]["layers"] == ["hair"]
    for name in ("look_a.png", "parts_sheet.png"):
        assert (out / "qa" / name).is_file()


def test_import_should_keep_raw_colours_without_colour_match(tmp_path):
    pm, inputs, _ = _body_hair_scene(tmp_path)

    report = nb.import_parts(pm, inputs, tmp_path / "out", color_match=False)

    assert report["parts"]["body"]["colour"] == {"applied": False, "reason": "off"}


def test_import_should_fail_when_a_part_is_missing_from_a_look(tmp_path):
    pm, inputs, _ = _body_hair_scene(tmp_path, with_hair=False)

    report = nb.import_parts(pm, inputs, tmp_path / "out")

    assert report["ok"] is False
    assert report["looks"]["a"]["iou"] == pytest.approx(9600 / 10800)
    assert any("look a" in f and "IoU" in f for f in report["failures"])
    assert report["unused_inputs"] == ["hair.png"]


def test_import_should_fail_a_redrawn_part_and_honour_the_thresholds(tmp_path):
    redrawn = np.zeros((H, W, 4), np.uint8)
    redrawn = _paint(redrawn, HAIR, texture=_texture(W, H)[::-1].copy())
    pm, inputs, _ = _body_hair_scene(tmp_path, hair_raw=redrawn)

    strict = nb.import_parts(pm, inputs, tmp_path / "out")
    loose = nb.import_parts(pm, inputs, tmp_path / "out2", min_part_match=0.0, min_look_iou=0.5)

    assert strict["ok"] is False
    assert strict["parts"]["hair"]["match_before"] < 0.8
    assert any("part hair" in f and "generate it again" in f for f in strict["failures"])
    assert strict["parts"]["hair"]["match_after"] > 0.95
    assert loose["ok"] is True and loose["thresholds"] == {"min_look_iou": 0.5, "min_part_match": 0.0}


def test_import_should_flag_opaque_rects_tiny_visible_parts_and_unused_inputs(tmp_path):
    tex = _texture(W, H)
    source = _paint(np.zeros((H, W, 4), np.uint8), BODY, texture=tex)
    source = _paint(source, (50, 100, 56, 106), (250, 200, 190))
    back = _paint(np.zeros((H, W, 4), np.uint8), (22, 32, 98, 148), (10, 10, 10))
    body = _paint(np.zeros((H, W, 4), np.uint8), BODY, texture=tex)
    nose = _paint(np.zeros((H, W, 4), np.uint8), (50, 100, 56, 106), (250, 200, 190))
    parts = [
        {"input": "back.png", "id": "hair_back", "register": "none"},
        {"input": "body.png", "id": "body", "register": "none"},
        {"input": "nose.png", "id": "nose", "register": "none"},
    ]
    pm = _scene(tmp_path, parts, {"a": source})
    inputs = [
        nb.RawInput("back.png", "back", back, True),
        nb.RawInput("body.png", "body", body, True),
        nb.RawInput("nose.png", "nose", nose, True),
        nb.RawInput("spare.png", "spare", nose, True),
    ]

    report = nb.import_parts(pm, inputs, tmp_path / "out")

    assert report["parts"]["hair_back"]["flags"] == ["tiny-visible"]
    assert report["parts"]["hair_back"]["colour"] == {"applied": False, "reason": "0 visible pixels < 2000"}
    assert report["parts"]["nose"]["flags"] == ["opaque-rect"]
    assert report["parts"]["body"]["flags"] == []
    assert report["flags"] == ["unused-input: spare.png"]
    assert report["ok"] is True  # flags are warnings; the hidden back hair is not checked for match


def test_import_should_write_looks_as_switch_variants_and_reproject_per_look(tmp_path):
    upper, lower = (20, 30, 100, 90), (20, 90, 100, 150)
    top_rgb, grey_a, grey_b = (200, 40, 40), (100, 100, 100), (140, 140, 140)
    src_a = _paint(_paint(np.zeros((H, W, 4), np.uint8), BODY, grey_a), upper, top_rgb)
    src_b = _paint(_paint(np.zeros((H, W, 4), np.uint8), BODY, grey_b), lower, top_rgb)
    looks = {"a": src_a, "b": src_b, "c": src_b.copy()}
    parts = [
        {"input": "body.png", "id": "body", "register": "none"},
        {"input": "top_a.png", "id": "top", "looks": ["a"], "register": "none"},
        {"input": "top_bc.png", "id": "skirt", "looks": ["c", "b"], "register": "none"},
    ]
    pm = _scene(tmp_path, parts, looks, look_parameter="ParamLook")
    inputs = [
        nb.RawInput("body.png", "body", _paint(np.zeros((H, W, 4), np.uint8), BODY, (110, 110, 110)), True),
        nb.RawInput("top_a.png", "t", _paint(np.zeros((H, W, 4), np.uint8), upper, top_rgb), True),
        nb.RawInput("top_bc.png", "s", _paint(np.zeros((H, W, 4), np.uint8), lower, top_rgb), True),
    ]
    out = tmp_path / "out"

    report = nb.import_parts(pm, inputs, out, color_match=False)

    assert report["ok"] is True
    assert set(report["looks"]) == {"a", "b", "c"}
    layout = json.loads((out / "layout.json").read_text(encoding="utf-8"))
    ids = [(lay["id"], lay.get("variant")) for lay in layout["layers"]]
    assert ids == [
        ("body", None),
        ("top", {"type": "switch", "parameter": "ParamLook", "switch_id": 0}),
        ("skirt-b", {"type": "switch", "parameter": "ParamLook", "switch_id": 1}),
        ("skirt-c", {"type": "switch", "parameter": "ParamLook", "switch_id": 2}),
    ]
    assert report["parts"]["skirt"]["layers"] == ["skirt-b", "skirt-c"]
    assert all(re.fullmatch(r"[A-Za-z0-9_.:#-]{1,96}", lay["id"]) for lay in layout["layers"])  # PSD2Live layer ids
    assert "group" not in layout["layers"][0] and "tags" not in layout["layers"][0]
    body = np.array(Image.open(out / layout["layers"][0]["image"]["path"]))
    left, top = int(layout["layers"][0]["rect"]["left"]), int(layout["layers"][0]["rect"]["top"])
    assert tuple(body[40 - top, 60 - left, :3]) == grey_b  # visible only in b and c
    assert tuple(body[130 - top, 60 - left, :3]) == grey_a  # visible only in a


def test_import_should_leave_unchecked_parts_out_of_composite_and_occluders(tmp_path):
    pm, inputs, source = _body_hair_scene(tmp_path)
    mouth = _paint(np.zeros((H, W, 4), np.uint8), (40, 100, 80, 130), (255, 0, 0))
    data = json.loads((tmp_path / "parts_map.json").read_text(encoding="utf-8"))
    data["parts"].append({"input": "mouth.png", "id": "mouth_open", "register": "none", "reproject": False,
                          "check": False})
    pm = nb.load_parts_map(_write_map(tmp_path, data))
    inputs.append(nb.RawInput("mouth.png", "mouth", mouth, True))

    report = nb.import_parts(pm, inputs, tmp_path / "out")

    mouth_rep = report["parts"]["mouth_open"]
    assert mouth_rep["visible_fraction"] is None and mouth_rep["match_before"] is None
    assert mouth_rep["colour"] == {"applied": False, "reason": "check is off"}
    assert report["parts"]["body"]["visible_fraction"] == pytest.approx(7200 / 9600)
    assert report["looks"]["a"]["iou"] == pytest.approx(1.0) and report["ok"] is True
    saved = np.array(Image.open(tmp_path / "out" / "parts" / "02_mouth_open.png"))
    assert tuple(saved[8, 8, :3]) == (255, 0, 0)


def test_import_should_let_a_source_only_part_cover_without_writing_it(tmp_path):
    pm, inputs, source = _body_hair_scene(tmp_path)
    data = json.loads((tmp_path / "parts_map.json").read_text(encoding="utf-8"))
    data["parts"][1]["layout"] = False  # e.g. a closed mouth that a live open mouth replaces
    pm = nb.load_parts_map(_write_map(tmp_path, data))
    out = tmp_path / "out"

    report = nb.import_parts(pm, inputs, out)

    assert report["ok"] is True and report["looks"]["a"]["iou"] == pytest.approx(1.0)
    assert report["parts"]["hair"]["layers"] == []
    assert report["parts"]["body"]["visible_fraction"] == pytest.approx(7200 / 9600)
    layout = json.loads((out / "layout.json").read_text(encoding="utf-8"))
    assert [lay["id"] for lay in layout["layers"]] == ["body"]
    assert [g["path"] for g in layout["groups"]] == ["body"]
    body = np.array(Image.open(out / "parts" / "00_body.png"))
    assert np.abs(body[50 - 22, 50 - 12, :3].astype(int) - _texture(W, H)[50, 50, :3]).max() <= 2  # not the hair


def test_import_should_keep_nb3_pixels_on_parts_with_reproject_off(tmp_path):
    pm, inputs, _ = _body_hair_scene(tmp_path)
    data = json.loads((tmp_path / "parts_map.json").read_text(encoding="utf-8"))
    data["parts"][0]["reproject"] = False
    pm = nb.load_parts_map(_write_map(tmp_path, data))
    shifted = inputs[0].image.copy()
    shifted[..., :3] = np.clip(shifted[..., :3].astype(int) + 40, 0, 255).astype(np.uint8)
    inputs[0] = nb.RawInput("body.png", "body", shifted, True)

    report = nb.import_parts(pm, inputs, tmp_path / "out", color_match=False)

    body = report["parts"]["body"]
    assert body["match_after"] == body["match_before"] < 0.9


def test_import_should_not_colour_match_parts_with_reproject_off(tmp_path):
    pm, inputs, _ = _body_hair_scene(tmp_path)
    data = json.loads((tmp_path / "parts_map.json").read_text(encoding="utf-8"))
    data["parts"][0]["reproject"] = False
    pm = nb.load_parts_map(_write_map(tmp_path, data))
    raw = inputs[0].image.copy()
    out = tmp_path / "out"

    report = nb.import_parts(pm, inputs, out)

    assert report["parts"]["body"]["colour"] == {"applied": False, "reason": "reproject is off"}
    layer = next(lay for lay in json.loads((out / "layout.json").read_text(encoding="utf-8"))["layers"]
                 if lay["id"] == "body")
    x, y = int(layer["rect"]["left"]), int(layer["rect"]["top"])
    png = np.asarray(Image.open(out / layer["image"]["path"]).convert("RGBA"))
    window = raw[y:y + png.shape[0], x:x + png.shape[1]]
    assert np.array_equal(png[..., :3][png[..., 3] > 0], window[..., :3][png[..., 3] > 0])


def _split_scene(tmp_path: Path, eye_boxes, *, midline=None, with_face=True):
    source = _paint(np.zeros((H, W, 4), np.uint8), (30, 20, 90, 80), (230, 200, 180))
    eye = np.zeros((H, W, 4), np.uint8)
    for box in eye_boxes:
        source = _paint(source, box, (40, 40, 160))
        eye = _paint(eye, box, (40, 40, 160))
    parts = [{"input": "eye.png", "id": "eye_white", "tags": ["eye", "white"], "split": "lr", "register": "none"}]
    inputs = [nb.RawInput("eye.png", "eye", eye, True)]
    if with_face:
        parts.insert(0, {"input": "face.png", "id": "face", "tags": ["face"], "register": "none"})
        face = _paint(np.zeros((H, W, 4), np.uint8), (30, 20, 90, 80), (230, 200, 180))
        inputs.append(nb.RawInput("face.png", "face", face, True))
    extra = {} if midline is None else {"face_midline_x": midline}
    return _scene(tmp_path, parts, {"a": source}, **extra), inputs


def test_import_should_split_bilateral_parts_at_the_face_midline(tmp_path):
    pm, inputs = _split_scene(tmp_path, [(40, 40, 50, 50), (70, 40, 80, 50)])
    out = tmp_path / "out"

    report = nb.import_parts(pm, inputs, out)

    assert report["parts"]["eye_white"]["layers"] == ["eye_white_r", "eye_white_l"]
    assert report["warnings"] == []
    layers = {lay["id"]: lay for lay in json.loads((out / "layout.json").read_text(encoding="utf-8"))["layers"]}
    assert layers["eye_white_r"]["tags"] == ["eye", "white", "right"]
    assert layers["eye_white_l"]["tags"] == ["eye", "white", "left"]
    assert layers["eye_white_r"]["rect"]["left"] == 32.0 and layers["eye_white_l"]["rect"]["left"] == 62.0
    assert report["midline_x"] == pytest.approx(59.5)


ALPHA_TRACE = 5


def test_import_should_pass_a_part_variant_to_every_layer_of_it(tmp_path):
    pm, inputs = _split_scene(tmp_path, [(40, 40, 50, 50), (70, 40, 80, 50)])
    data = json.loads((tmp_path / "parts_map.json").read_text(encoding="utf-8"))
    data["parts"][1]["variant"] = {"type": "switch", "parameter": "ParamEyeExpr", "switch_id": 0}
    data["parts"][0]["variant"] = {"type": "toggle", "parameter": "ParamFace"}
    pm = nb.load_parts_map(_write_map(tmp_path, data))
    out = tmp_path / "out"

    nb.import_parts(pm, inputs, out)

    layers = {lay["id"]: lay for lay in json.loads((out / "layout.json").read_text(encoding="utf-8"))["layers"]}
    expr = {"type": "switch", "parameter": "ParamEyeExpr", "switch_id": 0}
    assert layers["eye_white_r"]["variant"] == expr and layers["eye_white_l"]["variant"] == expr
    assert layers["face"]["variant"] == {"type": "toggle", "parameter": "ParamFace"}


def test_import_should_drop_trace_alpha_before_cropping_and_finding_the_midline(tmp_path):
    pm, inputs = _split_scene(tmp_path, [(40, 40, 50, 50), (70, 40, 80, 50)])
    for raw in inputs:  # NB3 leaves alpha 1-15 specks across the canvas
        raw.image[150:152, 110:112] = (9, 9, 9, ALPHA_TRACE)
        raw.image[2, 2] = (9, 9, 9, ALPHA_TRACE)
    out = tmp_path / "out"

    report = nb.import_parts(pm, inputs, out)

    assert report["midline_x"] == pytest.approx(59.5) and report["warnings"] == []
    layers = {lay["id"]: lay for lay in json.loads((out / "layout.json").read_text(encoding="utf-8"))["layers"]}
    assert layers["face"]["rect"] == {"left": 22.0, "top": 12.0, "width": 76.0, "height": 76.0}
    assert layers["eye_white_r"]["rect"]["width"] == 26.0
    face_png = np.asarray(Image.open(out / layers["face"]["image"]["path"]))
    assert not ((face_png[..., 3] > 0) & (face_png[..., 3] < nb.ALPHA_EMPTY)).any()


def test_import_should_warn_when_a_piece_crosses_the_midline(tmp_path):
    pm, inputs = _split_scene(tmp_path, [(50, 40, 70, 50)], midline=60, with_face=False)

    report = nb.import_parts(pm, inputs, tmp_path / "out")

    assert report["midline_x"] == 60.0
    assert report["parts"]["eye_white"]["layers"] == ["eye_white_r", "eye_white_l"]
    assert report["warnings"] == ["eye_white: 1 piece crosses the face midline x=60.0 and is cut in two"]


def test_import_should_drop_an_empty_half_of_a_split(tmp_path):
    pm, inputs = _split_scene(tmp_path, [(40, 40, 50, 50)], midline=60, with_face=False)

    report = nb.import_parts(pm, inputs, tmp_path / "out")

    assert report["parts"]["eye_white"]["layers"] == ["eye_white_r"]


def test_import_should_need_a_midline_for_a_split(tmp_path):
    pm, inputs = _split_scene(tmp_path, [(40, 40, 50, 50)], with_face=False)

    with pytest.raises(ValueError, match="face_midline_x"):
        nb.import_parts(pm, inputs, tmp_path / "out")


def test_import_should_reject_a_part_that_lands_off_the_canvas(tmp_path):
    pm, inputs, _ = _body_hair_scene(tmp_path)
    data = json.loads((tmp_path / "parts_map.json").read_text(encoding="utf-8"))
    data["parts"][1]["register"] = {"anchors": {"part": [[0, 0], [10, 0]], "source": [[500, 500], [510, 500]]}}
    pm = nb.load_parts_map(_write_map(tmp_path, data))

    with pytest.raises(ValueError, match="hair.*empty"):
        nb.import_parts(pm, inputs, tmp_path / "out")


def test_cli_nb3_import_should_write_outputs_and_exit_by_the_checks(tmp_path, capsys):
    pm, inputs, _ = _body_hair_scene(tmp_path)
    raw = tmp_path / "raw"
    for i in inputs:
        _save(raw / i.key, i.image)
    faces = tmp_path / "faces"
    _save(faces / "spare.png", _rgba(W, H, (0, 0, 4, 4)))
    out = tmp_path / "out"

    code = lp.main(["nb3-import", str(raw), str(faces), "--map", str(tmp_path / "parts_map.json"), "-o", str(out)])

    assert code == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["ok"] is True and summary["layers"] == 2 and summary["looks"] == {"a": 1.0}
    assert summary["flags"] == ["unused-input: spare.png"] and summary["report"] == str(out / "import_report.json")
    strict = lp.main(["nb3-import", str(raw), "--map", str(tmp_path / "parts_map.json"), "-o", str(out),
                      "--min-look-iou", "1.01", "--no-color-match"])
    assert strict == 1
    assert "FAIL" in capsys.readouterr().err


def test_cli_nb3_import_should_reject_duplicate_input_keys(tmp_path, capsys):
    pm, inputs, _ = _body_hair_scene(tmp_path)
    for folder in ("r1", "r2"):
        _save(tmp_path / folder / "body.png", inputs[0].image)

    code = lp.main(["nb3-import", str(tmp_path / "r1"), str(tmp_path / "r2"), "--map",
                    str(tmp_path / "parts_map.json"), "-o", str(tmp_path / "out")])

    assert code == 2
    assert "body.png" in capsys.readouterr().err
