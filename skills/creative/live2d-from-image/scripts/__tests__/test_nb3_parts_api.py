"""Tests for the nb3-parts API route in nb3_parts.py (no network: every call goes through a fake opener)."""

from __future__ import annotations

import base64
import io
import json
import socket
import sys
import urllib.error
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import live2d_pipeline as lp  # noqa: E402
import nb3_parts as nb  # noqa: E402

KEY = "test-key-0123456789"


def _png(w: int = 18, h: int = 32, color=(10, 20, 30, 255)) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(np.full((h, w, 4), color, np.uint8)).save(buf, format="PNG")
    return buf.getvalue()


def _response(*images: bytes, usage: dict | None = None, status: str = "completed", text: str | None = None) -> bytes:
    content = [{"type": "image", "mime_type": "image/png", "data": base64.b64encode(b).decode()} for b in images]
    if text is not None:
        content.append({"type": "text", "text": text})
    steps = [{"type": "thought", "signature": "x"}, {"type": "model_output", "content": content}]
    body = {"status": status, "steps": steps}
    if usage is not None:
        body["usage"] = usage
    return json.dumps(body).encode()


USAGE = {
    "total_input_tokens": 1000,
    "total_output_tokens": 2680,
    "output_tokens_by_modality": [{"modality": "image", "tokens": 1680}],
    "total_thought_tokens": 3000,
}


