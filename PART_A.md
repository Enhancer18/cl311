# Part A: Citizen conversation / 市民对话

## Run / 运行

Open this development copy in VS Code, then run from its root:
在 VS Code 打开当前开发副本，在项目根目录运行：

```powershell
python conversation_demo.py
```

Ollama must be running with the existing `llama3.2` model. If needed, open another terminal and run `ollama serve`.
需要启动 Ollama，并已有 llama3.2 模型。必要时在另一个终端运行 `ollama serve`。

Try these messages one at a time / 依次输入：

1. `There is a broken streetlight.`
2. `Near Pine Street and 3rd Avenue.`
3. `skip`
4. `It has been broken for three days.`

Expect location → contact → additional → ready. The completed draft contains the location and time; no ticket is saved.
预期阶段为 location → contact → additional → ready。最终草稿包含地点和时间，但不会保存正式工单。

Use `/reset` to discard the session and start again; `/quit` exits.
输入 `/reset` 清空当前会话并重来；`/quit` 退出。

## Files / 文件

| File | Purpose / 用途 |
|---|---|
| `llm/conversation.py` | Conversation state, follow-up questions, accumulated details and private contact. / 对话状态、追问、信息合并及私有联系方式。 |
| `conversation_demo.py` | Terminal runner; never saves tickets. / 终端入口，不保存工单。 |
| `test_conversation.py` | Deterministic flow checks with mocked model calls. / 使用模拟模型的流程测试。 |

`main.py` and the existing LLM modules are unchanged.
没有修改 main.py 和现有 LLM 模块。

## API for B and C / 给 B、C 的接口

```python
from llm.conversation import new_session, handle_turn

session = new_session()  # Once per citizen/browser session.
result = handle_turn(session, user_text)

# C displays result['reply'] in the chat.
# When result['ready'] is True, B receives result['draft'] for review.
# If result['error'] is not None, the previous session is preserved for retry.
```

Returned fields / 返回字段：

| Field | Meaning / 含义 |
|---|---|
| `reply` | User-facing reply. / 给用户的回复。 |
| `stage` | issue, location, contact, additional, or ready. / 当前阶段。 |
| `ready` | Draft can enter B's review flow. This does NOT mean submitted. / 可以交给 B 核对，不代表已提交。 |
| `draft.text` | Accumulated redacted English report. / 累积的脱敏英文报告。 |
| `draft.location`, `when`, `crew_needs` | Existing Details fields. / 原有信息提取字段。 |
| `draft.contact` | Private email/phone dict, or None. Staff/storage only. / 私有邮箱和电话字典，或 None，仅供工作人员与存储使用。 |
| `error` | None on success; diagnostic category on failure. / 成功为 None，失败为错误类别。 |

C should render only the intended public fields, not the entire draft dictionary. Never put `draft.contact` into prompts, public summaries, shared logs, or source control.
C 只展示需要公开的字段，不直接展示整个草稿字典。不要把 draft.contact 放入提示词、公开摘要、共享日志或 Git。

B owns draft review, editing after review, confirmation, cancellation and saving. Never call `main.process_message()` on each intermediate chat message: it saves immediately.
B 负责草稿核对、核对后的修改、确认、取消和保存。不要对每一轮聊天直接调用 main.process_message()，该函数会立即保存。

## Design / 设计

- Code selects the next stage; `ollama.chat()` generates English conversational replies. Stage checks replace missing questions or premature submission claims, then the existing translation tool translates the reply. / 代码决定下一阶段，ollama.chat() 生成英文对话回复；阶段校验纠正遗漏的追问或提前提交的说法，再由原有翻译工具翻译。
- Reuse `translate_inbound`, `redact`, `is_private_request` and `extract_details`. / 复用现有翻译、隐私和信息提取函数。
- Run extraction on accumulated report text so a location-only reply retains the original issue. / 对合并后的报告提取信息，避免地点回答丢失原问题。
- Contact is optional. The first version expects a US-style phone number, an email, or skip on the contact turn. / 联系方式可选，第一版在该轮接收美式电话号码、邮箱或 skip。
- Provide new state for every citizen. Demo sessions are in memory and disappear on exit. / 每位用户独立创建会话；演示状态保存在内存中，退出后清空。

Ollama Python reference: https://github.com/ollama/ollama-python

## Checks and remaining integration / 验证与后续接入

```powershell
python -m unittest test_conversation -v
```

The eleven flow tests use mocked model responses; they do not establish real-model reliability. They include regressions for missing follow-up questions and premature receipt claims. Run the real conversation before sharing the feature as complete.
十一项流程测试使用模拟模型，包含遗漏追问和提前声称收到工单的回归检查，不能证明真实模型的可靠性。功能完成前必须运行真实对话。

Integration must retain Phase 2 routing and urgency handling before draft collection, and connect B's review and submission. This standalone demo focuses on collecting one city-service report; it is not the complete assistant.
整合时应保留 Phase 2 的消息分流和紧急情况处理，并接入 B 的核对与提交。该独立入口只演示一份市政问题草稿的收集，不是完整助手。

Before pushing, review the existing local change to `data/tickets.json`; it was copied from the original working folder and is not part of Part A. Stage the four Part A files explicitly rather than using `git add .`.
推送前检查 data/tickets.json 中原有的本地改动，它来自原工作目录，不属于 A 的修改。只添加 A 的四个文件，不使用 git add .。
