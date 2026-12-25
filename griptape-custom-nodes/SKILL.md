---
name: griptape-custom-nodes
description: "在 Griptape Nodes 建或改自研节点，以及排查抖动、整库消失变 ErrorProxy、有图却报错等问题时使用。"
tags: ["griptape", "节点", "自习"]
---

# Griptape 自研节点：建与修

结论来自 `D:\GriptapeNodes\yesapi_library` 的真实事故。

## When to Use

- 新建节点（生图/视频/音乐/语音/Agent）
- 改现有节点的参数、模型列表、返回码
- 节点抖动、参数刷新、参数灰掉改不了
- 整库消失、节点变 ErrorProxy
- "成功却不结束"、"有图却报错"、"多画布点运行没反应"

## 环境

| 项 | 值 |
|---|---|
| 库目录 | `D:\GriptapeNodes\yesapi_library` |
| 清单 | `griptape_nodes_library.json` |
| 引擎 Python | `C:\Users\62492\AppData\Local\ai.griptape.nodes.desktop\current\resources\engine-bundle\python\python.exe`（**只有它装了 griptape_nodes**） |
| 日志 | `C:\Users\62492\AppData\Roaming\Griptape Nodes\logs\engine\engine.log` |
| 工作区 | `D:\GriptapeNodes`，输出 `D:\GriptapeNodes\outputs` |
| MCP | `http://127.0.0.1:8125/mcp/`，需 token，否则 401 |

scratch 的 venv 没装 griptape_nodes，只能跑 `py_compile`，不能验 import。

## Procedure

### 1. 先读接口文档

抓文档原文，抄下：URL、method、body 字段、**每个返回码含义**、任务状态取值、产物字段名。特别留意"不是错误也不是成功"的中间码（如 MJ 的 `22` 排队、`23` 队列满，两者 `result` 里仍有有效 taskId）。模型名/版本怎么传（固定名？`--v` 尾缀？）不确定就问，别编。

### 2. 照不抖的节点写

模板：`sd2_video.py`、`grsai_image_gen.py`。常量（模型列表、模式、返回码集合）放模块级。遵守下面"硬准则"。

### 3. scratch 里用引擎 Python 自测

```powershell
$eng = 'C:\Users\62492\AppData\Local\ai.griptape.nodes.desktop\current\resources\engine-bundle\python\python.exe'
& $eng 'C:\path\to\probe.py'
```

确认：能 import、能实例化、参数数对、下拉正确、`hasattr(node,'aprocess')`、`output_dir` 默认 `{outputs}/...`。

### 4. 入库并登记清单

```powershell
Copy-Item '<scratch>\xxx.py' 'D:\GriptapeNodes\yesapi_library\xxx.py' -Force
```

清单用**插入一行**方式加项，`metadata` 四字段齐全：

```json
{
  "class_name": "ComfyMJ",
  "file_path": "comfy_mj.py",
  "metadata": {
    "category": "YesAPI",
    "description": "...",
    "display_name": "Comfy-MJ",
    "icon": "Image"
  }
}
```

### 5. 跑满校验

```powershell
& 'D:\GriptapeNodes\yesapi_library\.venv\Scripts\python.exe' -m py_compile 'D:\GriptapeNodes\yesapi_library\<node>.py'
```

```python
# check.py，用 $eng 跑
import json, io, sys, importlib
base = r"D:\GriptapeNodes\yesapi_library"
d = json.loads(io.open(base + r"\griptape_nodes_library.json", encoding="utf-8").read())
req = ("category", "description", "display_name", "icon")
for n in d["nodes"]:
    md = n.get("metadata") or {}
    miss = [k for k in req if not md.get(k)]
    assert not miss, f"{n.get('class_name')} missing {miss}"
from griptape_nodes.retained_mode.events.library_events import LibrarySchema
LibrarySchema(**d)
sys.path.insert(0, base)
for n in d["nodes"]:
    m = importlib.import_module(n["file_path"][:-3])
    getattr(m, n["class_name"])(name="probe_" + n["class_name"])
print("OK", len(d["nodes"]))
```

防抖自检：

```python
src = io.open(path, encoding="utf-8").read()
assert "multiline" not in src
assert "soft_limits" not in src
assert "asyncio.Lock" not in src
assert "time.sleep" not in src
assert "巨闸" not in src and "Z:\\AI" not in src
assert "SECRET_" not in src
```

