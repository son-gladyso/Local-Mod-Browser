# 首次运行与来源配置

[English](#english) · [配置样例](../config/sources.example.json) · [示例目录](../examples/demo-game/catalog-data.json)

在项目根目录打开 PowerShell。只用示例测试时，先按 README 创建配置文件。已有配置请先备份，避免覆盖。

## 配置格式

`data\sources.json` 使用 UTF-8，顶层为数组或 `{"games": […]}`。每一项都需要以下四个非空文本字段。

| 字段 | 含义 | 示例值 |
| --- | --- | --- |
| `key` | 唯一且稳定的游戏标识 | `demo` |
| `title` | 侧栏标题 | `Demo Game` |
| `root` | 游戏资料根目录 | `../examples/demo-game` |
| `outputDir` | 包含 `catalog-data.json` 的目录 | `../examples/demo-game` |

相对目录从配置文件所在位置计算。设置 `LOCAL_MOD_BROWSER_SOURCES` 后，程序会改读指定文件，未找到该文件会报错。首次运行缺少默认文件时，程序仍允许打开空库。可选的 `archives` 是数组，每项需要非空的 `path`。额外字段会保留。

每个 `outputDir` 下的 `catalog-data.json` 应是 UTF-8 编码的数组。每项至少需要整数或整数字符串 `modId` 和非空名称 `name`。可选的 `paths` 是由非空路径字符串组成的数组。每个 JSON 对象内的字段名必须唯一。同一来源的 `archives` 路径不区分大小写，不可重复。归档中的 `modId` 和 `fileId` 如有值，也应是整数或整数字符串。编号必须在有符号 64 位整数范围内。每个目录内的正数 `modId` 不可重复，例如 `1` 和 `"01"` 视作同一编号。非正数编号仍使用本地路径区分。

重建时，缺少目录文件的来源会保留原有索引。目录格式错误会在写入任何来源前中止本次重建。只有确认要清空该来源的目录记录时才填写 `[]`。

重建只在归档路径能把一个已移除的文件编号唯一对应到一个全新编号时，才会自动迁移编辑、译文和搭配选择。遇到共享路径、编号拆分或合并时，个人记录会保留在原编号下。若搭配提示文件缺失，请核对版本和副本后重新选择。

## 常见问题

| 遇到的情况 | 如何处理和确认 |
| --- | --- |
| 运行时未准备好 | 运行 `python tools\bootstrap_runtime.py`，检查输出中的 `ok` 是否为 `true`。下载中断可重试，校验失败时保留错误信息，切勿跳过校验。 |
| 配置读不进去 | 运行 `.\.runtime\python.exe -X utf8 tools\check_sources.py`。按提示的行列或字段修复，例如 `games[1].outputDir` 表示第二项的输出目录。再次运行应显示有效条目数。此命令只读取配置。 |
| 没有游戏或 MOD | 检查 `outputDir` 下是否有 `catalog-data.json`。示例使用 `Test-Path .\examples\demo-game\catalog-data.json -PathType Leaf`，应返回 `True`。进入“资料与设置”重新建立索引，等待任务完成后核对游戏数量。 |
| 移动目录后文件离线 | 在“资料与设置 → 游戏资料位置”保存新根目录，再用一条已知记录核对路径。若只有索引目录移动，还要修改 `outputDir` 并重新建立索引。 |
| 读取失败或服务不可用 | 在启动器给出的本地地址打开 `/api/health`。服务恢复后用回车键激活“重新读取目录”。服务器内部错误可凭请求编号在数据库旁的 `diagnostics/errors.jsonl` 核对。对外只分享脱敏后的错误类别与请求编号，不上传数据库、运行时文件、路径或令牌。 |

## English

Run the checks from the project root in PowerShell. Back up any existing configuration first.

Use UTF-8 for `data\sources.json`. The top level accepts an array or an object with a `games` array. Every entry needs four non-empty strings. Use a stable unique `key`, a display `title`, a library `root` and an `outputDir` containing `catalog-data.json`. Both directories resolve relative to the configuration file. The `LOCAL_MOD_BROWSER_SOURCES` override must point to an existing file. A missing default file permits an empty first start. Optional `archives` entries need a non-empty `path`. Extra fields are preserved.

Use a UTF-8 array in each `outputDir/catalog-data.json`. Each entry needs an integer or integer-string `modId` and a nonblank `name`. If present, `paths` must be an array of nonblank path strings. Keep field names unique within each JSON object. Within each source, archive paths must be unique ignoring case. Any archive IDs must also be integers or integer strings. IDs must fit signed 64-bit integers. Positive `modId` values must be unique per catalog (for example, `1` and `"01"` identify the same record). Local entries with non-positive IDs still use their paths.

Rebuilding skips a missing catalog and keeps its previous index. An invalid catalog stops the rebuild before any source is published. Use `[]` only when you intend to clear the catalog records for that source.

Rebuilding moves edits, translations and profile selections only when archive paths uniquely link a removed file ID to a new one. Shared paths, splits and merges leave personal records under their original IDs. If a profile lists a missing file, check its version and copy before selecting it again.

| Symptom | Check and expected result |
| --- | --- |
| Runtime unavailable | Run `python tools\bootstrap_runtime.py` and look for `ok` set to `true`. Retry interrupted downloads and keep checksum verification enabled. |
| Invalid configuration | Run `.\.runtime\python.exe -X utf8 tools\check_sources.py`. Fix the indicated line and column or field. For example, `games[1].key` identifies the second entry. Rerun for a count of valid entries. This check only opens the configuration file. |
| Missing game or MOD | Verify that `Test-Path .\examples\demo-game\catalog-data.json -PathType Leaf` returns `True` for the demo. Check your own output directory, rebuild the index in 资料与设置 and confirm the game count after the job finishes. |
| Offline files after a move | Save the new root under 资料与设置 → 游戏资料位置. Reopen one known record to check the mapping. If the index moved separately, update `outputDir` and rebuild. |
| Connection or read failure | Open `/api/health` at the local address printed by the launcher. After recovery, press Enter on the retry button. Match the request ID to `diagnostics/errors.jsonl` beside the database for internal errors. Share only the redacted error category and request ID. Keep paths, tokens, runtime files and databases private. |

## Browser regression

With the optional Playwright dependencies installed, run `.\.runtime\python.exe -X utf8 tests\check_browser_states.py`. Set `$env:PLAYWRIGHT_CHANNEL="chrome"` to use an installed Chrome. The check starts and closes an isolated loopback fixture with synthetic records.
