# Griptape Custom Nodes

自研 [Griptape Nodes](https://github.com/griptape-ai/griptape-nodes) 节点的**建与修**技能：怎么写不抖的节点、怎么安全登记清单、怎么分层排查故障。

内容全部来自实战事故，不是通用教程。

## 这个技能解决什么

遇到过下面任一情况，它就是给你写的：

- 节点拖到画布上，参数面板整块抖动
- 切换 model 后参数面板反复刷新
- 参数输入框变灰、改不了
- **整个自研库消失，画布上节点全变 ErrorProxy 占位符**
- 节点显示"成功"却拿不到图，一直转不停
- 图明明生成了，节点却报 `HTTP Error 500`
- 一个画布在跑，另一个画布点运行没反应

## 核心结论（先看这三条）

1. **抖动头号原因**：`ui_options={"multiline": True}` 和 `Slider(..., soft_limits=True)`。去掉就好。
2. **整库崩溃的机制**：清单 `griptape_nodes_library.json` 里**任一节点缺 `metadata` 必填字段**（`category` / `description` / `display_name` / `icon`），Pydantic 校验失败 → **整个库 UNUSABLE**，不是单节点。补回字段后还必须**重载库**，否则引擎内存里仍是失败状态。
3. **有图却报错**：下载 `imageUrl` 阶段偶发 5xx。要带鉴权 + 退避重试，且 `FAILURE` 但服务端给了图时先尝试救图。

## 安装

把 `griptape-custom-nodes/` 整个目录放进客户端的技能目录即可。目录名应与技能名一致，客户端会自行扫描。

## 技能结构

```
griptape-custom-nodes/
├── SKILL.md                  # 技能正文（触发条件、7 步流程、硬准则、排错、验收清单）
├── references/
│   ├── checklist.md          # 交付前逐条打勾清单
│   └── diagnostics.md        # 故障分层排查 + 症状速查表
└── examples/
    └── minimal_image_node.py # 最小可用生图节点骨架（异步、重试、参数校验）
```

## 适用版本

- Griptape Nodes engine `0.55.x` / library schema `0.4.0`
- 在 Windows 上验证（引擎内嵌 Python 3.12）

## 版本管理

版本记录见 [CHANGELOG.md](CHANGELOG.md)，当前版本在 [version.json](version.json)，采用语义化版本（SemVer）。

## 许可

MIT，见 [LICENSE](LICENSE)。
