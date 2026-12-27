from io import StringIO

import pytest

from samplelens.audit import Summary, audit
from samplelens.profile import InputError, parse_profile
from samplelens.source import read_rows

PROFILE = parse_profile("period_s=10\n[channels.t]\nlow=0\nhigh=20\n[channels.h]")


def scan(body, profile=PROFILE):
    return audit(read_rows(StringIO("timestamp,t,h\n" + body), profile), profile)


def test_source_order_vs_physical_time():
    result = scan("""2026-06-01 00:00:00,10,1
2026-06-01 00:00:30,12,2
2026-06-01 00:00:10,11,3
2026-06-01 00:00:30,99,4
2026-02-30 00:00:40,0,5
""")
    assert result.rows == 5
    assert [p.line for p in result.points] == [2, 4, 3]
    assert [p.missed for p in result.points] == [0, 0, 1]
    assert result.missed == 1
    assert [(e.line, e.code) for e in result.issues] == [
        (3, "gap"),
        (4, "reversal"),
        (5, "duplicate"),
        (6, "bad_time"),
    ]
    assert result.stats["t"] == Summary(3, 10, 12, 11)


@pytest.mark.parametrize(
    ("second", "missed"), [("14.999999", 0), ("15", 1), ("25", 2), ("20", 1)]
)
def test_boundary(second, missed):
    result = scan(f"2026-01-01T00:00:00,1,1\n2026-01-01T00:00:{second},1,2")
    assert result.missed == missed
    assert len(result.issues) == int(missed > 0)


def test_no_guessing_before_or_after_capture():
    result = scan("2026-01-01T00:00:00,0,0")
    assert result.issues == []
    assert result.stats["h"].average == 0


def test_bounds_and_unusable_channels():
    result = scan("""2026-01-01T00:00:00,0,
2026-01-01T00:00:10,20,nan
2026-01-01T00:00:20,21,inf
2026-01-01T00:00:30,-1,oops""")
    assert result.stats["t"] == Summary(2, 0, 20, 10)
    assert result.stats["h"] == Summary(0, None, None, None)
    assert result.points[-1].values == {"t": None, "h": None}
    assert [e.code for e in result.issues] == [
        "missing",
        "invalid",
        "high",
        "invalid",
        "low",
        "invalid",
    ]


def test_absolute_time_and_duplicate_first_wins():
    result = scan("2026-01-01T08:00:00+08:00,,1\n2026-01-01T00:00:00Z,9,2")
    assert len(result.points) == 1
    assert result.points[0].timestamp == "2026-01-01 00:00:00+00:00"
    assert result.stats["t"].valid == 0
    assert result.stats["h"].average == 1


def test_no_mixed_clocks():
    with pytest.raises(InputError, match="第 3 行"):
        scan("2026-01-01T00:00:00,1,2\n2026-01-01T00:00:01Z,3,4")


@pytest.mark.parametrize(
    "stamp", ["x", "2026-01-01", "2026-01-01 25:00:00", "2026-01-01T00:00:00+01:60"]
)
def test_no_valid_time(stamp):
    with pytest.raises(InputError, match="没有可用"):
        scan(f"{stamp},1,2")


def test_subsecond_profile_and_day_rollover():
    profile = parse_profile("period_s=0.1\n[channels.t]")
    result = scan("2026-01-01T23:59:59.9,1,2\n2026-01-02T00:00:00.2,3,4", profile)
    assert result.points[-1].seconds == 0.3
    assert result.missed == 2
