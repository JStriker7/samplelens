import pytest

from samplelens.profile import InputError, parse_profile


@pytest.mark.parametrize(
    ("config", "message"),
    [
        ("period_s=1", "1 到 16"),
        ("period_s=1\nchannels.x=1", "配置表"),
        ('period_s=1\n[channels.x]\nlabel="  "', "不能为空"),
        ("period_s=0.0000015\n[channels.x]", "微秒"),
        ("period_s=1\n[channels.x]\nhigh=" + "9" * 400, "过大"),
        ("period_s=1\n" + "".join(f"[channels.c{i}]\n" for i in range(17)), "1 到 16"),
    ],
)
def test_bad_contract_is_actionable(config, message):
    with pytest.raises(InputError, match=message):
        parse_profile(config)
