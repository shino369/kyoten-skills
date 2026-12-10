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
