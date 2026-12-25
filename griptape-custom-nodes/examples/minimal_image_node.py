"""最小可用的生图节点骨架 —— 照着这个改就能避开所有已知坑。

包含：
  · 异步执行（aprocess + to_thread，不卡事件循环）
  · 提交 → 轮询 → 下载 全链路
  · 下载带鉴权 + 3 次退避重试
  · 提交前参数校验（越界本地拦，不烧额度）
  · 返回码全覆盖（含"排队中"这类中间码）
  · output_dir 用 {outputs} 宏
  · 参考图用 ParameterList（不撑长节点）

**没有**的东西（否则会抖）：
  · multiline: True
  · soft_limits=True
  · 类级 asyncio.Lock
  · process() 里的 time.sleep
"""

import asyncio
import base64
import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from griptape.artifacts import ImageUrlArtifact
from griptape_nodes.exe_types.core_types import Parameter, ParameterList, ParameterMode
from griptape_nodes.exe_types.node_types import ControlNode
from griptape_nodes.traits.options import Options

DEFAULT_BASE_URL = "https://example.com"
KEY_NAMES = ("myservice",)

RATIOS = ["1:1", "16:9", "9:16"]
DONE_STATUS = ("SUCCESS", "FAILURE", "CANCEL")
POLL_INTERVAL = 3
POLL_TIMEOUT = 600


# ---------- 工具函数 ----------

def _resolve_api_key(override: str) -> str:
    val = (override or "").strip()
    if val:
        return val
    key_file = os.path.join(os.path.dirname(__file__), "keys.json")
    if os.path.exists(key_file):
        cfg = json.load(open(key_file, encoding="utf-8"))
        for name in KEY_NAMES:
            v = str(cfg.get(name) or "").strip()
            if v:
                return v
    raise ValueError(f'未找到 API Key：请在 keys.json 添加 "{KEY_NAMES[0]}"，或填在节点 api_key 里。')


def _http_json(url: str, headers: dict, body: dict | None = None, timeout: int = 120) -> dict:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', errors='replace')}") from e


def _flatten(raw: Any) -> list:
    if not raw:
        return []
    if not isinstance(raw, (list, tuple)):
        return [raw]
    out = []
    for item in raw:
        if isinstance(item, (list, tuple)):
            out.extend(i for i in item if i is not None)
        elif item is not None:
            out.append(item)
    return out


def _to_data_uri(img: Any) -> str | None:
    """参考图 -> data URI。"""
    if not img:
        return None
    val = getattr(img, "value", img)
    if not isinstance(val, str):
        return None
    val = val.strip()
    if val.startswith("data:image/") or val.startswith("http"):
        return val
    if os.path.exists(val):
        with open(val, "rb") as f:
            return "data:image/png;base64," + base64.b64encode(f.read()).decode("ascii")
    return val


# ---------- 节点 ----------

