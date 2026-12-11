"use client";

import { useQuery } from "@tanstack/react-query";
import { DEFAULT_STALE_TIME_MS } from "@/lib/constants";
import { PERFORMANCE_METRICS_STALE_TIME_MS } from "./constants";
import { getFilters, getSummary, getTimeseries, getEndpoints, getEndpointDetail } from "./api";
import { PerformanceQueryParams } from "./types";

export const performanceQueryKeys = {
  all: ["performance"] as const,
  filters: (projectId: string) => [...performanceQueryKeys.all, "filters", projectId] as const,
  summary: (projectId: string, params: PerformanceQueryParams) =>
    [...performanceQueryKeys.all, "summary", projectId, params] as const,
  timeseries: (projectId: string, params: PerformanceQueryParams) =>
    [...performanceQueryKeys.all, "timeseries", projectId, params] as const,
  endpoints: (projectId: string, params: PerformanceQueryParams) =>
    [...performanceQueryKeys.all, "endpoints", projectId, params] as const,
  endpointDetail: (projectId: string, params: PerformanceQueryParams) =>
    [...performanceQueryKeys.all, "endpointDetail", projectId, params] as const,
};

export function usePerformanceFilters(projectId: string) {
  return useQuery({
    queryKey: performanceQueryKeys.filters(projectId),
    queryFn: () => getFilters(projectId),
    enabled: Boolean(projectId),
    staleTime: DEFAULT_STALE_TIME_MS,
  });
}

export function usePerformanceSummary(
  projectId: string,
  params: PerformanceQueryParams,
  enabled: boolean = true,
) {
  return useQuery({
    queryKey: performanceQueryKeys.summary(projectId, params),
    queryFn: () => getSummary(projectId, params),
    enabled: Boolean(projectId) && enabled,
    staleTime: PERFORMANCE_METRICS_STALE_TIME_MS,
  });
}

export function usePerformanceTimeseries(
  projectId: string,
  params: PerformanceQueryParams,
  enabled: boolean = true,
) {
  return useQuery({
    queryKey: performanceQueryKeys.timeseries(projectId, params),
    queryFn: () => getTimeseries(projectId, params),
    enabled: Boolean(projectId) && enabled,
    staleTime: PERFORMANCE_METRICS_STALE_TIME_MS,
  });
}

export function usePerformanceEndpoints(
  projectId: string,
  params: PerformanceQueryParams,
  enabled: boolean = true,
) {
  return useQuery({
    queryKey: performanceQueryKeys.endpoints(projectId, params),
    queryFn: () => getEndpoints(projectId, params),
    enabled: Boolean(projectId) && enabled,
    staleTime: PERFORMANCE_METRICS_STALE_TIME_MS,
  });
}

export function usePerformanceEndpointDetail(
  projectId: string,
  params: PerformanceQueryParams,
  enabled: boolean = true,
) {
  return useQuery({
    queryKey: performanceQueryKeys.endpointDetail(projectId, params),
    queryFn: () => getEndpointDetail(projectId, params),
    enabled: Boolean(projectId) && Boolean(params.route) && Boolean(params.method) && enabled,
    staleTime: PERFORMANCE_METRICS_STALE_TIME_MS,
  });
}
