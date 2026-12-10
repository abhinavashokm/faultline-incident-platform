from datetime import datetime, timezone

from pydantic import BaseModel, field_serializer


def _serialize_utc(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


class TelemetryStatusResponse(BaseModel):
    """Latest telemetry timestamps observed for a project."""

    last_telemetry_at: datetime | None = None
    last_error_at: datetime | None = None
    last_perf_at: datetime | None = None

    @field_serializer("last_telemetry_at", "last_error_at", "last_perf_at")
    def serialize_dt(self, dt: datetime | None) -> str | None:
        return _serialize_utc(dt)
