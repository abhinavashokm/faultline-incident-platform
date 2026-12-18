"use client";

import React, { useState } from "react";
import Link from "next/link";
import {
  Bell,
  ChevronDown,
  ChevronRight,
  Clock,
  ExternalLink,
  RotateCw,
  Send,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import { formatDateTime } from "@/lib/format-date";
import { Alert, NotificationDelivery } from "../types";

interface AlertsListProps {
  alerts: Alert[];
  workspaceSlug: string;
  projectSlug: string;
  deliveriesByAlertId?: Record<string, NotificationDelivery[]>;
  retryingDeliveryId?: string | null;
  onRetryDelivery?: (deliveryId: string) => void;
}

const ALERT_STATUS_STYLES: Record<string, string> = {
  firing: "bg-error-container/55 text-error border-error/25",
  triggered: "bg-error-container/55 text-error border-error/25",
  acknowledged: "bg-warning-container/60 text-warning-foreground border-warning/25",
  resolved: "bg-success-container/55 text-success-foreground border-success/20",
  recovered: "bg-success-container/55 text-success-foreground border-success/20",
};

const DELIVERY_STATUS_STYLES: Record<string, string> = {
  delivered: "bg-success-container/55 text-success-foreground border-success/20",
  pending: "bg-warning-container/60 text-warning-foreground border-warning/25",
  partial: "bg-warning-container/60 text-warning-foreground border-warning/25",
  failed: "bg-error-container/55 text-error border-error/25",
};

function formatTimestamp(dateStr: string): string {
  return formatDateTime(dateStr);
}

function formatStatusLabel(status: string): string {
  const normalized = status.replaceAll("_", " ").trim();
  if (!normalized) return "Unknown";
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function summarizeDeliveries(deliveries: NotificationDelivery[]): {
  label: string;
  styleKey: string;
} {
  const total = deliveries.length;
  if (total === 0) {
    return { label: "—", styleKey: "" };
  }

  let deliveredCount = 0;
  let failedCount = 0;
  let pendingCount = 0;

  for (const delivery of deliveries) {
    const status = delivery.status.toLowerCase();
    if (status === "delivered") deliveredCount += 1;
    else if (status === "failed") failedCount += 1;
    else pendingCount += 1;
  }

  if (deliveredCount === total) {
    return { label: "Delivered", styleKey: "delivered" };
  }
  if (failedCount === total) {
    return { label: "Failed", styleKey: "failed" };
  }
  if (failedCount > 0) {
    return { label: `${failedCount}/${total} failed`, styleKey: "failed" };
  }
  if (pendingCount > 0) {
    return {
      label: deliveredCount > 0 ? `${deliveredCount}/${total} delivered` : "Pending",
      styleKey: deliveredCount > 0 ? "partial" : "pending",
    };
  }
  return { label: "Unknown", styleKey: "" };
}

export function AlertsList({
  alerts,
  workspaceSlug,
  projectSlug,
  deliveriesByAlertId = {},
  retryingDeliveryId = null,
  onRetryDelivery,
}: AlertsListProps) {
  const [expandedAlertIds, setExpandedAlertIds] = useState<Set<string>>(() => new Set());

  const toggleExpanded = (alertId: string) => {
    setExpandedAlertIds((prev) => {
      const next = new Set(prev);
      if (next.has(alertId)) {
        next.delete(alertId);
      } else {
        next.add(alertId);
      }
      return next;
    });
  };

  return (
    <div className="rounded-xl border border-border bg-card shadow-sm overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-border bg-muted/40 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              <th className="py-3.5 px-4">Alert</th>
              <th className="py-3.5 px-4">Status</th>
              <th className="py-3.5 px-4">Severity</th>
              <th className="py-3.5 px-4">Last Triggered</th>
              <th className="py-3.5 px-4">Deliveries</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border text-sm">
            {alerts.map((alert) => {
              const statusClass =
                ALERT_STATUS_STYLES[alert.status.toLowerCase()] ??
                "bg-muted text-muted-foreground border-border";
              const issueId = alert.details?.issueId;
              const environment = alert.details?.environment;
              const alertDeliveries = deliveriesByAlertId[alert.id] ?? [];
              const hasDeliveries = alertDeliveries.length > 0;
              const isExpanded = hasDeliveries && expandedAlertIds.has(alert.id);
              const deliverySummary = summarizeDeliveries(alertDeliveries);
              const deliveryStatusClass =
                DELIVERY_STATUS_STYLES[deliverySummary.styleKey] ??
                "bg-muted text-muted-foreground border-border";

              return (
                <React.Fragment key={alert.id}>
                  <tr
                    className={`hover:bg-muted/30 transition-colors ${
                      hasDeliveries ? "cursor-pointer" : ""
                    }`}
                    onClick={hasDeliveries ? () => toggleExpanded(alert.id) : undefined}
                  >
                    {/* Title, Environment & Issue Link */}
                    <td className="py-4 px-4 font-medium text-foreground">
                      <div className="flex items-center gap-2.5">
                        <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary shrink-0">
                          <Bell className="h-4 w-4" />
                        </div>
                        <div className="min-w-0">
                          <div className="font-semibold text-foreground truncate max-w-[320px]">
                            {alert.title}
                          </div>
                          <div className="flex items-center gap-2 text-xs text-muted-foreground mt-0.5">
                            {environment && (
                              <span className="inline-flex items-center px-1.5 py-0.5 rounded font-mono text-[11px] bg-muted text-foreground border border-border">
                                {environment}
                              </span>
                            )}
                            {issueId && (
                              <Link
                                href={`/${workspaceSlug}/${projectSlug}/issues/${issueId}`}
                                className="inline-flex items-center gap-1 text-primary hover:underline"
                                onClick={(e) => e.stopPropagation()}
                              >
                                <span>View issue</span>
                                <ExternalLink className="h-3 w-3" />
                              </Link>
                            )}
                          </div>
                        </div>
                      </div>
                    </td>

                    {/* Status */}
                    <td className="py-4 px-4 whitespace-nowrap">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium border ${statusClass}`}
                      >
                        {formatStatusLabel(alert.status)}
                      </span>
                    </td>

                    {/* Severity */}
                    <td className="py-4 px-4 whitespace-nowrap">
                      <StatusBadge kind="severity" status={alert.severity} />
                    </td>

                    {/* Last Triggered + Occurrences */}
                    <td className="py-4 px-4 whitespace-nowrap text-xs text-muted-foreground">
                      <div className="flex items-center gap-1.5">
                        <Clock className="h-3.5 w-3.5 text-muted-foreground/70" />
                        <span>{formatTimestamp(alert.lastTriggeredAt)}</span>
                        <span className="text-muted-foreground/60">·</span>
                        <span className="font-mono text-foreground">{alert.occurrenceCount}×</span>
                      </div>
                    </td>

                    {/* Deliveries (Channels + Status + Expand Toggle) */}
                    <td className="py-4 px-4 whitespace-nowrap">
                      {hasDeliveries ? (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            toggleExpanded(alert.id);
                          }}
                          className="inline-flex items-center gap-2 group"
                          aria-expanded={isExpanded}
                          aria-label="Toggle notification deliveries"
                        >
                          <span
                            className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium border ${deliveryStatusClass}`}
                          >
                            {deliverySummary.label}
                          </span>
                          <span className="text-xs text-muted-foreground font-mono">
                            {alertDeliveries.length} ch
                          </span>
                          {isExpanded ? (
                            <ChevronDown className="h-4 w-4 text-muted-foreground group-hover:text-foreground" />
                          ) : (
                            <ChevronRight className="h-4 w-4 text-muted-foreground group-hover:text-foreground" />
                          )}
                        </button>
                      ) : (
                        <span className="text-xs text-muted-foreground italic">—</span>
                      )}
                    </td>
                  </tr>

                  {isExpanded && (
                    <tr className="bg-muted/20">
                      <td colSpan={5} className="px-6 py-3">
                        <div className="space-y-2">
                          <div className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
                            Notification Deliveries
                          </div>
                          <div className="divide-y divide-border rounded-lg border border-border bg-card">
                            {alertDeliveries.map((delivery) => {
                              const dStatusKey = delivery.status.toLowerCase();
                              const dStatusClass =
                                DELIVERY_STATUS_STYLES[dStatusKey] ??
                                "bg-muted text-muted-foreground border-border";
                              const canRetry =
                                Boolean(onRetryDelivery) &&
                                (dStatusKey === "failed" || dStatusKey === "pending");
                              const isRetrying = retryingDeliveryId === delivery.id;

                              return (
                                <div
                                  key={delivery.id}
                                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-2.5 text-xs"
                                >
                                  <div className="flex flex-wrap items-center gap-3 min-w-0">
                                    <div className="flex items-center gap-2 font-medium text-foreground">
                                      <Send className="h-3.5 w-3.5 text-muted-foreground shrink-0" />
                                      <span>
                                        {delivery.channelName ??
                                          `Channel ${delivery.channelId.slice(0, 8)}...`}
                                      </span>
                                      {delivery.channelType && (
                                        <span className="rounded bg-muted px-1.5 py-0.5 font-mono text-[10px] uppercase text-muted-foreground">
                                          {delivery.channelType}
                                        </span>
                                      )}
                                    </div>

                                    <span
                                      className={`inline-flex items-center px-2 py-0.5 rounded-full font-medium border ${dStatusClass}`}
                                    >
                                      {formatStatusLabel(delivery.status)}
                                    </span>

                                    <span className="font-mono text-muted-foreground">
                                      {delivery.attemptCount}{" "}
                                      {delivery.attemptCount === 1 ? "attempt" : "attempts"}
                                    </span>

                                    {delivery.lastError && (
                                      <span
                                        className="truncate max-w-[360px] text-error"
                                        title={delivery.lastError}
                                      >
                                        {delivery.lastError}
                                      </span>
                                    )}
                                  </div>

                                  {canRetry && (
                                    <Button
                                      type="button"
                                      variant="outline"
                                      size="sm"
                                      className="h-7 gap-1.5 px-2.5 text-xs"
                                      disabled={isRetrying}
                                      onClick={(e) => {
                                        e.stopPropagation();
                                        onRetryDelivery?.(delivery.id);
                                      }}
                                    >
                                      <RotateCw
                                        className={`h-3 w-3 ${isRetrying ? "animate-spin" : ""}`}
                                      />
                                      {isRetrying ? "Retrying..." : "Retry"}
                                    </Button>
                                  )}
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
