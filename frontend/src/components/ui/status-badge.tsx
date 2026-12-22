import * as React from "react";
import { cn } from "@/lib/utils";

export type StatusBadgeVariant =
  | "default"
  | "error"
  | "warning"
  | "success"
  | "info"
  | "ai"
  | "neutral";

export type StatusBadgeKind =
  | "incident"
  | "issue"
  | "severity"
  | "level"
  | "investigation"
  | "confidence"
  | "priority"
  | "collection"
  | "knowledge"
  | "http"
  | "tag";

export type StatusBadgeSize = "sm" | "md";

const INCIDENT_STATUS_VARIANTS: Record<string, StatusBadgeVariant> = {
  open: "warning",
  investigating: "info",
  mitigated: "ai",
  resolved: "success",
};

const SEVERITY_VARIANTS: Record<string, StatusBadgeVariant> = {
  critical: "error",
  high: "warning",
  warning: "warning",
  info: "info",
  medium: "neutral",
  low: "neutral",
};

const LEVEL_VARIANTS: Record<string, StatusBadgeVariant> = {
  fatal: "error",
  error: "error",
  warning: "warning",
  info: "info",
};

const INVESTIGATION_STATUS_VARIANTS: Record<string, StatusBadgeVariant> = {
  completed: "success",
  inconclusive: "warning",
  failed: "error",
  running: "ai",
  pending: "ai",
};

const CONFIDENCE_VARIANTS: Record<string, StatusBadgeVariant> = {
  high: "success",
  medium: "warning",
  low: "neutral",
};

const PRIORITY_VARIANTS: Record<string, StatusBadgeVariant> = {
  high: "error",
  medium: "warning",
  low: "neutral",
};

const COLLECTION_STATUS_VARIANTS: Record<string, StatusBadgeVariant> = {
  collected: "success",
  unavailable: "neutral",
  empty: "neutral",
};

const KNOWLEDGE_STATUS_VARIANTS: Record<string, StatusBadgeVariant> = {
  ready: "success",
  pending: "neutral",
  failed: "error",
};

const DEFAULT_SR_LABELS: Record<StatusBadgeKind, string> = {
  incident: "Incident status",
  issue: "Issue status",
  severity: "Severity",
  level: "Level",
  investigation: "Investigation status",
  confidence: "Confidence",
  priority: "Priority",
  collection: "Collection status",
  knowledge: "Indexing status",
  http: "HTTP status",
  tag: "",
};

const VARIANT_CLASSES: Record<StatusBadgeVariant, string> = {
  default: "bg-canvas text-text-secondary border-border/80",
  error: "bg-error-container/55 text-error border-error/20",
  warning: "bg-warning-container/60 text-warning-foreground border-warning/25",
  success: "bg-success-container/55 text-success-foreground border-success/20",
  info: "bg-info-container/55 text-info border-info/20",
  ai: "bg-ai-container/55 text-ai-foreground border-ai/20",
  neutral: "bg-muted/70 text-text-secondary border-border/80",
};

const DOT_COLORS: Record<StatusBadgeVariant, string> = {
  default: "bg-text-muted",
  error: "bg-error",
  warning: "bg-warning",
  success: "bg-success",
  info: "bg-info",
  ai: "bg-ai",
  neutral: "bg-text-secondary",
};

const SIZE_CLASSES: Record<StatusBadgeSize, string> = {
  sm: "h-5 px-1.5 gap-1.5 text-[11px] leading-none",
  md: "h-6 px-2 gap-1.5 text-xs leading-none",
};

function getHttpStatusVariant(status: string): StatusBadgeVariant {
  const code = Number(status);
  if (!Number.isFinite(code)) return "neutral";
  if (code >= 500) return "error";
  if (code >= 400) return "warning";
  if (code >= 200 && code < 300) return "success";
  return "neutral";
}

export function getStatusBadgeVariant(
  kind: StatusBadgeKind,
  status: string,
  level?: string,
): StatusBadgeVariant {
  switch (kind) {
    case "incident":
      return INCIDENT_STATUS_VARIANTS[status] ?? "neutral";
    case "issue":
      if (status === "resolved") return "success";
      if (status === "ignored") return "neutral";
      if (status === "unresolved") return level === "fatal" ? "error" : "warning";
      return "neutral";
    case "severity":
      return SEVERITY_VARIANTS[status] ?? "neutral";
    case "level":
      return LEVEL_VARIANTS[status] ?? "neutral";
    case "investigation":
      return INVESTIGATION_STATUS_VARIANTS[status] ?? "neutral";
    case "confidence":
      return CONFIDENCE_VARIANTS[status] ?? "neutral";
    case "priority":
      return PRIORITY_VARIANTS[status] ?? "neutral";
    case "collection":
      return COLLECTION_STATUS_VARIANTS[status] ?? "neutral";
    case "knowledge":
      return KNOWLEDGE_STATUS_VARIANTS[status] ?? "neutral";
    case "http":
      return getHttpStatusVariant(status);
    case "tag":
      return "neutral";
  }
}

function formatStatusText(value: string): string {
  const normalized = value.replaceAll("_", " ").trim();
  if (!normalized) return "";
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

export interface StatusBadgeProps extends Omit<React.HTMLAttributes<HTMLSpanElement>, "children"> {
  kind: StatusBadgeKind;
  status: string;
  level?: string;
  label?: string;
  srLabel?: string;
  size?: StatusBadgeSize;
  showDot?: boolean;
  variant?: StatusBadgeVariant;
}

export function StatusBadge({
  kind,
  status,
  level,
  label,
  srLabel,
  size = "sm",
  showDot = true,
  variant,
  className,
  ...props
}: StatusBadgeProps) {
  const resolvedVariant = variant ?? getStatusBadgeVariant(kind, status, level);
  const displayLabel = formatStatusText(label ?? status);
  const resolvedSrLabel = srLabel ?? DEFAULT_SR_LABELS[kind];

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-md border font-sans font-medium normal-case tracking-normal whitespace-nowrap shrink-0 select-none",
        SIZE_CLASSES[size],
        VARIANT_CLASSES[resolvedVariant],
        className,
      )}
      {...props}
    >
      {showDot && (
        <span className={cn("h-1.5 w-1.5 rounded-full shrink-0", DOT_COLORS[resolvedVariant])} />
      )}
      <span>
        {resolvedSrLabel ? <span className="sr-only">{resolvedSrLabel}: </span> : null}
        {displayLabel}
      </span>
    </span>
  );
}
