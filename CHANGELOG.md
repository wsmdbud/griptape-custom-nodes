# Changelog

版本号遵循 [Semantic Versioning](https://semver.org/lang/zh-CN/)。

## [0.1.0] - 2026-12-26

首个公开版本。标记为 0.x：内容来自真实事故复盘，但结构和方法会随使用继续调整，
升级到 1.0.0 表示章节结构与硬准则已稳定。

### 收录内容

**建节点的硬准则（10 条）**
- 禁用 `multiline: True`、禁用 `soft_limits=True`（抖动头号原因）
- 滑块联动必须幂等，只调 `update_ui_options_key`，不手动改 `.min/.max`
- `model` 下拉的 `default_value` 必须在 `choices` 里
- 不覆盖 `set_parameter_value`
- 长耗时节点用 `async def aprocess` + `asyncio.to_thread`，禁用 `time.sleep`
- 禁止类级 `asyncio.Lock`（跨 event loop 永久死锁）
- 图片参数用 `ParameterList` + `hide_property`，不用 `PROPERTY`
- `output_dir` 用 `{outputs}` 宏，不写绝对路径

**清单登记与校验**
- `metadata` 四字段缺一即整库 UNUSABLE
- 用插入方式加节点项，不做整行替换
- 用引擎自带 `LibrarySchema` 做官方校验
- 引擎自带 Python 才能 import `griptape_nodes`

**远程 API 节点规矩**
- 返回码全覆盖，中间码（排队/队列满）不能当错误抛
- 敏感词错误报出 `bannedWord`
- 提交前本地校验参数范围
- 下载带鉴权 + 3 次退避重试
- `FAILURE` 但有 `imageUrl` 时先救图
- 轮询网络抖动降噪

**故障分层排查（6 层）**
日志 → schema 字段 → py_compile → import/实例化 → LibrarySchema → 比对 mtime

**事故复盘 4 例**
1. 整行替换清单挤掉 `display_name` → 整库 UNUSABLE
2. 下载无重试 → 有图却报 `HTTP 500`
3. `code=23 队列已满` 带有效 taskId 却被当错误丢弃
4. key 字段命名与 base 渠道不对应

### 已知限制

- 仅覆盖 Windows 路径与配置位置
- 未覆盖 Griptape 的 `notifyHook` 回调模式（本项目用轮询）
