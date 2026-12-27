"""Parse an explicit, strict measurement contract from TOML."""

import math
import tomllib
from dataclasses import dataclass


class InputError(ValueError):
    """The source or profile needs correction before an audit can run."""


@dataclass(frozen=True)
class Channel:
    key: str
    label: str
    unit: str
    low: float | None
    high: float | None


@dataclass(frozen=True)
class Profile:
    time_column: str
    period_s: float
    channels: tuple[Channel, ...]


def _text(value: object, name: str, *, optional: bool = False) -> str:
    if not isinstance(value, str) or not value.isprintable() or len(value) > 80:
        raise InputError(f"{name} 应为不超过 80 字符的可打印文本")
    if not value.strip() and not optional:
        raise InputError(f"{name} 不能为空")
    return value.strip()


def _number(value: object, name: str) -> float:
    if type(value) not in (int, float) or not -math.inf < value < math.inf:
        raise InputError(f"{name} 必须是有限数字")
    try:
        return float(value)
    except OverflowError as exc:
        raise InputError(f"{name} 数字过大") from exc


def _check_keys(table: dict, allowed: set[str]) -> None:
    if extra := table.keys() - allowed:
        raise InputError(f"未知配置项：{', '.join(sorted(extra))}")


def parse_profile(text: str) -> Profile:
    try:
        data = tomllib.loads(text.removeprefix("\ufeff"))
    except (ValueError, RecursionError) as exc:
        raise InputError(f"TOML 格式错误：{exc}") from exc
    _check_keys(data, {"time_column", "period_s", "channels"})
    time = _text(data.get("time_column", "timestamp"), "time_column")
    period = _number(data.get("period_s"), "period_s")
    if not 0.000001 <= period <= 86400:
        raise InputError("period_s 应在 0.000001 到 86400 秒之间")
    if round(period, 6) != period:
        raise InputError("period_s 的精度不能高于微秒")
    table = data.get("channels")
    if not isinstance(table, dict) or not 1 <= len(table) <= 16:
        raise InputError("请定义 1 到 16 个 [channels.列名] 配置")
    channels = []
    for key, options in table.items():
        if _text(key, "列名") != key or key in {time, "source_line", "timestamp"}:
            raise InputError(f"通道列名重复、保留或含首尾空白：{key!r}")
        if key[0] in "+=@-":
            raise InputError(f"通道列名不能以公式符号开头：{key}")
        if not isinstance(options, dict):
            raise InputError(f"channels.{key} 必须是配置表")
        _check_keys(options, {"label", "unit", "low", "high"})
        label = _text(options.get("label", key), "label")
        unit = _text(options.get("unit", ""), "unit", optional=True)
        low = _number(options["low"], "low") if "low" in options else None
        high = _number(options["high"], "high") if "high" in options else None
        if low is not None and high is not None and low > high:
            raise InputError(f"{key} 的 low 不能大于 high")
        channels.append(Channel(key, label, unit, low, high))
    return Profile(time, period, tuple(channels))
