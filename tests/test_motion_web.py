"""Motion viewer discovery, isolation, and capture serving."""

import json
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from vibqa.web.motion import register_motion_routes


def _client(root: Path) -> TestClient:
    app = FastAPI()
    register_motion_routes(app, root)
    return TestClient(app)


def _lab(root: Path, run: int = 12) -> tuple[Path, Path]:
    directory = root / "motion"
    directory.mkdir(parents=True)
    measurements = [{"summary": {"run": run, "flags": "</script>"}, "frames": [{"label": 321}]}]
    (directory / f"{run}.json").write_text(json.dumps(measurements), encoding="utf-8")
    review = directory / "review.html"
    review.write_text(
        "<!doctype html><html><title>Motion test</title><script>"
        f"const data={json.dumps(measurements)};"
        "const url='../artifacts/vib_run_'+data[0].summary.run+'/vib_f00321.png';"
        "</script></html>",
        encoding="utf-8",
    )
    capture = root / "artifacts" / f"vib_run_{run}" / "vib_f00321.png"
    capture.parent.mkdir(parents=True)
    Image.new("RGB", (1, 1)).save(capture)
    return review, capture


def test_motion_discovery_and_rendering(tmp_path: Path) -> None:
    root_review, _ = _lab(tmp_path)
    review, capture = _lab(tmp_path / "scratch" / "unified_20261213")
    (review.parent / "pair-12,18.json").write_text("{}", encoding="utf-8")
    os.utime(root_review, (1, 1))
    unrelated = tmp_path / "scratch" / "other" / "motion"
    unrelated.mkdir(parents=True)
    (unrelated / "review.html").write_text("<!doctype html><script>alert(1)</script>", encoding="utf-8")
    truncated = tmp_path / "scratch" / "truncated" / "motion"
    truncated.mkdir(parents=True)
    (truncated / "review.html").write_text('<!doctype html><script>const data=[{"summary":', encoding="utf-8")
    client = _client(tmp_path)

    index = client.get("/api/motion")
    assert index.status_code == 200
    payload = index.json()
    assert [lab["id"] for lab in payload["labs"]] == ["unified_20261213", "root"]
    latest = payload["latest"]
    assert latest == payload["labs"][0]
    assert latest["runs"] == latest["pairs"] == 1
    assert str(tmp_path) not in index.text

    page = client.get(latest["review_url"])
    assert page.status_code == 200
    policy = page.headers["content-security-policy"]
    assert "sandbox allow-scripts" in policy
    assert "allow-same-origin" not in policy
    assert "default-src 'none'" in policy
    assert "script-src 'unsafe-inline'" in policy
    assert "style-src 'unsafe-inline'" in policy
    assert "img-src 'self'" in policy
    assert "'artifacts/vib_run_'" in page.text and "../artifacts/" not in page.text
    assert "\\u003c/script\\u003e" in page.text
    assert client.get("/api/motion/other/review.html").status_code == 404

    png = client.get("/api/motion/unified_20261213/artifacts/vib_run_12/vib_f00321.png")
    assert png.status_code == 200
    assert png.headers["content-type"] == "image/png"
    assert png.headers["content-encoding"] == "identity"
    assert "private" in png.headers["cache-control"]
    assert png.content == capture.read_bytes()


def test_motion_large_png_streams_whole_file(tmp_path: Path) -> None:
    client = _client(tmp_path)
    _, capture = _lab(tmp_path)
    Image.frombytes("RGB", (640, 640), os.urandom(640 * 640 * 3)).save(capture)
    assert capture.stat().st_size > 1024 * 1024
    response = client.get("/api/motion/root/artifacts/vib_run_12/vib_f00321.png")
    assert response.status_code == 200
    assert response.content == capture.read_bytes()


def test_motion_empty_and_capture_scope(tmp_path: Path) -> None:
    client = _client(tmp_path)
    assert client.get("/api/motion").json() == {"latest": None, "labs": []}
    _, sample = _lab(tmp_path)
    other = sample.parent.with_name("vib_run_99")
    other.mkdir()
    (other / sample.name).write_bytes(sample.read_bytes())
    (sample.parent / "vib_f00323.png").write_text("not a png", encoding="utf-8")
    base = "/api/motion/root/artifacts"
    for url in (
        f"{base}/vib_run_99/vib_f00321.png",
        f"{base}/vib_run_12/vib_f00323.png",
        f"{base}/vib_run_12/Harness.log",
        f"{base}/vib_run_12/%2e%2e",
        f"{base}/vib_run_12/%2e%2e%5c%2e%2e%5creview.html",
        "/api/motion/%2e%2e/review.html",
    ):
        assert client.get(url).status_code == 404


def test_motion_rejects_symlink_paths(tmp_path: Path) -> None:
    _, outside = _lab(tmp_path / "outside")
    root = tmp_path / "root"
    _, capture = _lab(root)
    scratch = root / "scratch"
    scratch.mkdir()
    (root / "motion" / "99.json").write_text("{}", encoding="utf-8")
    pairs = (
        (scratch / "linked", tmp_path / "outside"),
        (capture.parent.with_name("vib_run_99"), outside.parent),
    )
    try:
        if os.name == "nt":
            # Junctions exercise the Windows reparse check without symlink privilege.
            from _winapi import CreateJunction

            for link, target in pairs:
                CreateJunction(str(target), str(link))
        else:
            for link, target in pairs:
                link.symlink_to(target, target_is_directory=True)
    except OSError as error:
        pytest.skip(f"directory links unavailable: {error}")
    client = _client(root)
    assert [lab["id"] for lab in client.get("/api/motion").json()["labs"]] == ["root"]
    assert client.get("/api/motion/linked/review.html").status_code == 404
    assert client.get("/api/motion/root/artifacts/vib_run_99/vib_f00321.png").status_code == 404
