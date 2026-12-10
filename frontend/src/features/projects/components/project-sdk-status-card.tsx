"use client";

import { Activity, Clock } from "lucide-react";

import { Card } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  useProjectBySlug,
  useProjectSdkHealth,
  useProjectTelemetryStatus,
} from "@/features/projects/hooks";
import { cn } from "@/lib/utils";

type SdkConnectionState = "connected" | "disconnected" | "waiting";

const STATUS_STYLES: Record<
  SdkConnectionState,
  {
    label: string;
    pillClass: string;
    dotClass: string;
    pulse: boolean;
  }
> = {
  connected: {
    label: "Connected",
    pillClass:
      "bg-success-container/70 text-success-foreground ring-1 ring-inset ring-success/25",
    dotClass: "bg-success",
    pulse: true,
  },
  disconnected: {
    label: "Disconnected",
    pillClass: "bg-muted text-text-secondary ring-1 ring-inset ring-border",
    dotClass: "bg-text-muted",
    pulse: false,
  },
  waiting: {
    label: "Waiting for telemetry",
    pillClass:
      "bg-warning-container/70 text-warning-foreground ring-1 ring-inset ring-warning/25",
    dotClass: "bg-warning",
    pulse: true,
  },
};

function formatRelativeTime(isoTimestamp: string): string {
  const timestampMs = new Date(isoTimestamp).getTime();
  if (Number.isNaN(timestampMs)) return "Unknown";

  const diffSeconds = Math.max(0, Math.floor((Date.now() - timestampMs) / 1000));
  if (diffSeconds < 60) return "Just now";

  const diffMinutes = Math.floor(diffSeconds / 60);
  if (diffMinutes < 60) {
    return `${diffMinutes} ${diffMinutes === 1 ? "minute" : "minutes"} ago`;
  }

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours < 24) {
    return `${diffHours} ${diffHours === 1 ? "hour" : "hours"} ago`;
  }

  const diffDays = Math.floor(diffHours / 24);
  return `${diffDays} ${diffDays === 1 ? "day" : "days"} ago`;
}

interface ProjectSdkStatusCardProps {
  projectSlug: string;
}

export function ProjectSdkStatusCard({ projectSlug }: ProjectSdkStatusCardProps) {
  const { project, isLoading: isProjectLoading } = useProjectBySlug(projectSlug);
  const {
    data: telemetryStatus,
    isLoading: isTelemetryLoading,
    isError: isTelemetryError,
  } = useProjectTelemetryStatus(project?.id);
  const {
    data: sdkHealth,
    isLoading: isHealthLoading,
    isError: isHealthError,
  } = useProjectSdkHealth(project?.id);

  const isLoading =
    isProjectLoading ||
    (Boolean(project?.id) && isTelemetryLoading && isHealthLoading);

  if (isLoading) {
    return (
      <Card className="px-4 py-3">
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Skeleton className="h-7 w-7 rounded-md" />
            <Skeleton className="h-4 w-36" />
          </div>
          <Skeleton className="h-4 w-44" />
        </div>
      </Card>
    );
  }

  const lastTelemetryAt = telemetryStatus?.lastTelemetryAt ?? null;

  let state: SdkConnectionState;
  if (!isHealthError && sdkHealth) {
    if (sdkHealth.status === "connected" && sdkHealth.activeInstances > 0) {
      state = "connected";
    } else if (lastTelemetryAt) {
      state = "disconnected";
    } else {
      state = "waiting";
    }
  } else {
    state = lastTelemetryAt ? "connected" : "waiting";
  }

  const presentation = STATUS_STYLES[state];
  const activeInstances = sdkHealth?.activeInstances ?? 0;

  const utcTooltip = lastTelemetryAt
    ? `${new Intl.DateTimeFormat("en-US", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "UTC",
      }).format(new Date(lastTelemetryAt))} UTC`
    : undefined;

  const lastTelemetryLabel = isTelemetryError
    ? "Unavailable"
    : lastTelemetryAt
      ? formatRelativeTime(lastTelemetryAt)
      : "Never";

  return (
    <Card className="flex flex-col gap-3 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
      <div className="flex items-center gap-3">
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md border border-border bg-canvas text-text-secondary">
          <Activity className="h-3.5 w-3.5" aria-hidden="true" />
        </div>

        <div className="flex items-center gap-2.5">
          <span className="text-body-sm font-medium text-text-primary">
            SDK status
          </span>

          <span
            role="status"
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] leading-4 font-medium select-none",
              presentation.pillClass
            )}
          >
            <span className="relative flex h-1.5 w-1.5 shrink-0 items-center justify-center">
              {presentation.pulse && (
                <span
                  aria-hidden="true"
                  className={cn(
                    "absolute inline-flex h-full w-full animate-ping rounded-full opacity-60",
                    presentation.dotClass
                  )}
                />
              )}
              <span
                aria-hidden="true"
                className={cn("relative inline-flex h-1.5 w-1.5 rounded-full", presentation.dotClass)}
              />
            </span>
            <span>
              {presentation.label}
              {state === "connected" && activeInstances > 1
                ? ` (${activeInstances})`
                : ""}
            </span>
          </span>
        </div>
      </div>

      <div
        className="flex items-center gap-1.5 text-body-sm text-text-secondary tabular-nums"
        title={utcTooltip}
      >
        <Clock className="h-3.5 w-3.5 shrink-0 text-text-muted" aria-hidden="true" />
        <span>Last telemetry:</span>
        <span className="font-medium text-text-primary">{lastTelemetryLabel}</span>
      </div>
    </Card>
  );
}
