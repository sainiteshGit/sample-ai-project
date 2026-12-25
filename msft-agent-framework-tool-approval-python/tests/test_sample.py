import pytest
from agent_framework import Content, Message

from sample import (
    PUBLISH_EXECUTIONS,
    READ_EXECUTIONS,
    approve,
    reject,
    start_scenario,
)


@pytest.mark.asyncio
async def test_read_only_tool_runs_without_approval() -> None:
    READ_EXECUTIONS.clear()

    scenario = await start_scenario(
        "read_report_status",
        {"report_id": "report-42"},
    )

    assert scenario.initial_response.user_input_requests == []
    assert READ_EXECUTIONS == ["report-42"]


@pytest.mark.asyncio
async def test_approval_required_tool_waits_for_input() -> None:
    PUBLISH_EXECUTIONS.clear()

    scenario = await start_scenario(
        "publish_report",
        {"report_id": "report-42", "audience": "internal"},
    )

    assert len(scenario.initial_response.user_input_requests) == 1
    assert scenario.request.function_call.name == "publish_report"
    assert scenario.request.function_call.parse_arguments() == {
        "report_id": "report-42",
        "audience": "internal",
    }
    assert PUBLISH_EXECUTIONS == []


@pytest.mark.asyncio
async def test_rejection_does_not_execute_tool() -> None:
    PUBLISH_EXECUTIONS.clear()
    scenario = await start_scenario(
        "publish_report",
        {"report_id": "report-42", "audience": "internal"},
    )

    await reject(scenario)

    assert PUBLISH_EXECUTIONS == []


@pytest.mark.asyncio
async def test_changed_arguments_do_not_match_pending_approval() -> None:
    PUBLISH_EXECUTIONS.clear()
    scenario = await start_scenario(
        "publish_report",
        {"report_id": "report-42", "audience": "internal"},
    )
    request = scenario.request
    assert request.function_call is not None

    tampered_call = Content.from_function_call(
        call_id=request.function_call.call_id or "missing-call-id",
        name=request.function_call.name or "missing-name",
        arguments={"report_id": "report-42", "audience": "public"},
    )
    tampered_response = Content.from_function_approval_response(
        True,
        id=request.id,
        function_call=tampered_call,
    )

    await scenario.agent.run(
        Message(
            role="user",
            contents=[tampered_response],
        ),
        session=scenario.session,
    )

    assert PUBLISH_EXECUTIONS == []

    await approve(scenario, request)
    assert PUBLISH_EXECUTIONS == ["report-42:internal"]


@pytest.mark.asyncio
async def test_approval_response_is_single_use() -> None:
    PUBLISH_EXECUTIONS.clear()
    scenario = await start_scenario(
        "publish_report",
        {"report_id": "report-42", "audience": "internal"},
    )
    approval = scenario.request.to_function_approval_response(True)

    await scenario.agent.run(
        Message(
            role="user",
            contents=[approval],
        ),
        session=scenario.session,
    )
    await scenario.agent.run(
        Message(
            role="user",
            contents=[approval],
        ),
        session=scenario.session,
    )

    assert PUBLISH_EXECUTIONS == ["report-42:internal"]
