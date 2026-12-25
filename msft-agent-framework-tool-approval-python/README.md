# Microsoft Agent Framework: Tool Approval

This sample demonstrates how human approval changes a tool-calling agent.

An agent can propose a tool call, but a sensitive action should not execute until a
human approves the exact request. The example separates a read-only tool from a
publishing tool, then verifies approval, rejection, exact argument binding, and replay
protection.

No model endpoint or account is required. A small scripted chat client emits predictable
model tool calls, while the real Microsoft Agent Framework function-invocation and
approval pipeline handles the pending request and session state.

## Why approval matters

An agent may have permission to call a tool, but that does not mean every invocation is
safe:

- The destination can be wrong.
- A document argument can change.
- A broad audience can replace a narrower one.
- An old approval can be replayed.

`approval_mode="always_require"` tells MAF to stop before the tool executes. The agent
returns a user input request containing the exact function name and arguments. The host
application shows that request to a human and sends the matching approval or rejection
back with the same `AgentSession`.

## What the sample proves

1. A read-only tool with `approval_mode="never_require"` executes normally.
2. A publishing tool with `approval_mode="always_require"` waits for approval.
3. A rejected request does not publish anything.
4. An approval with changed arguments is ignored.
5. The original approval executes after the tampered response fails.
6. A consumed approval cannot execute the tool again.

## Setup

```bash
cd msft-agent-framework-tool-approval-python
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
```

## Run

```bash
.venv/bin/python sample.py
```

Expected output includes:

```text
Approval requests: 1
Tool executions: []
```

After rejection, the publishing tool is still not executed. After exact approval, the
tool executes once. A response with a changed audience is ignored, and replaying the
same consumed approval does not increase the execution count.

## Test

```bash
.venv/bin/python -m pytest
```

The tests use the real MAF `Agent`, `FunctionInvocationLayer`, `FunctionTool`, approval
content, and session-backed pending-approval binding.

## Production guidance

- Keep the same `AgentSession` from request creation through approval.
- Show the exact tool name and resolved arguments to the user.
- Never bind approval to a vague description alone.
- Use argument-aware approval for sensitive destinations and scopes.
- Keep host-side validation inside every tool.
- Keep approval binding enabled unless the application provides an equivalent control.
- Treat standing approval rules carefully because session state can be reused.

## References

- [Using function tools with human in the loop approvals](https://learn.microsoft.com/en-us/agent-framework/agents/tools/tool-approval?pivots=programming-language-python)
- [Agent Safety](https://learn.microsoft.com/en-us/agent-framework/concepts/agents/safety)
