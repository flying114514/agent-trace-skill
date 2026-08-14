"""回放 —— 时间线渲染。

读 events.jsonl，按 seq 顺序铺开一条终端时间线。
思想：回放不是把日志倒出来，而是"带判断的呈现"——先让问题
一目了然，再让人下钻看细节（下钻见 reporter.py）。
"""

from __future__ import annotations

import sys
from pathlib import Path

from collector.event_schema import Event


# 每种事件类型在时间线上的图标
ICONS = {
    "session_start": "▶",
    "session_end": "■",
    "llm_call": "◉",
    "tool_call": "→",
    "retry": "↻",
    "error": "✗",
    "checkpoint": "◆",
}

# 缩进按 parent 嵌套层级
INDENT = "  "


def _depth(event: Event, parent_map: dict[str, str]) -> int:
    """通过 parent_id 链计算嵌套深度。"""
    depth = 0
    cur = event.parent_id
    while cur:
        depth += 1
        cur = parent_map.get(cur)
    return depth


def render_timeline(events_path: str | Path) -> str:
    """生成终端时间线字符串。"""
    events_path = Path(events_path)
    events = [Event.from_line(line) for line in events_path.read_text(encoding="utf-8").splitlines() if line.strip()]

    # parent_map: event_id -> parent_id
    parent_map = {e.event_id: e.parent_id for e in events}

    lines: list[str] = []
    for e in events:
        icon = ICONS.get(e.type, "·")
        indent = INDENT * _depth(e, parent_map)
        lines.append(_render_one(e, icon, indent))
    return "\n".join(lines)


def _render_one(e: Event, icon: str, indent: str) -> str:
    d = e.data
    if e.type == "llm_call":
        label = f"{icon} LLM  {d.get('model', '')}  (seq {e.seq})"
    elif e.type == "tool_call":
        label = f"{icon} Tool {d.get('tool', '')}  (seq {e.seq})"
    elif e.type == "retry":
        label = f"{icon} Retry#{d.get('retry_seq', '')} {d.get('reason', '')}"
    elif e.type == "error":
        label = f"{icon} Error {d.get('message', '')}"
    elif e.type == "session_start":
        label = f"{icon} START  goal={d.get('goal', '')}"
    elif e.type == "session_end":
        label = f"{icon} END  status={d.get('status', '')}"
    elif e.type == "checkpoint":
        label = f"{icon} Checkpoint {d.get('note', '')}"
    else:
        label = f"{icon} {e.type}"
    return f"{indent}{label}"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python -m replay.timeline <events.jsonl 路径>")
        sys.exit(1)
    print(render_timeline(sys.argv[1]))
