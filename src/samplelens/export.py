"""Offline artifacts. Only create new destinations, never replace source data."""

import csv
import json
from dataclasses import asdict
from pathlib import Path
from typing import TextIO

from jinja2 import Environment, PackageLoader, StrictUndefined

from .audit import LABELS, Audit


def _sheet_text(text: str) -> str:
    # Raw cells are untrusted when opened in a spreadsheet. JSON stays lossless.
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def write_issues(stream: TextIO, result: Audit) -> None:
    out = csv.writer(stream)
    out.writerow(("source_line", "timestamp", "channel", "code", "raw", "detail"))
    for e in result.issues:
        out.writerow(
            (e.line, _sheet_text(e.timestamp), e.channel, e.code, _sheet_text(e.raw), e.detail)
        )


def write_samples(stream: TextIO, result: Audit) -> None:
    channels = [ch.key for ch in result.profile.channels]
    out = csv.writer(stream)
    out.writerow(["source_line", "timestamp", *channels])
    for point in result.points:
        out.writerow([point.line, point.timestamp, *(point.values[k] for k in channels)])


def payload(result: Audit, filename: str) -> dict:
    return {
        "schema": 1,
        "source": filename,
        "missed": result.missed,
        "labels": LABELS,
        **asdict(result),
    }


def render(data: dict) -> str:
    env = Environment(
        loader=PackageLoader("samplelens"), autoescape=True, undefined=StrictUndefined
    )
    env.policies["json.dumps_kwargs"] = {"ensure_ascii": False, "allow_nan": False}
    return env.get_template("index.html").render(data=data)


def save(result: Audit, filename: str, folder: Path) -> None:
    """Render first so a malformed template cannot leave a partial export."""
    data = payload(result, filename)
    html = render(data)
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "audit.json").open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, allow_nan=False, indent=2)
    for name, writer in (("issues.csv", write_issues), ("samples.csv", write_samples)):
        with (folder / name).open("x", encoding="utf-8-sig", newline="") as file:
            writer(file, result)
    with (folder / "index.html").open("x", encoding="utf-8") as file:
        file.write(html)
