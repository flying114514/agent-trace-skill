"""事件结构定义 —— 采集层的数据契约。

设计要点：
1. 所有事件共用一个 Event 结构，用 type 字段区分，序列化统一走 JSONL。
2. trace_id 标识一次完整执行（会话级），parent_id 表达 span 父子关系，
   可还原"哪个工具调用发生在哪个 LLM 调用之后"的嵌套结构。
3. seq 是会话内递增序号，是回放时序的主轴；时间戳仅作辅助。
4. 大内容（完整 prompt/response/工具入参出参）不内联在事件里，
   只存 payload_ref 引用 —— 事件流保持轻量，回放查询才不会越来越慢。
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Optional


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def now_ts() -> float:
    return time.time()


class EventType:
    """事件类型常量。"""

    SESSION_START = "session_start"
    SESSION_END = "session_end"
    LLM_CALL = "llm_call"
    TOOL_CALL = "tool_call"
    RETRY = "retry"
    ERROR = "error"
    CHECKPOINT = "checkpoint"


@dataclass
class Event:
    """一条轨迹事件。

    trace_id + seq 是回放的主轴；parent_id 表达 span 嵌套。
    data 里放事件专属字段，大内容一律用 payload_ref 引用。
    """

    event_id: str
    trace_id: str
    type: str
    seq: int
    ts: float
    parent_id: Optional[str] = None
    data: dict[str, Any] = field(default_factory=dict)

    def to_line(self) -> str:
        """序列化为一行 JSON（JSONL 的单元）。"""
        import json

        return json.dumps(asdict(self), ensure_ascii=False)

    @classmethod
    def from_line(cls, line: str) -> "Event":
        import json

        return cls(**json.loads(line))


def make_event(
    trace_id: str,
    type: str,
    seq: int,
    parent_id: Optional[str] = None,
    **data: Any,
) -> Event:
    """便捷构造器：自动填充 event_id 与时间戳。"""
    return Event(
        event_id=new_id(),
        trace_id=trace_id,
        type=type,
        seq=seq,
        ts=now_ts(),
        parent_id=parent_id,
        data=data,
    )
