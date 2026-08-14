"""PayloadStore —— 大对象落盘。

完整 prompt / response / 工具入参出参可能很大，若内联进事件流，
回放时读一行就要解析一坨大 JSON，越积越慢。

因此拆成两级：
- 事件流（events.jsonl）：轻量元数据 + payload_ref 引用
- payload 目录：真正的大块内容，按需读取
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import json


class PayloadStore:
    """把大内容写入独立文件，事件里只保存引用路径。"""

    def __init__(self, trace_id: str, base_dir: Path):
        self.payload_dir = base_dir / trace_id / "payloads"
        self.payload_dir.mkdir(parents=True, exist_ok=True)
        self._counter = 0

    def put(self, content: Any) -> str:
        """写入内容，返回相对引用路径。"""
        self._counter += 1
        name = f"{self._counter:06d}.json"
        path = self.payload_dir / name
        path.write_text(json.dumps(content, ensure_ascii=False, indent=2), encoding="utf-8")
        return f"payloads/{name}"

    def get(self, ref: str, base_dir: Path) -> Any:
        """按引用读取内容（base_dir 传 trace 根目录）。"""
        path = base_dir / ref
        return json.loads(path.read_text(encoding="utf-8"))
