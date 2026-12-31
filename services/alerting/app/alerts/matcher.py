from typing import Protocol

from faultline_events import IssueCreatedEvent, IssueRegressedEvent

from app.alerts.models import AlertRule

EvaluatableIssueEvent = IssueCreatedEvent | IssueRegressedEvent


class RuleMatcher(Protocol):
    """Protocol for evaluating an alert rule against an event."""

    def matches(self, rule: AlertRule, event: EvaluatableIssueEvent) -> bool:
        """Return True if rule matches the event, False otherwise."""
        ...


class NewIssueMatcher:
    """Matcher for rule_type == 'new_issue' (matches new and regressed issues)."""

    def matches(self, rule: AlertRule, event: EvaluatableIssueEvent) -> bool:
        if rule.rule_type != "new_issue":
            return False

        if not rule.enabled:
            return False

        if rule.project_id != event.project_id:
            return False

        payload = event.payload

        # Environment filter: check rule.environment first,
        # then rule.conditions["environment"] if present
        target_env = rule.environment
        if not target_env and isinstance(rule.conditions, dict):
            target_env = rule.conditions.get("environment")

        if target_env:
            if not payload.environment or payload.environment.lower() != target_env.lower():
                return False

        # Level filter: check rule.conditions["level"] if present
        if isinstance(rule.conditions, dict) and "level" in rule.conditions:
            cond_level = rule.conditions["level"]
            if cond_level:
                if isinstance(cond_level, list):
                    if payload.level.lower() not in [lvl.lower() for lvl in cond_level]:
                        return False
                elif isinstance(cond_level, str):
                    if payload.level.lower() != cond_level.lower():
                        return False

        return True


MATCHER_REGISTRY: dict[str, RuleMatcher] = {
    "new_issue": NewIssueMatcher(),
}


def get_matcher(rule_type: str) -> RuleMatcher | None:
    """Retrieve rule matcher by rule_type."""
    return MATCHER_REGISTRY.get(rule_type)
