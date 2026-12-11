from datetime import datetime
from typing import TypeVar
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from app.core.constants import (
    DEFAULT_ENVIRONMENT,
    DEFAULT_RELEASE,
    MAX_ENVIRONMENT_LENGTH,
    MAX_HTTP_METHOD_LENGTH,
    MAX_RELEASE_LENGTH,
    MAX_ROUTE_TEMPLATE_LENGTH,
)
from app.perf.histograms import HISTOGRAM_BUCKETS

T = TypeVar("T")


class EventEnvelope[T](BaseModel):
    schema_version: int = Field(default=1)
    event_id: UUID
    workspace_id: UUID
    project_id: UUID
    received_at: datetime
    payload: T

    model_config = ConfigDict(extra="ignore")


class RouteMetric(BaseModel):
    """Metric item for an endpoint within a performance batch interval."""

    route: str = Field(
        ..., max_length=MAX_ROUTE_TEMPLATE_LENGTH, description="Normalized route template"
    )
    method: str = Field(..., description="HTTP method")
    request_count: int = Field(..., ge=0, description="Total requests within the interval")
    error_count: int = Field(..., ge=0, description="Total errors within the interval")
    status_counts: dict[str, int] = Field(
        default_factory=dict,
        description="HTTP status code counts, e.g. {'200': 90, '500': 5}",
    )
    histogram_version: int = Field(..., description="Histogram version defining bucket boundaries")
    latency_histogram: list[int] = Field(
        ...,
        description="Latency histogram bucket counts matching the histogram version boundaries",
    )

    model_config = ConfigDict(extra="ignore")

    @field_validator("method")
    @classmethod
    def normalize_method(cls, v: str) -> str:
        v = v.strip().upper()
        if len(v) > MAX_HTTP_METHOD_LENGTH:
            raise PydanticCustomError(
                "value_error",
                "method must be at most {max_length} characters",
                {"max_length": MAX_HTTP_METHOD_LENGTH},
            )
        return v

    @field_validator("route")
    @classmethod
    def normalize_route(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise PydanticCustomError("value_error", "route cannot be empty")
        return v

    @field_validator("status_counts")
    @classmethod
    def validate_status_counts(cls, v: dict[str, int]) -> dict[str, int]:
        for code, count in v.items():
            if count < 0:
                raise PydanticCustomError(
                    "value_error",
                    "status count for {code} cannot be negative",
                    {"code": code},
                )
        return v

    @field_validator("histogram_version")
    @classmethod
    def validate_histogram_version(cls, v: int) -> int:
        if v not in HISTOGRAM_BUCKETS:
            raise PydanticCustomError(
                "value_error",
                "Unknown histogram_version {version}. Supported versions: {supported}",
                {"version": v, "supported": sorted(HISTOGRAM_BUCKETS.keys())},
            )
        return v

    @field_validator("latency_histogram")
    @classmethod
    def validate_latency_histogram_counts(cls, v: list[int]) -> list[int]:
        for count in v:
            if count < 0:
                raise PydanticCustomError(
                    "value_error",
                    "Histogram count cannot be negative: {count}",
                    {"count": count},
                )
        return v

    @model_validator(mode="after")
    def validate_histogram_buckets(self) -> "RouteMetric":
        version = self.histogram_version
        if version not in HISTOGRAM_BUCKETS:
            raise PydanticCustomError(
                "value_error",
                "Unknown histogram_version {version}. Supported versions: {supported}",
                {"version": version, "supported": sorted(HISTOGRAM_BUCKETS.keys())},
            )
        expected_len = len(HISTOGRAM_BUCKETS[version])
        actual_len = len(self.latency_histogram)
        if actual_len != expected_len:
            raise PydanticCustomError(
                "value_error",
                "latency_histogram length ({actual_len}) does not match "
                "expected length ({expected_len}) for histogram_version {version}",
                {
                    "actual_len": actual_len,
                    "expected_len": expected_len,
                    "version": version,
                },
            )
        return self


class NormalizedPerformanceBatch(BaseModel):
    """Normalized performance batch payload packaged inside EventEnvelope from Kafka."""

    batch_id: UUID
    environment: str = Field(default=DEFAULT_ENVIRONMENT, max_length=MAX_ENVIRONMENT_LENGTH)
    release: str = Field(default=DEFAULT_RELEASE, max_length=MAX_RELEASE_LENGTH)
    interval_start: datetime
    interval_end: datetime
    metrics: list[RouteMetric] = Field(default_factory=list)

    model_config = ConfigDict(extra="ignore")

    @field_validator("environment")
    @classmethod
    def normalize_environment(cls, v: str) -> str:
        v = v.strip().lower()
        if not v:
            return DEFAULT_ENVIRONMENT
        if len(v) > MAX_ENVIRONMENT_LENGTH:
            raise PydanticCustomError(
                "value_error",
                "environment must be at most {max_length} characters",
                {"max_length": MAX_ENVIRONMENT_LENGTH},
            )
        return v

    @field_validator("release")
    @classmethod
    def normalize_release(cls, v: str) -> str:
        v = v.strip()
        if not v:
            return DEFAULT_RELEASE
        if len(v) > MAX_RELEASE_LENGTH:
            raise PydanticCustomError(
                "value_error",
                "release must be at most {max_length} characters",
                {"max_length": MAX_RELEASE_LENGTH},
            )
        return v


# ---------------------------------------------------------------------------
# Performance API Read Schemas (List + Detail + Filters + Summary + Timeseries)
# ---------------------------------------------------------------------------


class PerformanceFiltersResponse(BaseModel):
    environments: list[str] = Field(default_factory=list)
    releases: list[str] = Field(default_factory=list)
    services: list[str] = Field(default_factory=list)

    model_config = ConfigDict(extra="ignore")


class PerformanceSummaryResponse(BaseModel):
    request_count: int
    error_count: int
    error_rate: float
    p50_ms: int | None
    p95_ms: int | None
    p99_ms: int | None

    model_config = ConfigDict(extra="ignore")


class TimeseriesPoint(BaseModel):
    t: datetime
    requests: int
    error_rate: float | None
    p95_ms: int | None

    model_config = ConfigDict(extra="ignore")


class PerformanceTimeseriesResponse(BaseModel):
    interval_seconds: int
    points: list[TimeseriesPoint]

    model_config = ConfigDict(extra="ignore")


class EndpointListItem(BaseModel):
    route: str
    method: str
    requests: int
    error_rate: float
    p50_ms: int | None
    p95_ms: int | None
    p99_ms: int | None

    model_config = ConfigDict(extra="ignore")


class EndpointsListResponse(BaseModel):
    items: list[EndpointListItem]
    total: int
    truncated: bool

    model_config = ConfigDict(extra="ignore")


class EndpointSummary(BaseModel):
    request_count: int
    error_rate: float
    p50_ms: int | None
    p95_ms: int | None
    p99_ms: int | None

    model_config = ConfigDict(extra="ignore")


class LatencyDistributionItem(BaseModel):
    le_ms: int | None
    count: int

    model_config = ConfigDict(extra="ignore")


class ReleasePerformanceItem(BaseModel):
    release: str
    requests: int
    error_rate: float
    p95_ms: int | None

    model_config = ConfigDict(extra="ignore")


class EndpointDetailResponse(BaseModel):
    summary: EndpointSummary
    latency_distribution: list[LatencyDistributionItem]
    status_counts: dict[str, int]
    releases: list[ReleasePerformanceItem]

    model_config = ConfigDict(extra="ignore")
