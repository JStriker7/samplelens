"""CSV ingestion with physical source line tracking."""

import csv
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TextIO

from .profile import InputError, Profile

MAX_CELLS = 50_000


@dataclass(frozen=True)
class Row:
    line: int
    stamp: str
    readings: list[str]


def read_rows(stream: TextIO, profile: Profile) -> Iterator[Row]:
    """Yield the first physical line of each record, even for multiline CSV."""
    reader = csv.reader(stream, strict=True)
    try:
        header = [key.strip() for key in next(reader, [])]
        if not header or not all(header) or len(set(header)) != len(header):
            raise InputError("表头缺失、存在空列名或重复列名")
        names = [profile.time_column, *(c.key for c in profile.channels)]
        if missing := [key for key in names if key not in header]:
            raise InputError(f"CSV 缺少列：{', '.join(missing)}")
        time, *columns = [header.index(name) for name in names]
        count = 0
        while True:
            line = reader.line_num + 1
            row = next(reader, None)
            if row is None:
                break
            if not row:
                continue
            count += 1
            if count * len(columns) > MAX_CELLS:
                raise InputError(f"超过 {MAX_CELLS} 个选中读数，请按时间段拆分")
            if len(row) != len(header):
                raise InputError(f"第 {line} 行有 {len(row)} 列，表头有 {len(header)} 列")
            if any(len(row[i]) > 128 for i in [time, *columns]):
                raise InputError(f"第 {line} 行时间或读数字段超过 128 字符")
            yield Row(line, row[time].strip(), [row[i].strip() for i in columns])
        if not count:
            raise InputError("表头之后没有数据")
    except csv.Error as exc:
        raise InputError(f"第 {reader.line_num} 行 CSV 格式错误：{exc}") from exc
