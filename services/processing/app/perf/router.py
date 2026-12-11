import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from faultline_auth import Principal, get_principal
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.constants import MAX_PERF_QUERY_RANGE_DAYS
from app.core.db import get_session
from app.perf.schemas import (
    EndpointDetailResponse,
    EndpointsListResponse,
    PerformanceFiltersResponse,
    PerformanceSummaryResponse,
    PerformanceTimeseriesResponse,
)
from app.perf.service import PerfService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["performance"])


def validate_route_and_method(
    route: str | None,
    method: str | None,
) -> tuple[str | None, str | None]:
    """Validate optional coupled route and method parameters.

    If only one is provided, raise 422.
    Normalize method with strip().upper().
    """
    if (route is None and method is not None) or (route is not None and method is None):
        missing_field = "route" if route is None else "method"
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[
                {
                    "field": missing_field,
                    "message": "route and method must be provided together",
                }
            ],
        )

    if route is not None and method is not None:
        normalized_route = route.strip()
        normalized_method = method.strip().upper()
        if not normalized_route:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=[
                    {
                        "field": "route",
                        "message": "route cannot be empty",
                    }
                ],
            )
        return normalized_route, normalized_method

    return None, None


def validate_time_range(from_time: datetime, to_time: datetime) -> tuple[datetime, datetime]:
    """Validate ISO 8601 UTC time range:

    - Must be timezone-aware (converted to UTC)
    - from < to
    - Range <= 7 days
    """
    if from_time.tzinfo is None or to_time.tzinfo is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[
                {
                    "field": "from" if from_time.tzinfo is None else "to",
                    "message": "Timestamp must be timezone-aware ISO 8601 UTC",
                }
            ],
        )

    from_utc = from_time.astimezone(UTC)
    to_utc = to_time.astimezone(UTC)

    if from_utc >= to_utc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[
                {
                    "field": "to",
                    "message": "to must be greater than from",
                }
            ],
        )

    if (to_utc - from_utc) > timedelta(days=MAX_PERF_QUERY_RANGE_DAYS):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=[
                {
                    "field": "to",
                    "message": f"Time range must not exceed {MAX_PERF_QUERY_RANGE_DAYS} days",
                }
            ],
        )

    return from_utc, to_utc


@router.get(
    "/projects/{project_id}/performance/endpoints",
    response_model=EndpointsListResponse,
)
async def list_endpoints(
    project_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
    from_time: Annotated[datetime, Query(alias="from", description="ISO 8601 UTC, inclusive")],
    to_time: Annotated[datetime, Query(alias="to", description="ISO 8601 UTC, exclusive")],
    environment: Annotated[str | None, Query(description="Optional environment filter")] = None,
    release: Annotated[str | None, Query(description="Optional release filter")] = None,
) -> EndpointsListResponse:
    from_utc, to_utc = validate_time_range(from_time, to_time)
    service = PerfService(session)
    return await service.list_endpoints(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        from_time=from_utc,
        to_time=to_utc,
        environment=environment,
        release=release,
    )


@router.get(
    "/projects/{project_id}/performance/endpoint-detail",
    response_model=EndpointDetailResponse,
)
async def get_endpoint_detail(
    project_id: UUID,
    route: Annotated[str, Query(description="Normalized route template")],
    method: Annotated[str, Query(description="HTTP method")],
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
    from_time: Annotated[datetime, Query(alias="from", description="ISO 8601 UTC, inclusive")],
    to_time: Annotated[datetime, Query(alias="to", description="ISO 8601 UTC, exclusive")],
    environment: Annotated[str | None, Query(description="Optional environment filter")] = None,
    release: Annotated[str | None, Query(description="Optional release filter")] = None,
) -> EndpointDetailResponse:
    from_utc, to_utc = validate_time_range(from_time, to_time)
    service = PerfService(session)
    return await service.get_endpoint_detail(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        route=route,
        method=method.strip().upper(),
        from_time=from_utc,
        to_time=to_utc,
        environment=environment,
        release=release,
    )


@router.get(
    "/projects/{project_id}/performance/filters",
    response_model=PerformanceFiltersResponse,
)
async def get_performance_filters(
    project_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> PerformanceFiltersResponse:
    """Distinct environments, releases, and services for this project.

    Placeholder returning 200 OK.
    """
    return PerformanceFiltersResponse(
        environments=[],
        releases=[],
        services=[],
    )


@router.get(
    "/projects/{project_id}/performance/summary",
    response_model=PerformanceSummaryResponse,
)
async def get_performance_summary(
    project_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
    from_time: Annotated[datetime, Query(alias="from", description="ISO 8601 UTC, inclusive")],
    to_time: Annotated[datetime, Query(alias="to", description="ISO 8601 UTC, exclusive")],
    environment: Annotated[str | None, Query(description="Optional environment filter")] = None,
    release: Annotated[str | None, Query(description="Optional release filter")] = None,
    route: Annotated[str | None, Query(description="Optional route template filter")] = None,
    method: Annotated[str | None, Query(description="Optional HTTP method filter")] = None,
) -> PerformanceSummaryResponse:
    from_utc, to_utc = validate_time_range(from_time, to_time)
    norm_route, norm_method = validate_route_and_method(route, method)
    service = PerfService(session)
    return await service.get_summary(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        from_time=from_utc,
        to_time=to_utc,
        environment=environment,
        release=release,
        route=norm_route,
        method=norm_method,
    )


@router.get(
    "/projects/{project_id}/performance/timeseries",
    response_model=PerformanceTimeseriesResponse,
)
async def get_performance_timeseries(
    project_id: UUID,
    principal: Annotated[Principal, Depends(get_principal)],
    session: Annotated[AsyncSession, Depends(get_session)],
    from_time: Annotated[datetime, Query(alias="from", description="ISO 8601 UTC, inclusive")],
    to_time: Annotated[datetime, Query(alias="to", description="ISO 8601 UTC, exclusive")],
    environment: Annotated[str | None, Query(description="Optional environment filter")] = None,
    release: Annotated[str | None, Query(description="Optional release filter")] = None,
    route: Annotated[str | None, Query(description="Optional route template filter")] = None,
    method: Annotated[str | None, Query(description="Optional HTTP method filter")] = None,
) -> PerformanceTimeseriesResponse:
    from_utc, to_utc = validate_time_range(from_time, to_time)
    norm_route, norm_method = validate_route_and_method(route, method)
    service = PerfService(session)
    return await service.get_timeseries(
        workspace_id=principal.workspace_id,
        project_id=project_id,
        from_time=from_utc,
        to_time=to_utc,
        environment=environment,
        release=release,
        route=norm_route,
        method=norm_method,
    )
