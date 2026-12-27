import csv
from io import StringIO

from samplelens.audit import audit
from samplelens.export import payload, write_issues, write_samples
from samplelens.profile import parse_profile
from samplelens.source import read_rows


def test_outputs_keep_original_lines_and_guard_spreadsheet_formulas():
    raw = """timestamp,x
2026-01-01 00:00:01,=2+2
2026-01-01 00:00:00,-12
@bad,1"""
    profile = parse_profile("period_s=1\n[channels.x]")
    result = audit(read_rows(StringIO(raw), profile), profile)
    issues = StringIO()
    write_issues(issues, result)
    events = list(csv.DictReader(StringIO(issues.getvalue())))
    assert events[0]["raw"] == "'=2+2"
    assert events[-1]["timestamp"] == "'@bad"
    assert payload(result, "test.csv")["issues"][0]["raw"] == "=2+2"
    points = StringIO()
    write_samples(points, result)
    assert list(csv.reader(StringIO(points.getvalue()))) == [
        ["source_line", "timestamp", "x"],
        ["3", "2026-01-01 00:00:00", "-12.0"],
        ["2", "2026-01-01 00:00:01", ""],
    ]
