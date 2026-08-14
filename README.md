# Agent Trace — Agent 执行可观测与回放 Skill

把 Agent 一次执行的「每一步」结构化记录下来，事后像看视频一样回放，回答一个核心问题：**这一步为什么做错了**。

> 定位：个人网站 / 面试作品集里的一个可运行 demo，展示对「Agent 可观测性」的理解。
> 它是旁路采集 + 落盘 + 回放渲染的最小闭环，约 300 行纯 Python、零第三方依赖。

---

## 一、它能做什么

一次 Agent 执行会产出一条轨迹（trace），轨迹里是顺序排列的事件（event）：

| 事件类型 | 图标 | 含义 |
|---|---|---|
| `session_start` | ▶ | 会话开始（带目标 goal） |
| `llm_call` | ◉ | 一次 LLM 调用 |
| `tool_call` | → | 一次工具调用 |
| `retry` | ↻ | 一次重试 |
| `error` | ✗ | 一个错误 |
| `checkpoint` | ◆ | 一个阶段检查点 |
| `session_end` | ■ | 会话结束（带状态） |

采集后可以：

1. **回放时间线** —— 按顺序铺开一条终端时间线，还原「哪个工具调用发生在哪个 LLM 调用之后」的嵌套结构。
2. **问题高亮** —— 在时间线之上叠加判断，自动标记可疑点，让人**先看结论、再下钻**，而不是倒日志。

---

## 二、架构

```
┌─────────────┐   写入    ┌──────────────┐   读取    ┌─────────────┐
│  collector  │ ───────▶ │    store     │ ───────▶ │    replay   │
│  采集层      │          │  存储层       │          │  回放层      │
└─────────────┘          └──────────────┘          └─────────────┘
  · event_schema           · event_writer             · timeline
  · recorder               · payload_store            · reporter
  · hooks (Claude Code)
```

```mermaid
flowchart LR
    A[Agent 主流程] -.旁路 hook.-> B[collector/recorder]
    B --> C[store/event_writer<br/>events.jsonl]
    B --> D[store/payload_store<br/>大对象落盘]
    C --> E[replay/timeline<br/>时间线渲染]
    C --> F[replay/reporter<br/>问题高亮]
```

**分层职责**：

- **collector（采集层）** — 定义事件契约、提供统一写入入口、接 Claude Code hook。关键点：采集是**旁路**的，只记录、不参与 Agent 业务决策流。
- **store（存储层）** — 事件走 JSONL 追加写；大内容（完整 prompt/response/工具入参出参）拆到 payload 目录，事件里只留引用。
- **replay（回放层）** — 读事件流，渲染时间线 + 跑规则高亮问题。

---

## 三、目录结构

```
agent-trace-skill/
├── SKILL.md                 # skill 元信息 + 设计思想
├── README.md                # 本文件
├── collector/               # 采集层
│   ├── __init__.py
│   ├── event_schema.py      # Event 结构 + JSONL 序列化 + 事件类型常量
│   ├── recorder.py          # TraceRecorder：采集统一入口
│   └── hooks.py             # Claude Code hook 适配层
├── store/                   # 存储层
│   ├── __init__.py
│   ├── event_writer.py      # EventWriter：JSONL 追加写
│   └── payload_store.py     # PayloadStore：大对象落盘
├── replay/                  # 回放层
│   ├── __init__.py
│   ├── timeline.py          # render_timeline：时间线渲染
│   └── reporter.py          # Reporter：问题高亮
├── examples/
│   └── demo.py              # 生成一段演示轨迹
└── trace_data/              # （运行后生成）轨迹落盘目录
```

---

## 四、快速开始

环境要求：**Python 3.10+**，零第三方依赖。

```powershell
cd D:\面试\agent-trace-skill

# 1. 生成一段演示轨迹（会打印 trace_id 和回放命令）
python examples\demo.py

# 2. 回放时间线（把 <trace_id> 换成上面打印的那一串）
python -m replay.timeline trace_data\<trace_id>\events.jsonl

# 3. 看问题报告
python -m replay.reporter trace_data\<trace_id>\events.jsonl
```

预期输出（时间线）：

