# SampleLens · 采样巡检

物联网实验结束后，先检查采样记录，再用它计算均值或训练模型。SampleLens 在本地核对传感器 CSV 的时间轴与读数，保留异常对应的源行号。面向单设备、多通道、固定采样周期的实验。

![巡检示例，斜纹区表示断采，橙色点表示异常读数](docs/bench.png)

## 什么时候用

开发板每 30 秒上报一次温度、湿度和光照。实验结束后，你想知道断采从何时开始，哪个通道的均值受坏值影响，哪些行需要回原文件检查。用一个 CSV 配一个 TOML 规则文件，得到离线图表、逐行异常记录和整理后的数据。程序不上传日志，不需要数据库或服务端。

- 对时间轴检查无效时间、重复、回退和采样中断。
- 对每个通道检查缺失、非数值、非有限数值及上下限。异常读数不进入均值。
- 在图中切换通道、查看读数、按通道和类型筛选事件，从异常行点击“定位”。重复记录可跳到保留的首条。可打印当前通道和当前筛选下的事件。
- 输入只读，输出必须是新目录。不会猜测缺失值或覆盖原始日志。

## 快速运行

需要 Git、[uv](https://docs.astral.sh/uv/) 和 Python 3.11 以上版本。项目默认 Python 3.13，uv 可以按需下载解释器。首次安装依赖需要联网，安装后分析过程可离线进行。

```sh
git clone https://github.com/JStriker7/samplelens.git
cd samplelens
uv sync --locked
uv run --no-sync samplelens examples/bench.csv -p examples/bench.toml -o out/demo
```

用现代浏览器打开 `out/demo/index.html`，无需启动 Web 服务。再次运行请把 `-o` 改为未使用的目录，如 `out/demo-2`。示例为合成数据，无需接入硬件。

```text
输入 117 行 | 唯一时刻 115 | 预计漏采 6 次 | 异常 13 条
temp: 111/115 有效
rh: 113/115 有效
lux: 113/115 有效
```

**复核示例**　打开异常清单，选择“采样中断”。第 40 行到第 41 行间隔 150 秒，通常可以走过 5 个周期，其中最后一个时刻收到了记录，故估计漏采 4 次。第 91 行对应 90 秒间隔，估计漏采 2 次。清除筛选后，点击第 50 行的“定位”，可看到光照通道的 -1 lx 被排除。两次中断是两个事件，预计漏采次数合计为 6。

## 换成自己的日志

CSV 使用 UTF-8（允许 BOM）、逗号分隔、首行为唯一列名。额外列会被忽略。下面是最小输入 `capture.csv`。

```csv
timestamp,v
2026-05-14T09:00:00,3.2
2026-05-14T09:00:01,3.1
2026-05-14T09:00:04,5.9
```

新建 `rules.toml`。每个通道对应一个表，表名末段必须匹配 CSV 列名。单位和上下限可省略，边界值有效。

```toml
period_s = 1
time_column = "timestamp"

[channels.v]
label = "供电电压"
unit = "V"
low = 3.0
high = 3.6
```

```sh
uv run --no-sync samplelens capture.csv -p rules.toml -o out/voltage
```

此例第 4 行同时触发采样中断和高于上限。默认成功生成结果返回 0。添加 `--strict` 时，若存在任意事件则生成结果后返回 1，适合批处理。输入、配置或路径错误返回 2。用 `samplelens --help` 查看全部选项。

| 输出 | 用途 |
| --- | --- |
| index.html | 包含样式、脚本和数据的单文件视图。斜纹为中断，空值或无法解析的读数标在图底部。 |
| issues.csv | 每个事件一行，含源行、时间、通道、代码、原值和说明。gap 的 raw 为间隔秒数。可能被表格软件当成公式的原始文本加单引号前缀。 |
| samples.csv | 每个唯一时刻一行，按时间排序。无效单元格留空，不添加不存在的行。 |
| audit.json | 模式版本 1，内含规则、逐点结果、统计与事件。原值保留去除首尾空白后的文本。 |

**分享前请检查数据。** HTML 和 JSON 都含选中通道的实际读数。建议使用 out/ 存放结果，该目录已被 Git 忽略。

## 安装分发包

从 [Releases](https://github.com/JStriker7/samplelens/releases) 获取 Wheel，或在仓库运行 `uv build` 生成 Wheel 与 sdist。下面演示在仓库根目录使用独立环境安装本地构建的 Wheel。无需激活虚拟环境。

Windows PowerShell

```powershell
uv build
uv venv .venv-verify --python 3.13
uv pip install --python .venv-verify/Scripts/python.exe dist/samplelens-1.0.0-py3-none-any.whl
.\.venv-verify\Scripts\samplelens.exe examples/bench.csv -p examples/bench.toml -o out/installed
```

Linux 或 macOS

```sh
uv build
uv venv .venv-verify --python 3.13
uv pip install --python .venv-verify/bin/python dist/samplelens-1.0.0-py3-none-any.whl
.venv-verify/bin/samplelens examples/bench.csv -p examples/bench.toml -o out/installed
```

## 规则与限制

- 使用 `YYYY-MM-DD HH:MM:SS` 或 `YYYY-MM-DDTHH:MM:SS`，支持 1–6 位小数秒，允许 Z 或 ±HH:MM。带偏移量的时间统一为 UTC，同一文件不能混用有时区和无时区时间。
- 周期从 1 微秒到 86400 秒，支持最多 6 位小数。采样间隔达到 1.5 个周期即记为中断。有效率分母为保留的唯一时刻数，漏采量单独统计。详细算法见[设计说明](docs/design.md)。
- 每个文件限一台设备、1–16 个数值通道，最多 50,000 个选中读数（行数乘通道数）。CSV 最大 16 MiB，TOML 最大 64 KiB。时间与读数单元格最多 128 字符。通道名不要使用 timestamp、source_line、时间列名或以公式符号开头。多设备日志请先拆分。
- 适合短时定周期实验。调度抖动会影响漏采估计，无法识别采集开始之前或结束之后的丢包。需要高精度十进制的计量场景请注意程序采用浮点数。

## 开发和测试

```sh
uv sync --locked
uv run --no-sync pytest -q --cov=samplelens --cov-branch --cov-report=term-missing
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
```

测试以合成输入验证行号追溯、时区转换、边界值、超限、重复与乱序、严格退出码、输入拒绝及导出结果。Python 覆盖率不包括浏览器交互。前端可按上面的复核示例手动检查。

- `src/samplelens/profile.py` 和 `source.py` 校验 TOML 与读取 CSV。
- `audit.py` 处理时间、通道规则与统计，不读写文件。
- `export.py` 生成结果，`templates/` 提供离线 HTML、CSS 和原生 JavaScript。
- `cli.py` 管理命令行参数和退出状态。运行依赖为 [Click](https://github.com/pallets/click) 和 [Jinja](https://github.com/pallets/jinja)，完整版本见 [uv.lock](uv.lock)。

## 许可

[MIT](LICENSE) · JStriker7。开发过程中使用 OpenAI Codex 辅助设计、实现、测试和撰写使用文档。
