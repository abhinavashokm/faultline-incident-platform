import { Badge, type BadgeProps } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export type StatusBadgeKind =
  | "incident"
  | "issue"
  | "severity"
  | "level"
  | "investigation"
  | "confidence"
  | "priority"
  | "collection";
export type StatusBadgeSize = "sm" | "md";

type BadgeVariant = NonNullable<BadgeProps["variant"]>;

const INCIDENT_STATUS_VARIANTS: Record<string, BadgeVariant> = {
  open: "warning",
  investigating: "info",
  mitigated: "ai",
  resolved: "success",
};

const SEVERITY_VARIANTS: Record<string, BadgeVariant> = {
  critical: "error",
  high: "warning",
  warning: "warning",
  info: "info",
  medium: "neutral",
  low: "neutral",
};

const LEVEL_VARIANTS: Record<string, BadgeVariant> = {
  fatal: "error",
  error: "error",
  warning: "warning",
  info: "info",
};

const INVESTIGATION_STATUS_VARIANTS: Record<string, BadgeVariant> = {
  completed: "success",
  inconclusive: "warning",
  failed: "error",
  running: "ai",
  pending: "ai",
};

const CONFIDENCE_VARIANTS: Record<string, BadgeVariant> = {
  high: "success",
  medium: "warning",
  low: "neutral",
};

const PRIORITY_VARIANTS: Record<string, BadgeVariant> = {
  high: "error",
  medium: "warning",
  low: "neutral",
};

const COLLECTION_STATUS_VARIANTS: Record<string, BadgeVariant> = {
  collected: "success",
  unavailable: "neutral",
  empty: "neutral",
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
};

const SUBTLE_VARIANT_CLASSES: Record<BadgeVariant, string> = {
  default: "bg-canvas text-text-secondary border-border/80",
  error: "bg-error-container/55 text-error border-error/20",
  warning: "bg-warning-container/60 text-warning-foreground border-warning/25",
  success: "bg-success-container/55 text-success-foreground border-success/20",
  info: "bg-info-container/55 text-info border-info/20",
  ai: "bg-ai-container/55 text-ai-foreground border-ai/20",
  neutral: "bg-muted/70 text-text-secondary border-border/80",
};

const SIZE_CLASSES: Record<StatusBadgeSize, string> = {
  sm: "h-5 px-1.5 gap-1.5 text-[11px] leading-none",
  md: "h-6 px-2 gap-1.5 text-xs leading-none",
};

export function getStatusBadgeVariant(
  kind: StatusBadgeKind,
  status: string,
  level?: string,
): BadgeVariant {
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
  }
}

function formatStatusText(value: string): string {
  const normalized = value.replaceAll("_", " ").trim();
  if (!normalized) return "";
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

export interface StatusBadgeProps extends Omit<BadgeProps, "variant" | "children"> {
  kind: StatusBadgeKind;
  status: string;
  level?: string;
  label?: string;
  srLabel?: string;
  size?: StatusBadgeSize;
}

export function StatusBadge({
  kind,
  status,
  level,
  label,
  srLabel,
  size = "sm",
  showDot = true,
  className,
  ...props
}: StatusBadgeProps) {
  const variant = getStatusBadgeVariant(kind, status, level);
  const displayLabel = formatStatusText(label ?? status);
  const resolvedSrLabel = srLabel ?? DEFAULT_SR_LABELS[kind];

  return (
    <Badge
      variant={variant}
      showDot={showDot}
      className={cn(
        "rounded-md font-sans font-medium normal-case tracking-normal whitespace-nowrap shrink-0",
        SIZE_CLASSES[size],
        SUBTLE_VARIANT_CLASSES[variant],
        className,
      )}
      {...props}
    >
      {resolvedSrLabel ? <span className="sr-only">{resolvedSrLabel}: </span> : null}
      {displayLabel}
    </Badge>
  );
}
