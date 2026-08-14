"""EventWriter —— JSONL 事件流写入。

为什么用 JSONL 而不是数据库：
- Agent 轨迹是"追加写、顺序读"的典型场景，没有随机更新需求
- JSONL 零依赖、可 tail、可断点续写，崩溃也只丢最后半行
- 回放按 seq 顺序读，天然契合文件顺序扫描
"""

from __future__ import annotations

from pathlib import Path

from collector.event_schema import Event


class EventWriter:
    """按行追加写事件到 JSONL 文件。"""

    def __init__(self, trace_id: str, base_dir: Path):
        self.trace_dir = base_dir / trace_id
        self.trace_dir.mkdir(parents=True, exist_ok=True)
        self.path = self.trace_dir / "events.jsonl"
        # 追加模式；每次 write 立即 flush，保证崩溃时最多丢最后一条
        self._fh = self.path.open("a", encoding="utf-8")

    def write(self, event: Event) -> None:
        self._fh.write(event.to_line() + "\n")
        self._fh.flush()

    def close(self) -> None:
        self._fh.close()
