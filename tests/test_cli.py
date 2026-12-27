import csv
import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from samplelens.cli import main

DEMO = Path(__file__).resolve().parents[1] / "examples"


def invoke(folder, source, profile, *options):
    return CliRunner().invoke(
        main, [str(source), "-p", str(profile), "-o", str(folder), *options]
    )


def test_demo(tmp_path):
    target = tmp_path / "out"
    res = invoke(target, DEMO / "bench.csv", DEMO / "bench.toml")
    assert res.exit_code == 0, res.output
    assert "117" in res.output and "111/115" in res.output
    assert {p.name for p in target.iterdir()} == {
        "audit.json",
        "samples.csv",
        "issues.csv",
        "index.html",
    }
    data = json.loads((target / "audit.json").read_text(encoding="utf8"))
    assert data["source"] == "bench.csv"
    assert [p["missed"] for p in data["points"] if p["missed"]] == [4, 2]
    assert data["rows"] == 117 and data["missed"] == 6
    assert len(data["issues"]) == 13
    assert data["stats"]["temp"]["average"] == pytest.approx(24.59937, abs=1e-5)
    with (target / "samples.csv").open(encoding="utf-8-sig", newline="") as stream:
        out = list(csv.DictReader(stream))
    assert len(out) == 115
    assert out[18]["temp"] == ""
    assert [r["timestamp"] for r in out] == sorted({r["timestamp"] for r in out})
    html = (target / "index.html").read_text(encoding="utf8")
    assert "<script src=" not in html
    embedded = html.split('<script id="data" type="application/json">')[1].split("</script>")[0]
    assert json.loads(embedded) == data


def files(tmp_path, content):
    profile = tmp_path / "规则.toml"
    profile.write_text("period_s=2\n[channels.t]", encoding="utf-8-sig")
    source = tmp_path / "读数.csv"
    source.write_bytes(content)
    return source, profile


def test_bom_and_clean_strict(tmp_path):
    args = files(tmp_path, "timestamp,t\n2026-10-12 00:01:02,11.5".encode("utf-8-sig"))
    res = invoke(tmp_path / "out", *args, "--strict")
    assert res.exit_code == 0, res.output
    assert "1/1" in res.output


def test_strict_still_exports_and_escapes_html(tmp_path):
    args = files(
        tmp_path, b"timestamp,t\n2026-10-12 00:01:02,</script><script>alert(1)</script>"
    )
    target = tmp_path / "out"
    res = invoke(target, *args, "--strict")
    assert res.exit_code == 1
    assert "0/1" in res.output
    html = (target / "index.html").read_text(encoding="utf8")
    assert "<script>alert(1)" not in html
    assert r"\u003cscript\u003ealert(1)" in html


def test_no_clobber(tmp_path):
    args = files(tmp_path, b"timestamp,t\n2026-10-12 00:01:02,9")
    marker = tmp_path / "index.html"
    marker.write_bytes(b"keep")
    res = invoke(tmp_path, *args)
    assert res.exit_code == 2
    assert "已存在" in res.output
    assert marker.read_bytes() == b"keep"
    assert not (tmp_path / "samples.csv").exists()


@pytest.mark.parametrize(
    ("raw", "message"),
    [(b"\xff", "UTF-8"), (b"timestamp,n\n1,2", "缺少列"), (b"timestamp,t\nx,2", "没有可用")],
)
def test_unusable_input_has_no_output(tmp_path, raw, message):
    target = tmp_path / "out"
    res = invoke(target, *files(tmp_path, raw))
    assert res.exit_code == 2
    assert message in res.output
    assert not target.exists()


def test_excessive_profile_size(tmp_path):
    config = tmp_path / "large.toml"
    config.write_bytes(b" " * 65537)
    res = invoke(tmp_path / "out", DEMO / "bench.csv", config)
    assert res.exit_code == 2 and "64 KiB" in res.output


def test_missing_source(tmp_path):
    res = invoke(tmp_path / "out", tmp_path / "absent.csv", DEMO / "bench.toml")
    assert res.exit_code == 2 and "absent.csv" in res.output
