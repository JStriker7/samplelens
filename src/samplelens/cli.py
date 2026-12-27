"""Entry point for batch and interactive use."""

from pathlib import Path

import click

from .audit import audit
from .export import save
from .profile import InputError, parse_profile
from .source import read_rows

FILE = click.Path(exists=True, dir_okay=False, readable=True, path_type=Path)


@click.command(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option()
@click.argument("source", type=FILE)
@click.option("-p", "--profile", type=FILE, required=True, help="TOML 采样周期和通道规则。")
@click.option(
    "-o", "--out", type=click.Path(path_type=Path), required=True, help="新建的结果目录。"
)
@click.option("--strict", is_flag=True, help="生成结果后，若存在异常则返回 1。")
def main(source: Path, profile: Path, out: Path, strict: bool) -> None:
    """巡检按时间采集的 UTF-8 CSV 文件 SOURCE。"""
    try:
        if source.stat().st_size > 16 * 1024**2 or profile.stat().st_size > 64 * 1024:
            raise InputError("CSV 上限为 16 MiB，配置上限为 64 KiB")
        rules = parse_profile(profile.read_text(encoding="utf-8-sig"))
        with source.open(encoding="utf-8-sig", newline="") as stream:
            result = audit(read_rows(stream, rules), rules)
        save(result, source.name, out)
    except FileExistsError as exc:
        raise click.UsageError(f"输出路径已存在，请另选新目录：{out}") from exc
    except UnicodeDecodeError as exc:
        raise click.UsageError("请将 CSV 和 TOML 保存为 UTF-8") from exc
    except (InputError, OSError) as exc:
        raise click.UsageError(str(exc)) from exc

    click.echo(
        f"输入 {result.rows} 行 | 唯一时刻 {len(result.points)} | 预计漏采 {result.missed} 次 | 异常 {len(result.issues)} 条"
    )
    for ch in rules.channels:
        stat = result.stats[ch.key]
        click.echo(f"{ch.key}: {stat.valid}/{len(result.points)} 有效")
    click.echo(f"查看 {out / 'index.html'}")
    if strict and result.issues:
        raise click.exceptions.Exit(1)
