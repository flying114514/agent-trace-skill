"""TraceRecorder —— 采集层的统一入口。

被观测系统（Agent）通过这一个类写入轨迹，不感知底层存储。
关键设计：采集是"旁路"的 —— recorder 只负责记录，不参与也不
影响 Agent 的业务决策流，保证观测不改变被观测系统的行为。
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from collector.event_schema import Event, EventType, make_event
from store.event_writer import EventWriter
from store.payload_store import PayloadStore


class TraceRecorder:
    """记录一次 Agent 执行的完整轨迹。"""

    def __init__(self, base_dir: str = "trace_data"):
        self.base_dir = Path(base_dir)
        self._trace_id: Optional[str] = None
        self._seq = 0
        self._writer: Optional[EventWriter] = None
        self._payload: Optional[PayloadStore] = None
        self._span_stack: list[str] = []  # 当前嵌套 span 栈

    # ---- 会话生命周期 ----

    def start_session(self, goal: str, **meta: Any) -> str:
        """开启一次执行会话，返回 trace_id。"""
        self._trace_id = make_event("", EventType.SESSION_START, 0).event_id
        self._seq = 0
        self._writer = EventWriter(self._trace_id, self.base_dir)
        self._payload = PayloadStore(self._trace_id, self.base_dir)

        self._emit(EventType.SESSION_START, goal=goal, **meta)
        return self._trace_id

    def end_session(self, status: str, **summary: Any) -> None:
        """结束会话，写入汇总信息并落盘。"""
        if self._writer is None:
            return
        self._emit(EventType.SESSION_END, status=status, **summary)
        self._writer.close()
        self._writer = None

    # ---- 事件记录 ----

    def record_llm_call(
        self,
        model: str,
        prompt: str,
        response: str,
        parent_id: Optional[str] = None,
        **extra: Any,
    ) -> str:
        """记录一次 LLM 调用。完整 prompt/response 走 payload，事件只留引用。"""
        prompt_ref = self._put_payload(prompt)
        response_ref = self._put_payload(response)
        return self._emit(
            EventType.LLM_CALL,
            model=model,
            prompt_ref=prompt_ref,
            response_ref=response_ref,
            parent_id=parent_id,
            **extra,
        )

    def record_tool_call(
        self,
        tool: str,
        input: Any = None,
        output: Any = None,
        parent_id: Optional[str] = None,
        **extra: Any,
    ) -> str:
        """记录一次工具调用。入参出参走 payload。"""
        input_ref = self._put_payload(input) if input is not None else None
        output_ref = self._put_payload(output) if output is not None else None
        return self._emit(
            EventType.TOOL_CALL,
            tool=tool,
            input_ref=input_ref,
            output_ref=output_ref,
            parent_id=parent_id,
            **extra,
        )

    def record_retry(self, seq: int, reason: str, parent_id: Optional[str] = None) -> str:
        """记录一次重试。seq 标识第几次重试，reason 说明为什么失败。"""
        return self._emit(EventType.RETRY, retry_seq=seq, reason=reason, parent_id=parent_id)

    def record_error(self, message: str, parent_id: Optional[str] = None, **extra: Any) -> str:
        return self._emit(EventType.ERROR, message=message, parent_id=parent_id, **extra)

    def record_checkpoint(self, note: str, **extra: Any) -> str:
        return self._emit(EventType.CHECKPOINT, note=note, **extra)

    # ---- 内部 ----

    def _put_payload(self, content: Any) -> Optional[str]:
        """大内容落盘，返回引用；空内容返回 None。"""
        if self._payload is None:
            return None
        if content is None or content == "":
            return None
        return self._payload.put(content)

    def _emit(self, type: str, **data: Any) -> str:
        if self._writer is None or self._trace_id is None:
            raise RuntimeError("recorder 未 start_session，无法记录事件")
        self._seq += 1
        parent_id = data.pop("parent_id", None) or (self._span_stack[-1] if self._span_stack else None)
        event = make_event(self._trace_id, type, self._seq, parent_id=parent_id, **data)
        self._writer.write(event)
        return event.event_id
