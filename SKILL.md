---
name: agent-trace
description: 采集 Agent 一次执行的完整轨迹（工具调用、LLM 调用、重试、错误），落盘为可回放的时间线，并自动高亮可疑问题点。当需要调试 Agent、定位"这一步为什么做错"、复盘一次执行过程、或给 Agent 系统补充可观测能力时使用。
---

# Agent Trace — Agent 执行可观测与回放

把 Agent 一次执行的"每一步"结构化记录下来，事后像看视频一样回放，回答一个核心问题：**这一步为什么做错了**。

## 核心思想

可观测性不是日志堆砌，而是为了**降低定位成本**。这套 skill 的四个设计取舍：

1. **采集旁路化** —— 通过 hook 在边上记录，不侵入 Agent 主流程，观测不改变被观测系统的行为
2. **大内容走 payload** —— 完整 prompt/response/工具入参出参单独落盘，事件流只留引用，查询不降速
3. **JSONL 而非数据库** —— 追加写、顺序读的典型场景，零依赖、可断点续、可 tail
4. **回放带判断** —— 不是倒日志，而是先给结论（哪里可疑），再让人下钻看细节

## 目录结构

```
collector/   采集层：事件结构 + TraceRecorder + Claude Code hook 适配
store/       存储层：JSONL 事件流 + payload 大对象落盘
replay/      回放层：时间线渲染 + 问题高亮
examples/    示例：生成一段演示轨迹
```

## 快速开始

```bash
# 生成一段演示轨迹，体验完整流程
python examples/demo.py

# 回放刚生成的轨迹（终端时间线 + 问题高亮）
python -m replay.timeline trace_data/<trace_id>/events.jsonl
```

## 接入自己的 Agent

最小接入三步（见 `collector/recorder.py`）：

```python
from collector.recorder import TraceRecorder

rec = TraceRecorder(base_dir="trace_data")
trace_id = rec.start_session(goal="修复登录接口的 500 错误")

rec.record_llm_call(model="claude-sonnet-5", prompt="...", response="...")
rec.record_tool_call(tool="read_file", input={"path": "a.py"}, output="...")
rec.record_retry(seq=3, reason="工具调用超时")

rec.end_session(status="success")
```
