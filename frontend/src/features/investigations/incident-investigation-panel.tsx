"use client";

import { ChevronDown, Loader2, Sparkles } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status-badge";
import type { IncidentInvestigationDetail } from "@/features/investigations/api";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function formatActionType(actionType: string): string {
  return actionType.replace(/_/g, " ");
}

function formatRelevance(score: string | number | null): string | null {
  if (score === null || score === undefined) return null;
  const num = typeof score === "number" ? score : Number(score);
  if (Number.isNaN(num)) return null;
  return `${Math.round(num * 100)}% match`;
}

export function InvestigateWithAiButton({
  isActive,
  isStarting,
  hasExisting,
  onClick,
}: {
  isActive: boolean;
  isStarting: boolean;
  hasExisting: boolean;
  onClick: () => void;
}) {
  const busy = isActive || isStarting;
  return (
    <Button
      type="button"
      size="sm"
      variant="outline"
      disabled={busy}
      onClick={onClick}
      className="gap-1.5"
    >
      {busy ? (
        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
      ) : (
        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
      )}
      <span>
        {isStarting
          ? "Starting…"
          : isActive
            ? "Investigating…"
            : hasExisting
              ? "Re-investigate with AI"
              : "Investigate with AI"}
      </span>
    </Button>
  );
}

export function IncidentInvestigationPanel({
  investigation,
  isLoading,
  isError,
  onRetryLoad,
}: {
  investigation: IncidentInvestigationDetail | null | undefined;
  isLoading: boolean;
  isError: boolean;
  onRetryLoad: () => void;
}) {
  return (
    <section
      aria-labelledby="ai-investigation-heading"
      className="rounded-xl border bg-card shadow-level-1"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <Sparkles className="h-4 w-4 text-ai" aria-hidden="true" />
          <h2 id="ai-investigation-heading" className="text-title-md">
            AI Investigation
          </h2>
          {investigation && <StatusBadge kind="investigation" status={investigation.status} />}
          {investigation?.confidenceLabel && (
            <StatusBadge
              kind="confidence"
              status={investigation.confidenceLabel}
              label={`${investigation.confidenceLabel} confidence`}
              showDot={false}
            />
          )}
        </div>
        {investigation?.completedAt && (
          <span className="text-label-sm tabular-nums text-text-secondary">
            {investigation.modelName ? `${investigation.modelName} · ` : ""}
            {dateFormat.format(new Date(investigation.completedAt))}
          </span>
        )}
      </div>

      {isLoading ? (
        <p role="status" className="px-5 py-4 text-body-sm text-text-secondary">
          Loading latest investigation…
        </p>
      ) : isError ? (
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
          <p role="alert" className="text-body-sm text-text-secondary">
            Couldn&apos;t load investigation results.
          </p>
          <Button type="button" variant="outline" size="sm" onClick={onRetryLoad}>
            Try again
          </Button>
        </div>
      ) : !investigation ? (
        <p className="px-5 py-4 text-body-sm text-text-secondary">
          No AI investigation yet. Click &ldquo;Investigate with AI&rdquo; to gather evidence and
          analyze this incident.
        </p>
      ) : investigation.status === "pending" || investigation.status === "running" ? (
        <div role="status" className="flex items-center gap-2.5 px-5 py-4 text-body-sm">
          <Loader2 className="h-4 w-4 shrink-0 animate-spin text-ai" aria-hidden="true" />
          <span className="text-text-secondary">
            {investigation.status === "pending"
              ? "Queued for AI investigation…"
              : "Gathering live evidence, matching runbooks, and analyzing root cause…"}
          </span>
        </div>
      ) : investigation.status === "failed" ? (
        <div role="alert" className="px-5 py-4 text-body-sm text-error">
          {investigation.errorMessage || "Investigation failed."}
        </div>
      ) : (
        <div className="divide-y divide-border">
          <div className="grid gap-4 px-5 py-4 md:grid-cols-2">
            <div>
              <h3 className="text-label-sm uppercase tracking-wider text-text-secondary">
                Summary
              </h3>
              <p className="mt-1 whitespace-pre-wrap break-words text-body-sm text-foreground">
                {investigation.summary || "No summary provided."}
              </p>
            </div>
            <div>
              <h3 className="text-label-sm uppercase tracking-wider text-text-secondary">
                Likely cause
              </h3>
              <p className="mt-1 whitespace-pre-wrap break-words text-body-sm text-foreground">
                {investigation.likelyCause || "Insufficient evidence to determine root cause."}
              </p>
            </div>
          </div>

          {investigation.recommendations.length > 0 && (
            <div className="px-5 py-4">
              <h3 className="text-label-sm uppercase tracking-wider text-text-secondary">
                Recommendations ({investigation.recommendations.length})
              </h3>
              <ul className="mt-2.5 space-y-2">
                {investigation.recommendations.map((rec) => (
                  <li key={rec.id} className="rounded-lg border bg-canvas px-3.5 py-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <StatusBadge
                        kind="priority"
                        status={rec.priority ?? "medium"}
                        showDot={false}
                      />
                      <span className="font-mono text-label-sm uppercase text-text-secondary">
                        {formatActionType(rec.actionType)}
                      </span>
                    </div>
                    <p className="mt-1.5 text-body-sm font-medium text-foreground">
                      {rec.description}
                    </p>
                    {rec.rationale && (
                      <p className="mt-0.5 text-label-md text-text-secondary">{rec.rationale}</p>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {investigation.evidence.length > 0 && (
            <details className="group px-5 py-3">
              <summary className="flex cursor-pointer list-none items-center justify-between text-label-md font-medium text-text-secondary hover:text-foreground">
                <span>
                  Evidence ({investigation.evidence.length} source
                  {investigation.evidence.length === 1 ? "" : "s"})
                </span>
                <ChevronDown
                  className="h-4 w-4 transition-transform group-open:rotate-180"
                  aria-hidden="true"
                />
              </summary>
              <ul className="mt-3 space-y-2 pb-1">
                {investigation.evidence.map((ev) => {
                  const docTitle =
                    typeof ev.metadata?.documentTitle === "string"
                      ? ev.metadata.documentTitle
                      : null;
                  const matchLabel = formatRelevance(ev.relevanceScore);
                  return (
                    <li key={ev.id} className="rounded-lg border bg-canvas px-3 py-2 text-label-md">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1.5">
                          <span className="font-mono text-label-sm uppercase text-foreground">
                            {ev.sourceType}
                          </span>
                          {docTitle && (
                            <span className="text-label-sm text-text-secondary">· {docTitle}</span>
                          )}
                        </div>
                        <div className="flex items-center gap-1.5">
                          {ev.citedByLlm && (
                            <Badge variant="ai" showDot={false}>
                              cited
                            </Badge>
                          )}
                          {matchLabel && (
                            <span className="text-label-sm tabular-nums text-text-secondary">
                              {matchLabel}
                            </span>
                          )}
                          {ev.collectionStatus !== "collected" && (
                            <StatusBadge
                              kind="collection"
                              status={ev.collectionStatus}
                              showDot={false}
                            />
                          )}
                        </div>
                      </div>
                      {ev.evidenceSummary && (
                        <p className="mt-1 line-clamp-2 whitespace-pre-wrap break-words text-label-sm text-text-secondary">
                          {ev.evidenceSummary}
                        </p>
                      )}
                    </li>
                  );
                })}
              </ul>
            </details>
          )}
        </div>
      )}
    </section>
  );
}