class MyImageGen(ControlNode):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

        self.add_parameter(Parameter(
            name="base_url", type="str", default_value=DEFAULT_BASE_URL,
            allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            tooltip="接口地址",
        ))
        self.add_parameter(Parameter(
            name="api_key", type="str", default_value="",
            allowed_modes={ParameterMode.PROPERTY},
            ui_options={"placeholder_text": "留空则读 keys.json 里的 myservice"},  # 注意：不加 multiline
            tooltip="API Key",
        ))
        self.add_parameter(Parameter(
            name="prompt", type="str", input_types=["str"], default_value="",
            allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            ui_options={"placeholder_text": "输入提示词..."},                    # 注意：不加 multiline
            tooltip="提示词",
        ))
        self.add_parameter(Parameter(
            name="aspect_ratio", type="str", default_value="16:9",
            allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            traits={Options(choices=RATIOS)},
            tooltip="画面比例",
        ))
        self.add_parameter(Parameter(
            name="stylize", type="int", input_types=["int", "str"], default_value=100,
            allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            tooltip="风格强度 0-1000",
        ))
        # 多图用 ParameterList，不要开多个 PROPERTY 图片参数
        self.add_parameter(ParameterList(
            name="ref_images",
            input_types=["ImageUrlArtifact", "ImageArtifact", "str"],
            default_value=[],
            allowed_modes={ParameterMode.INPUT},
            ui_options={"display_name": "Reference Images", "expander": True, "hide_property": True},
            max_items=14,
            tooltip="参考图，最多 14 张",
        ))
        self.add_parameter(Parameter(
            name="output_dir", type="str", default_value="{outputs}/myservice",
            allowed_modes={ParameterMode.INPUT, ParameterMode.PROPERTY},
            tooltip="保存目录，默认跟随工作区",
        ))
        self.add_parameter(Parameter(
            name="task_id", type="str", output_type="str", default_value="",
            allowed_modes={ParameterMode.OUTPUT}, tooltip="任务 id",
        ))
        self.add_parameter(Parameter(
            name="image", type="ImageUrlArtifact", output_type="ImageUrlArtifact", default_value=None,
            allowed_modes={ParameterMode.OUTPUT}, tooltip="生成的图片",
        ))
        self.add_parameter(Parameter(
            name="file_path", type="str", output_type="str", default_value="",
            allowed_modes={ParameterMode.OUTPUT}, tooltip="本地路径",
        ))

    # ---- 提交 ----

    async def _submit(self, url: str, headers: dict, body: dict) -> str:
        res = await asyncio.to_thread(_http_json, url, headers, body, 180)
        code = res.get("code")
        task_id = str(res.get("result") or "")
        desc = res.get("description") or ""

        if code == 24:  # 敏感词（各家字段不同，按实际文档改）
            banned = (res.get("properties") or {}).get("bannedWord") or ""
            raise ValueError(f"提示词含敏感词：{desc}" + (f" | 违规词：{banned}" if banned else ""))
        if code == 23:  # 队列满，但任务已建立 —— 不能当错误丢
            if not task_id:
                raise RuntimeError(f"队列已满且无 taskId：{desc}")
            return task_id
        if code not in (1, 22):
            raise RuntimeError(f"提交失败 code={code} {desc}")
        if not task_id:
            raise RuntimeError(f"未返回 taskId: {res}")
        return task_id

    # ---- 轮询 ----

    async def _fetch(self, url_tpl: str, headers: dict, task_id: str) -> dict:
        deadline = time.time() + POLL_TIMEOUT
        res: dict = {}
        errs = 0
        while time.time() < deadline:
            try:
                res = await asyncio.to_thread(_http_json, url_tpl.format(task_id), headers, None, 60)
                errs = 0
            except Exception as e:      # 网络抖动不致命：任务还在服务端跑
                errs += 1
                if errs == 5 or errs % 20 == 0:
                    print(f"[my] 查询失败 {errs} 次，继续等: {e}")
                await asyncio.sleep(POLL_INTERVAL)
                continue
            if str(res.get("status") or "").upper() in DONE_STATUS:
                break
            await asyncio.sleep(POLL_INTERVAL)
        else:
            raise RuntimeError(f"超时未完成 task={task_id}")

        status = str(res.get("status") or "").upper()
        if status == "FAILURE" and not str(res.get("imageUrl") or "").strip():
            raise RuntimeError(f"任务失败: {res.get('failReason')}")
        return res

    # ---- 下载（关键：带鉴权 + 重试） ----

    async def _download(self, url: str, headers: dict) -> bytes:
        def once() -> bytes:
            req = urllib.request.Request(url, headers={**headers, "User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=180) as r:
                return r.read()

        last: Exception | None = None
        for attempt in range(1, 4):
            try:
                data = await asyncio.to_thread(once)
                if data:
                    return data
                last = RuntimeError("空响应")
            except Exception as e:
                last = e
            if attempt < 3:
                await asyncio.sleep(2 * attempt)
        raise RuntimeError(f"下载失败（3 次重试后）：{last}")

    # ---- 主流程 ----

    async def _execute_async(self) -> None:
        base = str(self.get_parameter_value("base_url") or DEFAULT_BASE_URL).strip().rstrip("/")
        key = _resolve_api_key(str(self.get_parameter_value("api_key") or ""))
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}

        prompt = str(self.get_parameter_value("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt 不能为空")
        stylize = int(self.get_parameter_value("stylize") or 0)
        if not 0 <= stylize <= 1000:
            raise ValueError(f"stylize 必须在 0-1000，当前 {stylize}")

        refs = [_to_data_uri(x) for x in _flatten(self.get_parameter_value("ref_images"))]
        body = {"prompt": prompt, "images": [r for r in refs if r], "stylize": stylize}

        task_id = await self._submit(f"{base}/submit", headers, body)
        res = await self._fetch(base + "/task/{}/fetch", headers, task_id)

        image_url = str(res.get("imageUrl") or "")
        if not image_url:
            raise RuntimeError("任务成功但无 imageUrl")

        data = await self._download(image_url, headers)

        out_dir = str(self.get_parameter_value("output_dir") or "{outputs}/myservice")
        if "{outputs}" in out_dir:
            out_dir = out_dir.replace(
                "{outputs}", os.path.join(os.path.dirname(os.path.dirname(__file__)), "outputs")
            )
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"out_{task_id}.png")
        with open(path, "wb") as f:
            f.write(data)

        self.parameter_output_values["image"] = ImageUrlArtifact(value=path)
        self.parameter_output_values["file_path"] = path
        self.parameter_output_values["task_id"] = task_id

    async def aprocess(self) -> None:
        await self._execute_async()

    def process(self) -> None:
        asyncio.run(self._execute_async())
