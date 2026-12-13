"use client";

import React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Radio, Plus, Loader2, AlertTriangle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { CreateAlertRuleForm } from "@/features/alerts/components/create-alert-rule-form";
import { listChannels } from "@/features/alerts/api/alertRulesApi";
import { useProjectBySlug } from "@/features/projects/hooks";

export default function CreateAlertRulePage() {
  const params = useParams();
  const workspaceSlug = (params?.workspaceSlug as string) || "";
  const projectSlug = (params?.projectSlug as string) || "";

  const { project, isLoading: isProjectLoading } = useProjectBySlug(projectSlug);
  const projectId = project?.id;

  const alertsListHref = `/${workspaceSlug}/${projectSlug}/alerts/rules`;
  const channelsHref = `/${workspaceSlug}/${projectSlug}/alerts/channels`;

  const {
    data: channels = [],
    isLoading: isChannelsLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["notification-channels", projectId],
    queryFn: () => listChannels(projectId!),
    enabled: Boolean(projectId),
  });

  const isLoading = isProjectLoading || (Boolean(projectId) && isChannelsLoading);
  const loadError = isError
    ? error instanceof Error
      ? error.message
      : "Failed to load notification channels"
    : null;

  return (
    <div className="space-y-6">
      <div>
        <Link
          href={alertsListHref}
          className="inline-flex items-center gap-1.5 text-sm font-medium text-text-secondary transition-colors hover:text-text-primary"
        >
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          <span>Back to Alert Rules</span>
        </Link>
      </div>

      <div className="mx-auto w-full max-w-4xl space-y-6">
        <header className="space-y-1">
          <h1 className="text-3xl font-semibold tracking-tight text-foreground">
            Create alert rule
          </h1>
          <p className="text-sm text-muted-foreground">
            Define triggers and dispatch destinations to notify your team when issues occur.
          </p>
        </header>

        {isLoading ? (
          <div
            role="status"
            className="flex flex-col items-center justify-center rounded-lg border border-border bg-card px-6 py-14 text-center shadow-level-1"
          >
            <Loader2 className="mb-3 h-6 w-6 animate-spin text-primary" aria-hidden="true" />
            <p className="text-sm text-muted-foreground">Loading notification channels…</p>
          </div>
        ) : loadError ? (
          <div
            role="alert"
            className="flex flex-col items-center justify-center rounded-lg border border-error/30 bg-error-container/30 px-6 py-12 text-center"
          >
            <span className="mb-3 grid h-10 w-10 place-items-center rounded-lg bg-error/10 text-error">
              <AlertTriangle className="h-5 w-5" aria-hidden="true" />
            </span>
            <h2 className="text-headline-sm font-semibold text-foreground">
              Failed to load channels
            </h2>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">{loadError}</p>
            <Button variant="outline" size="sm" className="mt-4" onClick={() => refetch()}>
              Try again
            </Button>
          </div>
        ) : channels.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-lg border border-border bg-card px-6 py-14 text-center shadow-level-1">
            <span className="mb-3 grid h-10 w-10 place-items-center rounded-lg bg-primary-tint text-primary">
              <Radio className="h-5 w-5" aria-hidden="true" />
            </span>
            <h2 className="text-headline-sm font-semibold text-foreground">
              Add a notification channel first
            </h2>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">
              Alert rules require at least one active notification channel to dispatch alerts.
              Configure an email or integration destination before creating rules.
            </p>
            <Button size="sm" className="mt-5 gap-1.5" asChild>
              <Link href={channelsHref}>
                <Plus className="h-4 w-4" aria-hidden="true" />
                Configure notification channels
              </Link>
            </Button>
          </div>
        ) : (
          <CreateAlertRuleForm projectId={projectId!} channels={channels} />
        )}
      </div>
    </div>
  );
}
