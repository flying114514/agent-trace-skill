"""生成一段演示轨迹，体验完整流程。

运行后会在 trace_data/<trace_id>/ 下产出 events.jsonl 和 payloads/，
然后用 replay 模块回放这条轨迹。
"""

from __future__ import annotations

import sys
from pathlib import Path

# 让脚本能直接 import 到项目内的模块
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from collector.recorder import TraceRecorder


def main() -> None:
    rec = TraceRecorder(base_dir="trace_data")
    trace_id = rec.start_session(
        goal="修复登录接口 500 错误",
        model="claude-sonnet-5",
    )

    # 模拟一段带重试、带错误、带嵌套子步骤的执行轨迹
    rec.record_llm_call(
        model="claude-sonnet-5",
        prompt="定位登录接口 500 错误的根因",
        response="先读取登录接口代码和错误日志",
    )

    rec.record_tool_call(
        tool="read_file",
        input={"path": "src/auth/login.py"},
        output="def login(...): ...",
    )
    rec.record_tool_call(
        tool="search_log",
        input={"pattern": "500"},
        output="NULL pointer exception at line 42",
    )

    # 一次失败的工具调用，触发重试
    rec.record_tool_call(tool="run_test", input={"case": "login"})
    rec.record_retry(seq=1, reason="测试超时")
    rec.record_retry(seq=2, reason="测试超时")
    rec.record_retry(seq=3, reason="测试超时")

    rec.record_error(message="连续 3 次测试超时，疑似环境问题")

    # 换一个工具走通
    rec.record_tool_call(tool="run_test", input={"case": "login", "timeout": 60}, output="passed")

    rec.record_llm_call(
        model="claude-sonnet-5",
        prompt="根据修复后的代码生成变更说明",
        response="修复了 login.py 第 42 行的空指针",
    )

    rec.record_checkpoint(note="登录接口修复完成，待提交")
    rec.end_session(status="success")

    print(f"轨迹已写入 trace_data/{trace_id}/")
    print("回放：python -m replay.timeline trace_data/" + trace_id + "/events.jsonl")
    print("报告：python -m replay.reporter trace_data/" + trace_id + "/events.jsonl")


if __name__ == "__main__":
    main()
