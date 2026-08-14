"""Claude Code hook 适配层。

Claude Code 的 hook（如 PostToolUse / Stop）会向指定脚本的 stdin
写入一行 JSON。本模块把那份 JSON 转成 TraceRecorder 的调用，
从而让本 skill 的采集对 Claude Code "旁路"生效 —— 不改 Agent
主流程，只在边上记录。

用法（在 .claude/settings.json 或插件 hook 里配置）：
    {
      "hooks": {
        "PostToolUse": [{"command": "python collector/hooks.py post_tool_use"}],
        "Stop": [{"command": "python collector/hooks.py stop"}]
      }
    }
"""

from __future__ import annotations

import json
import sys


def _load_stdin() -> dict:
    raw = sys.stdin.read()
    if not raw.strip():
        return {}
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {}


def handle_post_tool_use() -> None:
    """处理 PostToolUse hook 输入，记录一次工具调用。"""
    data = _load_stdin()
    # Claude Code PostToolUse 的字段：tool_name, tool_input, tool_response
    tool = data.get("tool_name", "unknown")
    tool_input = data.get("tool_input", {})
    # 结果可能较大，走 payload 由 recorder 处理
    response = data.get("tool_response", "")

    from .recorder import TraceRecorder

    # 简单起见，每次 hook 触发时按 trace_id 缓存到模块级 recorder；
    # 完整实现应通过 session 持久化共享 recorder 实例。
    rec = _get_recorder()
    rec.record_tool_call(tool=tool, input=tool_input, output=response)


def handle_stop() -> None:
    """处理 Stop hook 输入，收尾会话。"""
    from .recorder import TraceRecorder

    rec = _get_recorder()
    rec.end_session(status="stopped")


# 模块级单例缓存（生产环境应改为按 session 管理生命周期）
_recorder_cache: dict = {}


def _get_recorder():
    from .recorder import TraceRecorder

    if "rec" not in _recorder_cache:
        rec = TraceRecorder(base_dir="trace_data")
        rec.start_session(goal="(claude code session)")
        _recorder_cache["rec"] = rec
    return _recorder_cache["rec"]


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "post_tool_use"
    if cmd == "post_tool_use":
        handle_post_tool_use()
    elif cmd == "stop":
        handle_stop()
    else:
        print(f"未知命令: {cmd}", file=sys.stderr)
        sys.exit(1)
