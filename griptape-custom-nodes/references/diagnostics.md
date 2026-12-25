# 故障排查：分层定位

**不要猜。** 按顺序走，每一层都能排除一类原因，走完必然定位到根因。

## 第 1 层：看日志

```powershell
$log = 'C:\Users\62492\AppData\Roaming\Griptape Nodes\logs\engine\engine.log'
Get-Content $log -Tail 4000 | Select-String 'ERROR|strict-mode|<你的节点名>'
```

关键信号：

| 日志片段 | 含义 | 下一步 |
|---|---|---|
| `Library 'X' is in FAILURE state` | 整个库挂了 | 走第 2 层 |
| `Failed to resolve "节点名"` | 单节点执行报错 | 看紧跟的错误行 |
| `strict-mode [runtime_execute/warning]` | 节点里存了实例私有属性 | 改成不留状态 |
| `Could not create Node ... Library not found` | 库没注册 | 走第 2 层 + 重载 |

## 第 2 层：定位 schema 字段

日志里往上翻，找这一段：

```
Failed to load library at '...griptape_nodes_library.json':
  ... failed to match the library schema due to: 1 validation error for LibrarySchema
  nodes.1.metadata.display_name
    Field required [type=missing, input_value={...}]
```

**字段名就在最后两行。** 常见缺失：`display_name`、`category`、`icon`、`description`。

补字段顺序：`category` → `description` → `display_name` → `icon`，四个都要有。

## 第 3 层：语法

```powershell
& 'D:\GriptapeNodes\yesapi_library\.venv\Scripts\python.exe' -m py_compile 'D:\GriptapeNodes\yesapi_library\<node>.py'
```

报 `IndentationError` / `SyntaxError` 就是代码问题。这一层能过，说明不是语法。

## 第 4 层：import + 实例化

必须用**引擎自带 Python**（只有它有 `griptape_nodes`）：

```powershell
$eng = 'C:\Users\62492\AppData\Local\ai.griptape.nodes.desktop\current\resources\engine-bundle\python\python.exe'
& $eng -c "import sys; sys.path.insert(0, r'D:\GriptapeNodes\yesapi_library'); import <module>; m.<Class>(name='probe'); print('OK')"
```

这一层能过，说明代码本身没问题。

> 用 scratch 的 venv 跑会 `ModuleNotFoundError: No module named 'griptape'` —— 那不是代码问题，是环境不对。

## 第 5 层：官方 schema 校验

```python
import json, io
from griptape_nodes.retained_mode.events.library_events import LibrarySchema
d = json.loads(io.open(r"D:\GriptapeNodes\yesapi_library\griptape_nodes_library.json", encoding="utf-8").read())
LibrarySchema(**d)
print("SCHEMA OK", len(d.nodes))
```

报错就是清单结构问题，回到第 2 层看字段。

## 第 6 层：比对时间戳

```powershell
Get-Item 'D:\GriptapeNodes\yesapi_library\griptape_nodes_library.json' | Select-Object LastWriteTime
```

把文件 mtime 和日志里最后一次报错时间比：

- **文件比报错新** → 磁盘已修好，但**引擎内存没刷新** → 重载库
- **文件比报错旧** → 文件本身还没修好 → 回去改

这一层是"改完还报错"的最常见原因。

---

## 症状 → 处置速查

| 症状 | 根因 | 处置 |
|---|---|---|
| 拖到画布就抖，参数区整块跳 | `multiline: True` / `soft_limits=True` | 去掉这两项 |
| 切 model 后参数面板反复刷新 | `after_value_set` 无条件写 `ui_options` | 只在范围真变时写一次 |
| 节点自己改自己参数，死循环 | `after_value_set` 里调 `set_parameter_value` | 同步函数幂等，值对就不写 |
| 批量建节点时多出重复节点、互相重叠 | 写请求超时被当失败重试 | 超时**不重试**；写前确认 `run_state=idle` |
| `strict-mode` 警告 | 存实例私有属性 / 运行期用 `ArtifactManager` | 不存状态；用 `handle_request` |
| **整库消失，节点全变 ErrorProxy** | 清单缺必填字段 | 补字段 → 重载库；**先别保存工作流** |
| 节点"成功却拿不到图、不停转" | 类级 `asyncio.Lock` 跨 loop 死锁 | 删锁；串行改 `threading.Lock` |
| 一个画布跑着，另一个点运行没反应 | `process()` 里 `time.sleep` 或同步轮询 | 改 `aprocess` + `asyncio.to_thread` |
| 参数输入框变灰、改不了 | `node.lock = True` | 右键 Unlock；**别给可调参数节点加锁** |
| `output_dir` 显示别的项目名 | 工作流存档旧值压过默认值 | 画布上清空该字段重新保存 |
| 改完只成功一次，第二次又不行 | ① 网络 TLS 超时 ② 存档钉死旧路径 | 先比两次运行配置差异，别先改代码 |
| 图生成了却报 `HTTP Error 500` | 下载阶段偶发 5xx | 下载加重试；`FAILURE` 有图也先救 |
| `RuntimeError: Event loop is closed`（httpx2） | 引擎侧 artifact 清理告警 | 与自研节点无关，不用改 |
| `ModuleNotFoundError: griptape` | 用了错误解释器 | 换引擎自带 Python |

---

## 重载库的三种方式

MCP 不暴露重载工具，任选其一：

1. **重启 Griptape Nodes**（最彻底）
2. 编辑器里 **Add Library**，重新指向 `griptape_nodes_library.json`
3. 改 `metadata.library_version`（如 `1.6.1` → `1.6.2`），让引擎当新版本重读

> **库出问题时先别保存工作流**，否则 ErrorProxy 会写进存档，恢复成本极高。
