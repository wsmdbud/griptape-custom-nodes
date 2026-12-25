# 交付前检查清单

复制这份清单到你的任务里，逐条打勾。任何一条不通过，不要交付。

## 代码层

- [ ] `py_compile` 通过
- [ ] 能 import 且能实例化（用引擎自带 Python）
- [ ] 参数数量与设计一致，下拉选项正确
- [ ] `hasattr(node, "aprocess")` 为真
- [ ] `output_dir` 默认值是 `{outputs}/...`

## 防抖自检

```python
src = open(path, encoding="utf-8").read()
assert "multiline" not in src          # 抖动头号原因
assert "soft_limits" not in src        # 抖动第二原因
assert "asyncio.Lock" not in src       # 跨 loop 死锁
assert "time.sleep" not in src         # 卡死事件循环
assert "SECRET_" not in src            # 不泄漏占位符
```

- [ ] 无 `multiline`
- [ ] 无 `soft_limits`
- [ ] 无类级 `asyncio.Lock` / `Event` / `Queue`
- [ ] 无 `time.sleep`
- [ ] 无写死的项目绝对路径（如 `Z:\某项目`）

## 清单层

- [ ] `griptape_nodes_library.json` 是合法 JSON
- [ ] 每个节点 `metadata` 四字段齐全：`category` / `description` / `display_name` / `icon`
- [ ] 每个 `file_path` 真实存在
- [ ] `LibrarySchema(**json)` 通过（引擎官方校验器）
- [ ] 全库所有节点都能 import + 实例化

## 远程 API 节点

- [ ] 文档里每个 `code` 都有分支
- [ ] 中间码（排队中 / 队列满）不被当错误抛，`result` 里的 taskId 被保留
- [ ] 敏感词类错误报出具体词
- [ ] 提交前本地校验参数范围（越界直接拦，不烧额度）
- [ ] 下载带鉴权头
- [ ] 下载有重试（≥3 次，带退避）
- [ ] `FAILURE` 但服务端给了产物 URL 时先尝试救图
- [ ] 轮询网络抖动吞掉且降噪（不刷屏）
- [ ] key 从 `keys.json` 读取，字段名与 base 渠道对齐

## 交付沟通

- [ ] 明确告知"**改完要重载库才生效**"
- [ ] 给出三种重载方式
- [ ] 说明是否需要用户填 key、填哪个字段
- [ ] 若未在画布验证，明确说明"仅脚本层验证通过"
