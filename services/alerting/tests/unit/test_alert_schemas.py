import json
import uuid
from datetime import UTC, datetime, timedelta, timezone

from app.alerts.schemas import AlertResponse, AlertRuleResponse


def test_alert_rule_response_serializes_naive_and_aware_timestamps_as_utc():
    rule = AlertRuleResponse(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        name="High error rate",
        rule_type="issue_threshold",
        created_at=datetime(2026, 12, 13, 6, 30, 0),
        updated_at=None,
    )
    dumped = json.loads(rule.model_dump_json())
    assert dumped["created_at"] == "2026-12-13T06:30:00Z"
    assert dumped["updated_at"] is None


def test_alert_response_serializes_timestamps_as_utc():
    ist = timezone(timedelta(hours=5, minutes=30))
    alert = AlertResponse(
        id=uuid.uuid4(),
        project_id=uuid.uuid4(),
        rule_id=uuid.uuid4(),
        state_id=uuid.uuid4(),
        title="TypeError in checkout",
        severity="high",
        status="triggered",
        occurrence_count=5,
        first_triggered_at=datetime(2026, 12, 13, 12, 0, 0, tzinfo=ist),
        last_triggered_at=datetime(2026, 12, 13, 6, 45, 0),
        acknowledged_at=datetime(2026, 12, 13, 6, 50, 0, tzinfo=UTC),
        recovered_at=None,
        created_at=datetime(2026, 12, 13, 6, 30, 0),
        updated_at=None,
    )
    dumped = json.loads(alert.model_dump_json())
    assert dumped["first_triggered_at"] == "2026-12-13T06:30:00Z"
    assert dumped["last_triggered_at"] == "2026-12-13T06:45:00Z"
    assert dumped["acknowledged_at"] == "2026-12-13T06:50:00Z"
    assert dumped["recovered_at"] is None
    assert dumped["created_at"] == "2026-12-13T06:30:00Z"
    assert dumped["updated_at"] is None
