"""回放 —— 问题高亮。

可观测性的价值是"降低定位成本"，而不是堆数据。
这一层在时间线之上叠加判断：自动标记可疑点，让人先看结论，
再下钻到具体事件。

当前内置三类规则（可扩展）：
- 重试风暴：同一 parent 下重试次数超过阈值
- 错误事件：直接标红
- 会话异常：start 之后没有 end（可能中断）
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from collector.event_schema import Event


@dataclass
class Finding:
    """一条可定位的问题标记。"""

    severity: str  # high | medium | low
    title: str
    event_ids: list[str] = field(default_factory=list)


class Reporter:
    def __init__(self, retry_threshold: int = 3):
        self.retry_threshold = retry_threshold

    def analyze(self, events: list[Event]) -> list[Finding]:
        findings: list[Finding] = []

        # 1. 错误事件 —— 直接高亮
        error_ids = [e.event_id for e in events if e.type == "error"]
        if error_ids:
            findings.append(Finding("high", f"执行中出现 {len(error_ids)} 个错误", error_ids))

        # 2. 重试风暴 —— 同一 parent 下重试过密
        retry_by_parent: dict[str, list[Event]] = defaultdict(list)
        for e in events:
            if e.type == "retry":
                retry_by_parent[e.parent_id or "root"].append(e)
        for parent, retries in retry_by_parent.items():
            if len(retries) >= self.retry_threshold:
                findings.append(
                    Finding(
                        "medium",
                        f"节点 {parent} 重试 {len(retries)} 次，可能存在不稳定",
                        [r.event_id for r in retries],
                    )
                )

        # 3. 会话中断 —— 有 start 无 end
        has_start = any(e.type == "session_start" for e in events)
        has_end = any(e.type == "session_end" for e in events)
        if has_start and not has_end:
            findings.append(Finding("medium", "会话未正常结束，可能被中断", [events[0].event_id]))

        return findings

    def render(self, events: list[Event]) -> str:
        """输出人类可读的问题报告。"""
        findings = self.analyze(events)
        if not findings:
            return "✓ 未发现明显问题"

        lines = ["# 轨迹问题报告", ""]
        for f in findings:
            lines.append(f"- [{f.severity.upper()}] {f.title}")
            for eid in f.event_ids[:5]:  # 最多列 5 个关联事件，避免刷屏
                lines.append(f"    - event {eid}")
        return "\n".join(lines)


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法: python -m replay.reporter <events.jsonl 路径>")
        sys.exit(1)
    path = Path(sys.argv[1])
    events = [Event.from_line(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    print(Reporter().render(events))
