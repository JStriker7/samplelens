from io import StringIO

import pytest

from samplelens.profile import InputError, parse_profile
from samplelens.source import Row, read_rows

CONFIG = """period_s = 5
time_column = "时刻"
[channels.T]
label = "温度"
unit = "℃"
low = -4
high = 30
"""


def rows(text):
    return list(read_rows(StringIO(text), parse_profile(CONFIG)))


def test_header_lookup_multiline_and_blank_lines():
    assert rows('T,note, 时刻 \n1,"a\nb",x\n\n 2,z,y\n') == [
        Row(2, "x", ["1"]),
        Row(5, "y", ["2"]),
    ]


def test_utf8_profile():
    profile = parse_profile("\ufeff" + CONFIG)
    assert profile.channels[0].label == "温度"
    assert profile.channels[0].low == -4
    assert profile.period_s == 5


@pytest.mark.parametrize(
    ("csv", "message"),
    [
        ("", "表头"),
        ("T,T,时刻", "重复"),
        ("时刻,T\n", "没有数据"),
        ("time,T", "缺少列"),
        ("时刻,T\n1,2,3", "第 2 行"),
        ('时刻,T\nx," open', "格式错误"),
        ("时刻,T\n1," + "0" * 129, "128"),
    ],
)
def test_errors(csv, message):
    with pytest.raises(InputError, match=message):
        rows(csv)


@pytest.mark.parametrize(
    "change",
    [
        "period_s = 0",
        "period_s = true",
        "period_s = nan",
        "period_s = 100000",
        "other = 3",
        "period_s = [",
    ],
)
def test_reject_invalid_configuration(change):
    with pytest.raises(InputError):
        parse_profile(CONFIG.replace("period_s = 5", change))


@pytest.mark.parametrize(
    "pair",
    [
        ("low = -4", "low = 50"),
        ("T]", "timestamp]"),
        ("T]", '"=formula"]'),
        ("high = 30", "hihg = 30"),
        ('label = "温度"', "label = false"),
    ],
)
def test_invalid_channels(pair):
    with pytest.raises(InputError):
        parse_profile(CONFIG.replace(*pair))


def test_size_limit(monkeypatch):
    monkeypatch.setattr("samplelens.source.MAX_CELLS", 1)
    with pytest.raises(InputError, match="拆分"):
        rows("时刻,T\nx,2\ny,3")