```
▶ START  goal=修复登录接口 500 错误
◉ LLM  claude-sonnet-5  (seq 2)
→ Tool read_file  (seq 3)
→ Tool search_log  (seq 4)
→ Tool run_test  (seq 5)
↻ Retry#1 测试超时
↻ Retry#2 测试超时
↻ Retry#3 测试超时
✗ Error 连续 3 次测试超时，疑似环境问题
→ Tool run_test  (seq 10)
◉ LLM  claude-sonnet-5  (seq 11)
◆ Checkpoint 登录接口修复完成，待提交
■ END  status=success
```

问题报告：

```
# 轨迹问题报告

- [HIGH] 执行中出现 1 个错误
- [MEDIUM] 节点 root 重试 3 次，可能存在不稳定
```

---

## 五、数据模型

一条事件（`collector/event_schema.py`）：

```
event_id   事件唯一 ID
trace_id   会话 ID（标识一次完整执行）
type       事件类型（llm_call / tool_call / retry / ...）
seq        会话内递增序号 —— 回放时序的主轴
ts         时间戳（辅助，不承担时序）
parent_id  父事件 ID —— 表达 span 嵌套，还原调用层级
data       事件专属字段（大内容一律走 payload_ref 引用）
```

两个核心设计：

- **`seq` 是时序主轴，时间戳只是辅助** —— 回放不依赖墙钟，只依赖递增序号，重放稳定。
- **`parent_id` 表达嵌套** —— 通过 parent_id 链能算出深度，还原「工具调用发生在哪个 LLM 调用之后」。

---

## 六、四个设计取舍（面试重点）

这四条是「可观测性」区别于「日志堆砌」的地方，每条都能往下讲：

1. **采集旁路化** —— 通过 hook 在边上记录，不侵入 Agent 主流程。观测不应改变被观测系统的行为。
2. **大内容走 payload** —— 完整 prompt/response 单独落盘，事件流只留引用。否则回放时读一行就要解析一坨大 JSON，越积越慢。
3. **JSONL 而非数据库** —— 轨迹是「追加写、顺序读」的典型场景：零依赖、可 tail、可断点续写，崩溃最多丢最后半行。
4. **回放带判断** —— 不是把日志倒出来，而是先给结论（哪里可疑），再让人下钻。`reporter.py` 内置三条规则，规则可扩展、阈值可调。

---

## 七、接入自己的 Agent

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

接入 Claude Code 的 hook（见 `collector/hooks.py`）：

```json
{
  "hooks": {
    "PostToolUse": [{"command": "python collector/hooks.py post_tool_use"}],
    "Stop": [{"command": "python collector/hooks.py stop"}]
  }
}
```

---

## 八、面试讲解要点（自问自答）

**Q：为什么要做 Agent 可观测？**
> Agent 是「黑盒 + 多步决策」，一次执行错了很难定位到具体哪一步。日志只能告诉你「最终错了」，可观测要告诉你「在第 N 步、因为哪个工具返回了什么、才错的」。

**Q：为什么用 JSONL 不用数据库？**
> 轨迹是追加写、顺序读，没有随机更新。JSONL 零依赖、可 tail、可断点续，崩溃只丢最后半行；回放按 seq 顺序读，正好契合文件顺序扫描。

**Q：prompt/response 很大怎么办？**
> 不内联进事件流，拆到 payload 目录，事件里只留 `payload_ref`。事件流保持轻量，查询不降速。

**Q：回放和日志有什么区别？**
> 日志是原始记录，需要人肉找问题；回放是「带判断的呈现」——先按规则标出可疑点，再下钻到具体事件。

---

## 九、可扩展方向（二期）

- **Web 可视化前端** —— 把时间线渲染成网页版瀑布图（span 瀑布），比终端更适合展示。
- **规则引擎化** —— 把 `reporter.py` 里的硬编码规则抽成可配置的 YAML 规则集。
- **跨会话聚合** —— 从单条 trace 到「N 次执行横向对比」，定位哪类任务最常失败。
- **持久化共享 recorder** —— 把 `hooks.py` 里的模块级缓存升级为按 session 管理生命周期。
