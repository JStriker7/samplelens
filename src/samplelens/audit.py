"""Separate file-order diagnostics from chronological sampling checks."""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from statistics import mean

from .profile import Channel, InputError, Profile
from .source import Row

STAMP = re.compile(
    r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?"
)
LABELS = {
    "bad_time": "时间无效",
    "duplicate": "重复时刻",
    "reversal": "时间回退",
    "gap": "采样中断",
    "missing": "读数缺失",
    "invalid": "读数无效",
    "low": "低于下限",
    "high": "高于上限",
}


@dataclass(frozen=True)
class Issue:
    line: int
    timestamp: str
    channel: str
    code: str
    raw: str
    detail: str


@dataclass
class Point:
    line: int
    timestamp: str
    values: dict[str, float | None]
    seconds: float = 0
    missed: int = 0


@dataclass(frozen=True)
class Summary:
    valid: int
    minimum: float | None
    maximum: float | None
    average: float | None


@dataclass(frozen=True)
class Audit:
    profile: Profile
    rows: int
    points: list[Point]
    issues: list[Issue]
    stats: dict[str, Summary]

    @property
    def missed(self) -> int:
        return sum(point.missed for point in self.points)


def _parse_time(raw: str) -> datetime | None:
    if not STAMP.fullmatch(raw):
        return None
    try:
        stamp = datetime.fromisoformat(raw)
        return stamp.astimezone(UTC) if stamp.tzinfo else stamp
    except (ValueError, OverflowError):
        return None


def _reading(raw: str, channel: Channel) -> tuple[float | None, str, str]:
    if not raw:
        return None, "missing", "空单元格"
    try:
        value = float(raw)
    except ValueError:
        value = math.nan
    if not math.isfinite(value) or "_" in raw:
        return None, "invalid", "需要有限数值"
    if channel.low is not None and value < channel.low:
        return None, "low", f"下限 {channel.low:g} {channel.unit}".strip()
    if channel.high is not None and value > channel.high:
        return None, "high", f"上限 {channel.high:g} {channel.unit}".strip()
    return value, "", ""


def _summarize(points: list[Point], key: str) -> Summary:
    numbers = [v for p in points if (v := p.values[key]) is not None]
    if not numbers:
        return Summary(0, None, None, None)
    return Summary(len(numbers), min(numbers), max(numbers), mean(numbers))


def audit(rows: Iterable[Row], profile: Profile) -> Audit:
    """Keep first occurrences, then detect outages on a sorted, unique time axis."""
    issues: list[Issue] = []
    unique: dict[datetime, Point] = {}
    previous = None
    count = 0
    for row in rows:
        count += 1
        stamp = _parse_time(row.stamp)
        if stamp is None:
            issues.append(Issue(row.line, row.stamp, "", "bad_time", row.stamp, "跳过该行"))
            continue
        if previous is not None and previous.tzinfo != stamp.tzinfo:
            raise InputError(f"第 {row.line} 行混用了带时区和不带时区的时间")
        time = stamp.isoformat(sep=" ")
        if stamp in unique:
            issues.append(
                Issue(
                    row.line,
                    time,
                    "",
                    "duplicate",
                    row.stamp,
                    f"保留第 {unique[stamp].line} 行",
                )
            )
            continue
        if previous is not None and stamp < previous:
            issues.append(Issue(row.line, time, "", "reversal", row.stamp, "已按时间重排"))
        previous = stamp
        values = {}
        for channel, raw in zip(profile.channels, row.readings, strict=True):
            value, code, detail = _reading(raw, channel)
            values[channel.key] = value
            if code:
                issues.append(Issue(row.line, time, channel.key, code, raw, detail))
        unique[stamp] = Point(row.line, time, values)

    if not unique:
        raise InputError("没有可用的时间记录，请检查日期、时分秒及格式")
    stamps = sorted(unique)
    period = round(profile.period_s * 1_000_000)
    before = stamps[0]
    for stamp in stamps:
        point = unique[stamp]
        point.seconds = (stamp - stamps[0]).total_seconds()
        delta = (stamp - before) // timedelta(microseconds=1)
        # Round half up in integer microseconds; don't bridge a 1.5-period gap.
        point.missed = max(0, (2 * delta + period) // (2 * period) - 1)
        if point.missed:
            issues.append(
                Issue(
                    point.line,
                    point.timestamp,
                    "",
                    "gap",
                    str(delta / 1_000_000),
                    f"距第 {unique[before].line} 行 {delta / 1_000_000:g} 秒，估计漏 {point.missed} 次",
                )
            )
        before = stamp
    points = [unique[stamp] for stamp in stamps]
    issues.sort(key=lambda event: event.line)
    stats = {c.key: _summarize(points, c.key) for c in profile.channels}
    return Audit(profile, count, points, issues, stats)
