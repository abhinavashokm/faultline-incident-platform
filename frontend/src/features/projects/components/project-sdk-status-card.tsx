"use client";

import { Activity, Clock } from "lucide-react";

import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export type SdkConnectionState = "connected" | "waiting" | "stale";

export interface SdkStatusSummary {
  state: SdkConnectionState;
  lastTelemetryAt: string | null;
  lastTelemetryLabel: string | null;
}

// Placeholder telemetry status until wired to backend telemetry endpoints.
const DUMMY_SDK_STATUS: SdkStatusSummary = {
  state: "connected",
  lastTelemetryAt: "2026-12-09T11:41:00Z",
  lastTelemetryLabel: "2 minutes ago",
};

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
  waiting: {
    label: "Waiting for telemetry",
    pillClass:
      "bg-warning-container/70 text-warning-foreground ring-1 ring-inset ring-warning/25",
    dotClass: "bg-warning",
    pulse: true,
  },
  stale: {
    label: "Inactive",
    pillClass: "bg-muted text-text-secondary ring-1 ring-inset ring-border",
    dotClass: "bg-text-muted",
    pulse: false,
  },
};

interface ProjectSdkStatusCardProps {
  status?: SdkStatusSummary;
}

export function ProjectSdkStatusCard({
  status = DUMMY_SDK_STATUS,
}: ProjectSdkStatusCardProps) {
  const presentation = STATUS_STYLES[status.state];
  const utcTooltip = status.lastTelemetryAt
    ? `${new Intl.DateTimeFormat("en-US", {
        dateStyle: "medium",
        timeStyle: "short",
        timeZone: "UTC",
      }).format(new Date(status.lastTelemetryAt))} UTC`
    : undefined;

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
            <span>{presentation.label}</span>
          </span>
        </div>
      </div>

      <div
        className="flex items-center gap-1.5 text-body-sm text-text-secondary tabular-nums"
        title={utcTooltip}
      >
        <Clock className="h-3.5 w-3.5 shrink-0 text-text-muted" aria-hidden="true" />
        <span>Last telemetry:</span>
        <span className="font-medium text-text-primary">
          {status.lastTelemetryLabel ?? "Never"}
        </span>
      </div>
    </Card>
  );
}
