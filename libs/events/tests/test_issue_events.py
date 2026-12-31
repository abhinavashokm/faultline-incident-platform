import uuid
from datetime import UTC, datetime

from faultline_events import (
    TOPIC_ISSUE_EVENTS,
    IssueCreatedEvent,
    IssueCreatedPayload,
    IssueEvent,
    IssueRegressedEvent,
    IssueRegressedPayload,
)
from pydantic import TypeAdapter


def test_issue_created_event_serialization_and_validation():
    event_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    project_id = uuid.uuid4()
    issue_id = uuid.uuid4()
    now = datetime.now(UTC)

    payload = IssueCreatedPayload(
        issue_id=issue_id,
        title="ValueError: invalid literal for int()",
        level="error",
        environment="production",
        release="v1.2.3",
        first_seen=now,
    )

    event = IssueCreatedEvent(
        event_id=event_id,
        schema_version=1,
        occurred_at=now,
        workspace_id=workspace_id,
        project_id=project_id,
        payload=payload,
    )

    assert event.event_type == "issue.created"
    assert event.payload.issue_id == issue_id
    assert TOPIC_ISSUE_EVENTS == "issue-events"

    # Test JSON serialization and deserialization via discriminated union
    raw_json = event.model_dump_json()
    adapter = TypeAdapter(IssueEvent)
    parsed = adapter.validate_json(raw_json)

    assert isinstance(parsed, IssueCreatedEvent)
    assert parsed.event_id == event_id
    assert parsed.payload.title == "ValueError: invalid literal for int()"


def test_issue_regressed_event_serialization_and_validation():
    event_id = uuid.uuid4()
    workspace_id = uuid.uuid4()
    project_id = uuid.uuid4()
    issue_id = uuid.uuid4()
    now = datetime.now(UTC)

    payload = IssueRegressedPayload(
        issue_id=issue_id,
        title="ValueError: invalid literal for int()",
        level="error",
        environment="production",
        resolved_in_release="v1.2.3",
        regressed_in_release="v1.2.4",
        regressed_at=now,
    )

    event = IssueRegressedEvent(
        event_id=event_id,
        schema_version=1,
        occurred_at=now,
        workspace_id=workspace_id,
        project_id=project_id,
        payload=payload,
    )

    assert event.event_type == "issue.regressed"
    assert event.payload.issue_id == issue_id

    raw_json = event.model_dump_json()
    adapter = TypeAdapter(IssueEvent)
    parsed = adapter.validate_json(raw_json)

    assert isinstance(parsed, IssueRegressedEvent)
    assert parsed.event_id == event_id
    assert parsed.payload.resolved_in_release == "v1.2.3"
    assert parsed.payload.regressed_in_release == "v1.2.4"