class FakeOpener:
    """Records each request and returns the queued replies (bytes) or raises the queued errors."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests: list[tuple[object, float]] = []

    def __call__(self, req, timeout):
        self.requests.append((req, timeout))
        reply = self.replies.pop(0)
        if isinstance(reply, BaseException):
            raise reply
        return reply

    def body(self, i: int = 0) -> dict:
        return json.loads(self.requests[i][0].data)


def _setup(tmp_path: Path, entries: list[dict], *, size=(18, 32)) -> tuple[Path, Path]:
    src = tmp_path / "source.png"
    src.write_bytes(_png(*size))
    plan = tmp_path / "plan.json"
    plan.write_text(json.dumps(entries), encoding="utf-8")
    return plan, src


# ----------------------------------------------------------------------------- plan


def test_load_plan_should_fill_defaults_and_resolve_refs(tmp_path):
    (tmp_path / "refs").mkdir()
    (tmp_path / "refs" / "eye.png").write_bytes(_png())
    plan, _ = _setup(tmp_path, [
        {"id": "iris", "prompt": "Output only the irises."},
        {"id": "split", "prompt": "Decompose.", "mode": "layers", "refs": ["refs/eye.png"]},
    ])

    entries = nb.load_plan(plan)

    assert entries[0] == {"id": "iris", "prompt": "Output only the irises.", "mode": "part", "refs": []}
    assert entries[1]["mode"] == "layers" and entries[1]["refs"] == [(tmp_path / "refs" / "eye.png").resolve()]


def test_load_plan_should_keep_refs_inside_the_plan_folder(tmp_path):
    outside = tmp_path / "private.png"
    outside.write_bytes(_png())
    (tmp_path / "work").mkdir()
    (tmp_path / "work" / "link.png").symlink_to(outside)
    for ref in ("../private.png", str(outside), "link.png"):
        plan, _ = _setup(tmp_path / "work", [{"id": "a", "prompt": "p", "refs": [ref]}])

        with pytest.raises(ValueError, match="ref must be inside the plan's folder"):
            nb.load_plan(plan)


@pytest.mark.parametrize(
    ("entries", "message"),
    [
        ({"id": "a"}, "plan must be a non-empty JSON list"),
        ([], "plan must be a non-empty JSON list"),
        (["x"], r"plan\[0\] must be an object"),
        ([{"id": "a", "prompt": "p", "seed": 1}], r"plan\[0\]: unknown key 'seed'"),
        ([{"id": "1a", "prompt": "p"}], r"plan\[0\]: id '1a'"),
        ([{"id": "a", "prompt": "p"}, {"id": "a", "prompt": "q"}], "duplicate id 'a'"),
        ([{"id": "a", "prompt": "  "}], r"plan\[0\]: prompt must be a non-empty string"),
        ([{"id": "a", "prompt": "p", "mode": "mask"}], "mode must be 'part' or 'layers'"),
        ([{"id": "a", "prompt": "p", "refs": "x.png"}], "refs must be a list of image paths"),
        ([{"id": "a", "prompt": "p", "refs": ["missing.png"]}], "ref not found"),
        ([{"id": "a", "prompt": "p", "refs": ["notes.txt"]}], "unsupported image type"),
    ],
)
def test_load_plan_should_reject_a_bad_plan(tmp_path, entries, message):
    (tmp_path / "notes.txt").write_text("x", encoding="utf-8")
    plan, _ = _setup(tmp_path, entries)

    with pytest.raises(ValueError, match=message):
        nb.load_plan(plan)


def test_load_plan_should_reject_invalid_json(tmp_path):
    plan = tmp_path / "plan.json"
    plan.write_text("{", encoding="utf-8")

    with pytest.raises(ValueError, match="plan.json is not valid JSON"):
        nb.load_plan(plan)


# ----------------------------------------------------------------------------- request pieces


@pytest.mark.parametrize(
    ("size", "ratio", "close"),
    [((1530, 2720), "9:16", True), ((2048, 2048), "1:1", True), ((1000, 1500), "2:3", True), ((1000, 1700), "9:16", False)],
)
def test_aspect_ratio_should_pick_the_nearest_supported_ratio(size, ratio, close):
    name, err = nb.aspect_ratio(size)

    assert name == ratio
    assert (err <= nb.ASPECT_TOLERANCE) is close


def test_build_request_should_prepend_shared_rules_to_parts_only(tmp_path):
    ref = tmp_path / "ref.jpg"
    Image.new("RGB", (4, 4)).save(ref)
    src = tmp_path / "s.png"
    src.write_bytes(_png())

    part = nb.build_request({"id": "a", "prompt": "Output only the iris.", "mode": "part", "refs": [ref]}, src, "9:16")
    layers = nb.build_request({"id": "b", "prompt": "Decompose.", "mode": "layers", "refs": []}, src, "9:16")

    assert [c["type"] for c in part["input"]] == ["image", "image", "text"]
    assert part["input"][1]["mime_type"] == "image/jpeg"
    assert part["input"][2]["text"] == nb.SHARED_RULES + "\n\nOutput only the iris."
    assert part["response_format"] == {"type": "image", "background": "transparent", "mime_type": "image/png",
                                       "aspect_ratio": "9:16", "image_size": "2K"}
    assert part["generation_config"] == {"thinking_level": "high"} and part["store"] is False
    assert part["model"] == "gemini-nano-banana-3"
    assert layers["input"][1]["text"] == "Decompose." and layers["response_format"]["background"] == "auto"


def test_build_request_should_reject_an_unsupported_source_type(tmp_path):
    src = tmp_path / "s.gif"
    src.write_bytes(b"GIF89a")

    with pytest.raises(ValueError, match="unsupported image type"):
        nb.build_request({"id": "a", "prompt": "p", "mode": "part", "refs": []}, src, "1:1")


def test_read_api_key_should_use_the_keychain_or_the_environment():
    calls = []

    def runner(cmd):
        calls.append(cmd)
        return 0, KEY + "\n"

    assert nb.read_api_key("gemini-api-key", env={}, runner=runner) == KEY
    assert calls == [["security", "find-generic-password", "-s", "gemini-api-key", "-w"]]
    assert nb.read_api_key(None, env={"GEMINI_API_KEY": " " + KEY + " "}, runner=runner) == KEY


@pytest.mark.parametrize(
    ("service", "env", "reply", "message"),
    [
        (None, {}, None, "set GEMINI_API_KEY or pass --keychain-service"),
        ("svc", {"GEMINI_API_KEY": KEY}, (44, ""), "no key in keychain service 'svc'"),
        ("svc", {}, (0, "\n"), "no key in keychain service 'svc'"),
    ],
)
def test_read_api_key_should_explain_a_missing_key(service, env, reply, message):
    with pytest.raises(ValueError, match=message):
        nb.read_api_key(service, env=env, runner=lambda cmd: reply)


def test_read_api_key_should_reject_a_key_a_header_cannot_carry_without_showing_it():
    bad = KEY + "\nextra"

    with pytest.raises(ValueError, match="cannot carry") as exc:
        nb.read_api_key(None, env={"GEMINI_API_KEY": bad})
    assert KEY not in str(exc.value)
    with pytest.raises(ValueError, match="cannot carry"):
        nb.read_api_key("svc", runner=lambda cmd: (0, bad))


def test_read_api_key_should_reject_a_service_that_looks_like_an_option():
    with pytest.raises(ValueError, match="keychain service"):
        nb.read_api_key("-a", runner=lambda cmd: (0, KEY))


def test_default_runner_should_return_the_exit_code_and_stdout():
    code, out = nb._run_command([sys.executable, "-c", "print('hi')"])

    assert code == 0 and out.strip() == "hi"


def test_default_opener_should_read_the_response(monkeypatch):
    seen = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    class Opener:
        def open(self, req, timeout):
            seen["timeout"] = timeout
            return Resp(b"payload")

    monkeypatch.setattr(nb, "_OPENER", Opener())

    assert nb._urlopen_read(object(), 12) == b"payload" and seen == {"timeout": 12}


def test_default_opener_should_not_follow_redirects():
    req = nb.urllib.request.Request(nb.API_URL, data=b"{}", headers={"x-goog-api-key": KEY})

    assert nb._NoRedirect().redirect_request(req, io.BytesIO(), 302, "Found", {}, "https://elsewhere.example") is None
    assert any(isinstance(h, nb._NoRedirect) for h in nb._OPENER.handlers)


# ----------------------------------------------------------------------------- one call


def test_call_api_should_send_the_key_header_and_return_images():
    opener = FakeOpener(_response(_png(), usage=USAGE))

    images, usage = nb.call_api({"model": "m"}, KEY, opener=opener)

    req, timeout = opener.requests[0]
    assert req.full_url == nb.API_URL and req.get_method() == "POST" and timeout == nb.API_TIMEOUT
    assert req.get_header("X-goog-api-key") == KEY and req.get_header("Api-revision") == nb.API_REVISION
    assert req.get_header("Content-type") == "application/json"
    assert len(images) == 1 and images[0][:8] == b"\x89PNG\r\n\x1a\n" and usage == USAGE


def test_call_api_should_redact_the_key_from_an_http_error():
    body = json.dumps({"error": {"message": f"bad key {KEY}", "code": "payment_required"}}).encode()
    err = urllib.error.HTTPError(nb.API_URL, 402, "Payment Required", {}, io.BytesIO(body))

    with pytest.raises(nb.ApiError) as exc:
        nb.call_api({}, KEY, opener=FakeOpener(err))

    assert "HTTP 402" in str(exc.value) and "[REDACTED]" in str(exc.value) and KEY not in str(exc.value)


def test_call_api_should_redact_before_cutting_a_long_error_body():
    body = ("x" * 995 + KEY).encode()
    err = urllib.error.HTTPError(nb.API_URL, 400, "Bad Request", {}, io.BytesIO(body))

    with pytest.raises(nb.ApiError) as exc:
        nb.call_api({}, KEY, opener=FakeOpener(err))

    assert KEY[:5] not in str(exc.value)


@pytest.mark.parametrize("error", [ValueError(f"Invalid header value {KEY!r}"), nb.http.client.BadStatusLine(KEY)])
def test_call_api_should_redact_the_key_from_a_client_error(error):
    with pytest.raises(nb.ApiError) as exc:
        nb.call_api({}, KEY, opener=FakeOpener(error))

    assert "request failed" in str(exc.value) and KEY not in str(exc.value)


@pytest.mark.parametrize(
    "error",
    [socket.timeout(f"timed out for {KEY}"), TimeoutError("timed out"), urllib.error.URLError(f"no route {KEY}")],
)
def test_call_api_should_redact_the_key_from_a_network_error(error):
    with pytest.raises(nb.ApiError) as exc:
        nb.call_api({}, KEY, opener=FakeOpener(error))

    assert "request failed" in str(exc.value) and KEY not in str(exc.value)


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (b"<html>", "not JSON"),
        (_response(status="failed"), "status 'failed'"),
        (json.dumps({"status": "failed", "error": {"message": "unsafe"}}).encode(), "unsafe"),
        (_response(text="I can't help with that."), "no image in the response: I can't help with that."),
    ],
)
def test_call_api_should_reject_a_response_without_images(reply, message):
    with pytest.raises(nb.ApiError, match=message):
        nb.call_api({}, KEY, opener=FakeOpener(reply))


def test_estimate_usd_should_price_input_images_and_text_with_thinking():
    cost = nb.estimate_usd(USAGE)

    assert cost == pytest.approx((1000 * 1.5 + 1680 * 30 + (1000 + 3000) * 7.5) / 1e6)
    assert nb.estimate_usd({}) == 0.0


# ----------------------------------------------------------------------------- the run


def test_run_plan_should_save_parts_and_layers_and_log_calls(tmp_path):
    plan, src = _setup(tmp_path, [
        {"id": "iris", "prompt": "Output only the irises."},
        {"id": "split", "prompt": "Decompose.", "mode": "layers"},
    ])
    opener = FakeOpener(_response(_png(), usage=USAGE), _response(_png(), _png(), _png(), usage=USAGE))
    out = tmp_path / "nb3_raw"
    ticks = iter([0.0, 104.5, 200.0, 454.0])

    summary = nb.run_plan(nb.load_plan(plan), src, out, KEY, opener=opener, clock=lambda: next(ticks))

    assert sorted(p.name for p in out.glob("*.png")) == ["iris.png", "split_0.png", "split_1.png", "split_2.png"]
    log = [json.loads(line) for line in (out / "calls.jsonl").read_text("utf-8").splitlines()]
    assert [e["id"] for e in log] == ["iris", "split"]
    assert log[0]["images"] == ["iris.png"] and log[0]["elapsed_s"] == 104.5 and log[0]["usage"] == USAGE
    assert log[0]["usd"] == pytest.approx(nb.estimate_usd(USAGE)) and "started" in log[0]
    assert summary["calls"] == 2 and summary["images"] == 4 and summary["failed"] is None
    assert summary["usd"] == pytest.approx(2 * nb.estimate_usd(USAGE)) and summary["warnings"] == []
    assert KEY not in (out / "calls.jsonl").read_text("utf-8")


def test_run_plan_should_keep_extra_images_of_a_part_with_a_warning(tmp_path):
    plan, src = _setup(tmp_path, [{"id": "iris", "prompt": "p"}])

    summary = nb.run_plan(nb.load_plan(plan), src, tmp_path / "out", KEY,
                          opener=FakeOpener(_response(_png(), _png())))

    assert sorted(p.name for p in (tmp_path / "out").glob("*.png")) == ["iris.png", "iris_1.png"]
    assert summary["warnings"] == ["iris: 2 images came back for one part; the extra ones are iris_1.png"]


def test_run_plan_should_run_only_the_listed_ids(tmp_path):
    plan, src = _setup(tmp_path, [{"id": "a", "prompt": "p"}, {"id": "b", "prompt": "q"}])
    opener = FakeOpener(_response(_png()))

    summary = nb.run_plan(nb.load_plan(plan), src, tmp_path / "out", KEY, only=["b"], opener=opener)

    assert summary["calls"] == 1 and (tmp_path / "out" / "b.png").exists()
    assert opener.body()["input"][1]["text"].endswith("q")
    with pytest.raises(ValueError, match="--only: unknown id 'c'"):
        nb.run_plan(nb.load_plan(plan), src, tmp_path / "out", KEY, only=["c"], opener=opener)


def test_run_plan_should_stop_at_the_first_failure_and_list_the_rest(tmp_path):
    plan, src = _setup(tmp_path, [{"id": "a", "prompt": "p"}, {"id": "b", "prompt": "q"}, {"id": "c", "prompt": "r"}])
    err = urllib.error.HTTPError(nb.API_URL, 500, "Server Error", {}, io.BytesIO(b"oops"))
    opener = FakeOpener(_response(_png(), usage=USAGE), err)

    summary = nb.run_plan(nb.load_plan(plan), src, tmp_path / "out", KEY, opener=opener)

    assert summary["failed"] == "b" and summary["remaining"] == ["b", "c"] and summary["calls"] == 2
    assert "HTTP 500" in summary["error"]
    log = [json.loads(line) for line in (tmp_path / "out" / "calls.jsonl").read_text("utf-8").splitlines()]
    assert "error" in log[1] and "images" not in log[1]


def test_run_plan_should_warn_when_the_source_aspect_is_not_supported(tmp_path):
    plan, src = _setup(tmp_path, [{"id": "a", "prompt": "p"}], size=(20, 34))
    opener = FakeOpener(_response(_png()))

    summary = nb.run_plan(nb.load_plan(plan), src, tmp_path / "out", KEY, opener=opener)

    assert opener.body()["response_format"]["aspect_ratio"] == "9:16"
    assert summary["warnings"][0].startswith("source 20x34 is not a supported aspect ratio")


# ----------------------------------------------------------------------------- CLI


def test_cli_nb3_parts_should_run_the_plan_and_print_a_summary(tmp_path, monkeypatch, capsys):
    plan, src = _setup(tmp_path, [{"id": "iris", "prompt": "p"}], size=(20, 34))
    opener = FakeOpener(_response(_png(), usage=USAGE))
    monkeypatch.setattr(nb, "_urlopen_read", opener)
    monkeypatch.setenv("GEMINI_API_KEY", KEY)

    code = lp.main(["nb3-parts", "--plan", str(plan), "--source", str(src), "--out", str(tmp_path / "raw")])

    captured = capsys.readouterr()
    summary = json.loads(captured.out)
    assert code == 0 and summary["images"] == 1 and summary["calls"] == 1
    assert "iris (part): 1 image" in captured.err and KEY not in captured.out + captured.err
    assert "WARNING: source 20x34 is not a supported aspect ratio" in captured.err
    assert "1 images from 1 calls, list price about $0.08" in captured.err


def test_cli_nb3_parts_should_exit_1_on_a_failed_call_and_2_without_a_key(tmp_path, monkeypatch, capsys):
    plan, src = _setup(tmp_path, [{"id": "a", "prompt": "p"}, {"id": "b", "prompt": "q"}])
    err = urllib.error.HTTPError(nb.API_URL, 402, "Payment Required", {}, io.BytesIO(b"credits depleted"))
    monkeypatch.setattr(nb, "_urlopen_read", FakeOpener(err))
    monkeypatch.setattr(nb, "_run_command", lambda cmd: (0, KEY))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    args = ["nb3-parts", "--plan", str(plan), "--source", str(src), "--out", str(tmp_path / "raw")]

    code = lp.main(args + ["--keychain-service", "gemini-api-key", "--only", "b,a"])

    captured = capsys.readouterr()
    assert code == 1 and "retry with --only a,b" in captured.err and KEY not in captured.out + captured.err
    assert lp.main(args) == 2
    assert "GEMINI_API_KEY" in capsys.readouterr().err
