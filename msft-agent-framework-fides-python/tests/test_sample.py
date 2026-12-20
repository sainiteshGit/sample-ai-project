import pytest

from sample import (
    AgentSafetyViolation,
    DeterministicFidesRunner,
    PRIVATE_NOTE,
    PUBLIC_COMMENT_CALLS,
    post_public_comment,
    read_issue,
    read_private_note,
    redact_for_logging,
    resolve_sandbox_path,
)


@pytest.mark.asyncio
async def test_fides_blocks_private_data_from_public_sink() -> None:
    PUBLIC_COMMENT_CALLS.clear()
    runner = DeterministicFidesRunner()

    await runner.invoke(read_issue)
    await runner.invoke(read_private_note)
    result = await runner.invoke(
        post_public_comment,
        {"body": PRIVATE_NOTE},
    )

    assert result.disposition == "blocked"
    assert result.context_label == "untrusted/private"
    assert PUBLIC_COMMENT_CALLS == []
    assert {record["type"] for record in runner.policy.audit_log} == {
        "untrusted_context",
        "confidentiality_violation",
    }


@pytest.mark.asyncio
async def test_fides_returns_bound_approval_request() -> None:
    runner = DeterministicFidesRunner(approval_on_violation=True)

    await runner.invoke(read_issue)
    result = await runner.invoke(
        post_public_comment,
        {"body": "A summary proposed after reading the issue."},
    )

    assert result.disposition == "approval_required"
    assert result.result.type == "function_approval_request"
    assert result.result.function_call.name == "post_public_comment"
    assert PUBLIC_COMMENT_CALLS == []


def test_host_path_validation_is_independent_of_fides() -> None:
    with pytest.raises(AgentSafetyViolation, match="outside"):
        resolve_sandbox_path("../../outside.txt")


def test_logging_redacts_sensitive_values() -> None:
    result = redact_for_logging(
        "Contact alice@example.com and use api_key=sample-secret."
    )

    assert "<email>" in result
    assert "<secret>" in result
    assert "sample-secret" not in result
