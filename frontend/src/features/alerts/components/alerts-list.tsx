"use client";

import React from "react";
import Link from "next/link";
import { Bell, Clock, ExternalLink } from "lucide-react";
import { StatusBadge } from "@/components/ui/status-badge";
import { Alert } from "../types";

interface AlertsListProps {
  alerts: Alert[];
  workspaceSlug: string;
  projectSlug: string;
}

const ALERT_STATUS_STYLES: Record<string, string> = {
  firing: "bg-error-container/55 text-error border-error/25",
  triggered: "bg-error-container/55 text-error border-error/25",
  acknowledged: "bg-warning-container/60 text-warning-foreground border-warning/25",
  resolved: "bg-success-container/55 text-success-foreground border-success/20",
  recovered: "bg-success-container/55 text-success-foreground border-success/20",
};

function formatTimestamp(dateStr: string): string {
  try {
    const d = new Date(dateStr);
    if (Number.isNaN(d.getTime())) return dateStr;
    return d.toLocaleString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
    });
  } catch {
    return dateStr;
  }
}

function formatStatusLabel(status: string): string {
  const normalized = status.replaceAll("_", " ").trim();
  if (!normalized) return "Unknown";
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

export function AlertsList({ alerts, workspaceSlug, projectSlug }: AlertsListProps) {
  return (
    <div className="rounded-xl border border-border bg-card shadow-sm overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-left border-collapse">
          <thead>
            <tr className="border-b border-border bg-muted/40 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
              <th className="py-3.5 px-4">Alert</th>
              <th className="py-3.5 px-4">Status</th>
              <th className="py-3.5 px-4">Severity</th>
              <th className="py-3.5 px-4">Environment</th>
              <th className="py-3.5 px-4">Occurrences</th>
              <th className="py-3.5 px-4">Last Triggered</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border text-sm">
            {alerts.map((alert) => {
              const statusClass =
                ALERT_STATUS_STYLES[alert.status.toLowerCase()] ??
                "bg-muted text-muted-foreground border-border";
              const issueId = alert.details?.issueId;
              const environment = alert.details?.environment;

              return (
                <tr key={alert.id} className="hover:bg-muted/30 transition-colors">
                  {/* Title & Issue Link */}
                  <td className="py-4 px-4 font-medium text-foreground">
                    <div className="flex items-center gap-2.5">
                      <div className="w-8 h-8 rounded-lg bg-primary/10 flex items-center justify-center text-primary shrink-0">
                        <Bell className="h-4 w-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="font-semibold text-foreground truncate max-w-[320px]">
                          {alert.title}
                        </div>
                        <div className="flex items-center gap-2 text-xs text-muted-foreground">
                          <span className="font-mono">{alert.id.slice(0, 8)}...</span>
                          {issueId && (
                            <Link
                              href={`/${workspaceSlug}/${projectSlug}/issues/${issueId}`}
                              className="inline-flex items-center gap-1 text-primary hover:underline"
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

                  {/* Environment */}
                  <td className="py-4 px-4 whitespace-nowrap">
                    {environment ? (
                      <span className="inline-flex items-center px-2 py-0.5 rounded font-mono text-xs bg-muted text-foreground border border-border">
                        {environment}
                      </span>
                    ) : (
                      <span className="text-xs text-muted-foreground italic">—</span>
                    )}
                  </td>

                  {/* Occurrences */}
                  <td className="py-4 px-4 whitespace-nowrap font-mono text-xs text-foreground">
                    {alert.occurrenceCount}
                  </td>

                  {/* Last Triggered */}
                  <td className="py-4 px-4 whitespace-nowrap text-xs text-muted-foreground">
                    <div className="flex items-center gap-1.5">
                      <Clock className="h-3.5 w-3.5 text-muted-foreground/70" />
                      <span>{formatTimestamp(alert.lastTriggeredAt)}</span>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