### 6. 返回码逐个模拟

monkeypatch 掉内部 `_http_json`，把文档里每个 `code` 都跑一遍：该出 taskId 的出，该报错的带具体原因（敏感词要带 `bannedWord`）。

### 7. 交付并说清

必须告知**"要重载库才生效"**并给三种方式。能在画布验证就在画布验证——脚本通过只证明接口通。

## 硬准则（照做就不抖）

1. **多行输入**只用 `ui_options={"placeholder_text": "..."}`，**绝不加 `multiline: True`**（抖的头号原因）。
2. **滑块**`Slider(min_val, max_val)` 硬限制，**绝不用 `soft_limits=True`**。
3. **滑块联动**只在范围真变时调一次 `update_ui_options_key("slider", {...})`；值没变不回写；**不手动改 `.min/.max`**；不存实例私有状态。
4. **`model` 下拉** `default_value` 必须在 `choices` 里，否则被替换成 `choices[0]`。超长下拉（30+ 项）+ 联动也抖过，改用自由文本 + tooltip 列全。
5. **不覆盖 `set_parameter_value`**。
6. **长耗时必须异步**：
   ```python
   async def _execute_async(self): ...
   async def aprocess(self): await self._execute_async()
   def process(self): asyncio.run(self._execute_async())
   ```
   阻塞 IO 用 `await asyncio.to_thread(...)`，轮询用 `await asyncio.sleep(...)`。**`process()` 里 `time.sleep` 会卡死事件循环**。
7. **绝不给类挂 `asyncio.Lock`/`Event`/`Queue`**（跨 loop 永久死锁）。串行用 `threading.Lock` + `to_thread(acquire)`，注解写 `Any`。
8. **图片参数不用 `PROPERTY`**（渲染成黑框）。多图用 `ParameterList(..., max_items=14, allowed_modes={INPUT}, ui_options={"hide_property": True, "expander": True})`。
9. **`output_dir` 不写绝对路径**，用 `{outputs}/xxx`。`{VAR}` 只在 aprocess 期间展开，`process()` 手工调用要自己 replace 兜底。
10. 常量提到模块级。

## 远程 API 节点

- **返回码全覆盖**，中间码不能当错误抛。
- **敏感词报具体词**（`properties.bannedWord`）。
- **提交前校验参数**（`--s` 0-1000、`--c` 0-100、枚举、prompt 长度），避免白跑额度。
- **下载带鉴权 + 重试** 3 次（2s/4s/6s）：图床常需 `Authorization`，偶发 5xx。
- **`FAILURE` 但有 `imageUrl` 时先救图**。
- **轮询抖动吞掉但别刷屏**：计次，第 5 次和每 20 次才打一行。
- **key 从 `keys.json` 读**，字段名跟 base 渠道对齐（comfly → `"comfly"`），`KEY_NAMES` 多别名回退；`api_key` 留空即走文件。

## 排错：分层，别猜

1. **日志** `Get-Content engine.log -Tail 4000 | Select-String 'ERROR|strict-mode|<节点名>'`
   - `Library 'X' is in FAILURE state` → 库挂了
   - `Failed to resolve "节点名"` → 单节点报错
2. **找 schema 字段**：上一行 `failed to match the library schema due to: 1 validation error`，字段名在下一行
3. **`py_compile`** 全部 .py
4. **逐节点 import + 实例化**
5. **`LibrarySchema(**json)`**
6. **比对 mtime 与最后报错时间** → 文件比报错新 = 内存没刷新

## 症状 → 处置

| 症状 | 根因 | 处置 |
|---|---|---|
| 拖出来就抖 | `multiline` / `soft_limits` | 去掉 |
| 切 model 面板反复刷新 | `after_value_set` 无条件写 `ui_options` | 只在范围真变时写 |
| 自己改自己死循环 | `after_value_set` 里 `set_parameter_value` | 同步函数幂等 |
| 批量建节点重复重叠 | 写请求超时被当失败重试 | 超时**不重试**，写前看 `run_state=idle` |
| `strict-mode` 警告 | 存实例私有属性 / 用 `ArtifactManager` | 不存状态，用 `handle_request` |
| **整库消失全变 ErrorProxy** | 清单缺必填字段 | 补字段 → 重载库；**先别保存工作流** |
| 成功却拿不到图、不停 | 类级 `asyncio.Lock` 死锁 | 删锁，改 `threading.Lock` |
| 多画布点运行没反应 | `process()` 里 `time.sleep` | 改 `aprocess` + `to_thread` |
| 参数灰掉改不了 | `node.lock = True` | 右键 Unlock；**别给可调节点加锁** |
| `output_dir` 显示别的项目 | 存档旧值压过 default | 画布上清空重存 |
| 改完只成功一次 | ① TLS 超时 ② 存档钉死旧路径 | 先比两次配置差异 |
| 有图却报 500 | 下载偶发 5xx | 下载重试 + `FAILURE` 救图 |
| `Event loop is closed` | 引擎 httpx2 cleanup | 与自研节点无关 |

