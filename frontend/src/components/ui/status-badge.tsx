import { Badge, type BadgeProps } from "@/components/ui/badge";

export type StatusBadgeKind = "incident" | "issue" | "severity" | "level";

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

const DEFAULT_SR_LABELS: Record<StatusBadgeKind, string> = {
  incident: "Incident status",
  issue: "Issue status",
  severity: "Severity",
  level: "Level",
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
  }
}

export interface StatusBadgeProps extends Omit<BadgeProps, "variant" | "children"> {
  kind: StatusBadgeKind;
  status: string;
  level?: string;
  label?: string;
  srLabel?: string;
}

export function StatusBadge({
  kind,
  status,
  level,
  label,
  srLabel,
  showDot = true,
  ...props
}: StatusBadgeProps) {
  const variant = getStatusBadgeVariant(kind, status, level);
  const displayLabel = label ?? status.replaceAll("_", " ");
  const resolvedSrLabel = srLabel ?? DEFAULT_SR_LABELS[kind];

  return (
    <Badge variant={variant} showDot={showDot} {...props}>
      {resolvedSrLabel ? <span className="sr-only">{resolvedSrLabel}: </span> : null}
      {displayLabel}
    </Badge>
  );
}
