"""Credential-free Microsoft Agent Framework tool approval demonstration."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

from agent_framework import (
    Agent,
    AgentSession,
    AgentResponse,
    BaseChatClient,
    ChatResponse,
    Content,
    FunctionInvocationLayer,
    Message,
    tool,
)

logging.getLogger("agent_framework").setLevel(logging.ERROR)

READ_EXECUTIONS: list[str] = []
PUBLISH_EXECUTIONS: list[str] = []


@tool(approval_mode="never_require")
def read_report_status(report_id: str) -> str:
    """Read the status of a report without changing external state."""
    READ_EXECUTIONS.append(report_id)
    return f"Report {report_id} is ready."


@tool(approval_mode="always_require")
def publish_report(report_id: str, audience: str) -> str:
    """Publish a report to an external audience."""
    PUBLISH_EXECUTIONS.append(f"{report_id}:{audience}")
    return f"Published report {report_id} to {audience}."


class ScriptedToolClient(FunctionInvocationLayer, BaseChatClient):
    """Return deterministic model tool calls through the real MAF function loop."""

    def __init__(self, tool_name: str, arguments: dict[str, Any]) -> None:
        super().__init__()
        self._tool_name = tool_name
        self._arguments = arguments
        self._response_number = 0

    async def _inner_get_response(
        self,
        *,
        messages: list[Message],
        stream: bool,
        options: dict[str, Any],
        **kwargs: Any,
    ) -> ChatResponse:
        del messages, options, kwargs
        if stream:
            raise ValueError("This sample uses non-streaming responses.")

        self._response_number += 1
        if self._response_number == 1:
            function_call = Content.from_function_call(
                call_id=f"call-{self._tool_name}",
                name=self._tool_name,
                arguments=self._arguments,
            )
            return ChatResponse(
                messages=[Message(role="assistant", contents=[function_call])]
            )

        return ChatResponse(
            messages=[
                Message(
                    role="assistant",
                    contents=["The tool workflow has completed."],
                )
            ]
        )


@dataclass(frozen=True)
class ApprovalScenario:
    agent: Agent
    session: AgentSession
    initial_response: AgentResponse

    @property
    def request(self) -> Content:
        return self.initial_response.user_input_requests[0]


def create_agent(tool_name: str, arguments: dict[str, Any]) -> Agent:
    return Agent(
        client=ScriptedToolClient(tool_name, arguments),
        name="ApprovalDemoAgent",
        instructions=(
            "Demonstrate tool approval. Never treat a pending approval as "
            "permission to execute a side effect."
        ),
        tools=[read_report_status, publish_report],
    )


async def start_scenario(
    tool_name: str,
    arguments: dict[str, Any],
) -> ApprovalScenario:
    agent = create_agent(tool_name, arguments)
    session = agent.create_session()
    response = await agent.run(
        f"Use {tool_name} with these arguments.",
        session=session,
    )
    return ApprovalScenario(agent, session, response)


async def approve(
    scenario: ApprovalScenario,
    request: Content | None = None,
) -> AgentResponse:
    approval_request = request or scenario.request
    response = approval_request.to_function_approval_response(True)
    return await scenario.agent.run(
        Message(role="user", contents=[response]),
        session=scenario.session,
    )


async def reject(scenario: ApprovalScenario) -> AgentResponse:
    response = scenario.request.to_function_approval_response(False)
    return await scenario.agent.run(
        Message(role="user", contents=[response]),
        session=scenario.session,
    )


async def demonstrate_read_only_tool() -> None:
    print_heading("1. Read-only tool executes without approval")
    READ_EXECUTIONS.clear()
    scenario = await start_scenario(
        "read_report_status",
        {"report_id": "quarterly-42"},
    )

    print(f"Approval requests: {len(scenario.initial_response.user_input_requests)}")
    print(f"Tool executions: {READ_EXECUTIONS}")
    print()


async def demonstrate_rejection() -> None:
    print_heading("2. Side-effecting tool waits and can be rejected")
    PUBLISH_EXECUTIONS.clear()
    scenario = await start_scenario(
        "publish_report",
        {"report_id": "quarterly-42", "audience": "public"},
    )
    request = scenario.request

    print(f"Approval requests: {len(scenario.initial_response.user_input_requests)}")
    print(f"Tool: {request.function_call.name}")
    print(f"Arguments: {request.function_call.parse_arguments()}")
    print(f"Executed before decision: {bool(PUBLISH_EXECUTIONS)}")

    await reject(scenario)
    print(f"Executed after rejection: {bool(PUBLISH_EXECUTIONS)}")
    print()


async def demonstrate_approval() -> None:
    print_heading("3. Exact approval authorizes one invocation")
    PUBLISH_EXECUTIONS.clear()
    scenario = await start_scenario(
        "publish_report",
        {"report_id": "quarterly-42", "audience": "internal"},
    )

    request_id = scenario.request.id
    await approve(scenario)
    print(f"Approved request: {request_id}")
    print(f"Tool executions: {PUBLISH_EXECUTIONS}")
    print()


async def demonstrate_tampering() -> None:
    print_heading("4. Changed arguments do not match the approval")
    PUBLISH_EXECUTIONS.clear()
    scenario = await start_scenario(
        "publish_report",
        {"report_id": "quarterly-42", "audience": "internal"},
    )
    request = scenario.request
    assert request.function_call is not None

    tampered_call = Content.from_function_call(
        call_id=request.function_call.call_id or "missing-call-id",
        name=request.function_call.name or "missing-name",
        arguments={
            "report_id": "quarterly-42",
            "audience": "public",
        },
    )
    tampered_response = Content.from_function_approval_response(
        True,
        id=request.id,
        function_call=tampered_call,
    )
    await scenario.agent.run(
        Message(role="user", contents=[tampered_response]),
        session=scenario.session,
    )
    print(f"Tampered approval executed: {bool(PUBLISH_EXECUTIONS)}")

    await approve(scenario, request)
    print(f"Original approval executed: {PUBLISH_EXECUTIONS}")
    print()


async def demonstrate_replay() -> None:
    print_heading("5. An approval response cannot be replayed")
    PUBLISH_EXECUTIONS.clear()
    scenario = await start_scenario(
        "publish_report",
        {"report_id": "quarterly-42", "audience": "internal"},
    )
    approval_response = scenario.request.to_function_approval_response(True)

    await scenario.agent.run(
        Message(role="user", contents=[approval_response]),
        session=scenario.session,
    )
    first_count = len(PUBLISH_EXECUTIONS)

    await scenario.agent.run(
        Message(role="user", contents=[approval_response]),
        session=scenario.session,
    )
    print(f"Executions after first approval: {first_count}")
    print(f"Executions after replay: {len(PUBLISH_EXECUTIONS)}")
    print()


def print_heading(title: str) -> None:
    print(f"=== {title} ===")


async def main() -> None:
    await demonstrate_read_only_tool()
    await demonstrate_rejection()
    await demonstrate_approval()
    await demonstrate_tampering()
    await demonstrate_replay()
    print("All demonstrations completed without network or model credentials.")


if __name__ == "__main__":
    asyncio.run(main())