## 重载库

MCP 无此工具，任选：

1. 重启 Griptape Nodes（最彻底）
2. Add Library 重新指向 `D:\GriptapeNodes\yesapi_library\griptape_nodes_library.json`
3. 改 `library_version`（1.6.1 → 1.6.2）

## 现有节点

| class | 文件 | 渠道 | 用途 |
|---|---|---|---|
| `YesApiImageGen` | `yesapi_image_gen.py` | yesapi.online | 文生图 |
| `GrsaiImageGen` | `grsai_image_gen.py` | Grsai | 修图（nano-banana 3/pro/2） |
| `GrsaiMiniMaxH3` | `grsai_minimax_h3.py` | Grsai | H3 视频 |
| `ComfyMJ` | `comfy_mj.py` | comfly | Midjourney（v8.1/v8.2） |
| `GrsaiWanVideo` | `grsai_wan_video.py` | Grsai | Wan 视频 |
| `Sd2Video` | `sd2_video.py` | vjimeng | SD2 视频 |
| `Ccsd2Video` | `ccsd2_video.py` | meaicc | CCSD2.0 视频 |

## Pitfalls

1. 整行替换清单 → 挤掉 `display_name` → 整库 UNUSABLE
2. 补回字段就以为好了 → 引擎只在启动/重载时读，必须重载
3. 库坏了还保存工作流 → ErrorProxy 写进存档
4. 用 scratch venv 验 import → 必然报错，误判代码有问题
5. 给类挂 `asyncio.Lock` → 永久死锁
6. `process()` 里 `time.sleep` → 卡死事件循环
7. 凭印象起字段名（`gptbest` vs `comfly`）→ 与项目命名不一致
8. 返回码只认 1 → 丢掉排队/队列满的有效任务
9. 下载只请求一次 → 有图却报错
10. 脚本测通就说画布可用

## Verification

- [ ] `py_compile` 通过
- [ ] 清单四字段齐全
- [ ] `LibrarySchema` 通过
- [ ] 全库 import + 实例化
- [ ] 无 `multiline`/`soft_limits`/`asyncio.Lock`/`time.sleep`/写死路径/`SECRET_`
- [ ] `output_dir` 用 `{outputs}`
- [ ] 返回码全覆盖且实测
- [ ] 参数越界被拦
- [ ] 下载重试实测生效
- [ ] 已告知需重载库

## 配套文件

- `references/checklist.md` —— 交付前逐条打勾清单（代码层 / 防抖 / 清单层 / 远程 API / 交付沟通）
- `references/diagnostics.md` —— 六层排错详解 + 14 条症状速查表
- `examples/minimal_image_node.py` —— 最小可用的生图节点骨架，已包含异步、重试、参数校验、返回码分支，照抄改就行

## 真实事故

**整库被干废（2026-12-20）**：改 `grsai_image_gen.py` 时顺带整行替换清单，挤掉 `GrsaiImageGen` 的 `display_name` → Pydantic 失败 → 整库 UNUSABLE → 画布节点全变 ErrorProxy。补回后仍不好（引擎没重载）。教训：只动目标行、改完先跑 `LibrarySchema`、库坏了别保存。

**Comfy-MJ 有图却报错（2026-12-21）**：`HTTP 500` 出现 5 次但图已落盘，因下载只试一次。修法：带鉴权 + 3 次退避重试，`FAILURE` 有 `imageUrl` 先救。

**MJ 返回码漏（2026-12-21）**：`code=23` 带有效 taskId 却被当错误抛出。补 `23`（继续轮询）、`24`（报 `bannedWord`）。

**key 命名不搭**：base 是 comfly 却写 `gptbest`，与其他 key 不一致。改 `comfly`。
