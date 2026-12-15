"use client";

import React from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ChevronRight, Plus, Bell, AlertTriangle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/use-toast";
import { useProjectBySlug } from "@/features/projects/hooks";
import { AlertRulesList } from "@/features/alerts/components/alert-rules-list";
import {
  listAlertRules,
  deleteAlertRule,
  toggleAlertRule,
} from "@/features/alerts/api/alertRulesApi";

export default function AlertRulesPage() {
  const params = useParams();
  const { toast } = useToast();
  const queryClient = useQueryClient();

  const workspaceSlug = (params?.workspaceSlug as string) || "";
  const projectSlug = (params?.projectSlug as string) || "";

  const { project, isLoading: isProjectLoading } = useProjectBySlug(projectSlug);
  const projectId = project?.id;

  const alertsHref = `/${workspaceSlug}/${projectSlug}/alerts`;
  const createRuleHref = `/${workspaceSlug}/${projectSlug}/alerts/rules/new`;

  // Fetch alert rules with React Query
  const {
    data,
    fetchNextPage,
    hasNextPage,
    isFetchingNextPage,
    isFetchNextPageError,
    isLoading: isRulesLoading,
    isError,
    error,
    refetch,
  } = useInfiniteQuery({
    queryKey: ["alert-rules", projectId, workspaceSlug],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => listAlertRules(projectId!, pageParam),
    getNextPageParam: (page) => page.meta.next_cursor ?? undefined,
    enabled: Boolean(projectId),
  });

  const rules = data?.pages.flatMap((page) => page.items) ?? [];
  const isLoading = isProjectLoading || (Boolean(projectId) && isRulesLoading);
  const loadError =
    isError && !data
      ? error instanceof Error
        ? error.message
        : "Failed to load alert rules"
      : null;

  // Delete mutation
  const deleteMutation = useMutation({
    mutationFn: (id: string) => {
      if (!projectId) throw new Error("Project ID is missing");
      return deleteAlertRule(projectId, id);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["alert-rules", projectId] });
      toast({
        title: "Rule deleted",
        description: "The alert rule has been removed successfully.",
        variant: "default",
      });
    },
    onError: (err: unknown) => {
      const message = err instanceof Error ? err.message : "Failed to delete alert rule";
      toast({
        title: "Delete failed",
        description: message,
        variant: "destructive",
      });
    },
  });

  // Toggle mutation
  const toggleMutation = useMutation({
    mutationFn: ({ id, enabled }: { id: string; enabled: boolean }) => {
      if (!projectId) throw new Error("Project ID is missing");
      return toggleAlertRule(projectId, id, enabled);
    },
    onSuccess: (updated) => {
      queryClient.invalidateQueries({ queryKey: ["alert-rules", projectId] });
      toast({
        title: updated.enabled ? "Rule activated" : "Rule disabled",
        description: `Rule "${updated.name}" is now ${updated.enabled ? "active" : "disabled"}.`,
        variant: "default",
      });
    },
    onError: (err: unknown) => {
      const message = err instanceof Error ? err.message : "Failed to update alert rule";
      toast({
        title: "Update failed",
        description: message,
        variant: "destructive",
      });
    },
  });

  const handleDeleteRule = async (id: string) => {
    await deleteMutation.mutateAsync(id);
  };

  const handleToggleRule = async (id: string) => {
    const rule = rules.find((r) => r.id === id);
    if (!rule) return;
    await toggleMutation.mutateAsync({ id, enabled: !rule.enabled });
  };

  return (
    <div className="flex-1 space-y-6 p-6 max-w-7xl mx-auto">
      {/* Breadcrumb & Header matching Notification Channels page */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between border-b pb-5">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
            <Link href={alertsHref} className="hover:text-foreground transition-colors">
              Alerts
            </Link>
            <ChevronRight className="h-3 w-3" />
            <span className="text-primary font-semibold">Alert Rules</span>
          </div>
          <h1 className="text-2xl font-bold tracking-tight text-foreground">Alert Rules</h1>
          <p className="text-sm text-muted-foreground max-w-2xl">
            Configure automated rules to detect and dispatch notifications when error conditions
            occur in {projectSlug || "your project"}.
          </p>
        </div>
        <div className="flex items-center gap-3 flex-shrink-0">
          <Button asChild className="gap-2">
            <Link href={createRuleHref}>
              <Plus className="h-4 w-4" />
              Create rule
            </Link>
          </Button>
        </div>
      </div>

      {/* Main Content Area */}
      {isLoading ? (
        /* Loading Skeleton matching table style */
        <div className="rounded-xl border border-border bg-card p-6 shadow-sm space-y-4">
          <div className="flex items-center justify-between pb-2 border-b border-border">
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-4 w-20" />
          </div>
          <div className="space-y-3">
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-12 w-full rounded-lg" />
          </div>
        </div>
      ) : loadError ? (
        /* Error State */
        <div className="flex min-h-[360px] flex-col items-center justify-center rounded-xl border border-dashed border-error/40 p-8 text-center bg-error-container/10">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-error/10 text-error mb-4">
            <AlertTriangle className="h-7 w-7" />
          </div>
          <h2 className="text-lg font-semibold text-foreground mb-1">Failed to load alert rules</h2>
          <p className="text-sm text-muted-foreground max-w-md mb-6">{loadError}</p>
          <Button variant="outline" onClick={() => refetch()}>
            Retry
          </Button>
        </div>
      ) : rules.length === 0 ? (
        /* Empty State */
        <div className="flex min-h-[380px] flex-col items-center justify-center rounded-xl border border-dashed p-8 text-center bg-card/40">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary/10 text-primary mb-4">
            <Bell className="h-8 w-8" />
          </div>
          <h2 className="text-lg font-semibold text-foreground mb-1">No alert rules yet</h2>
          <p className="text-sm text-muted-foreground max-w-md mb-6">
            Get notified when new issues and exceptions occur in your codebase by configuring your
            first rule.
          </p>
          <Button asChild className="gap-2">
            <Link href={createRuleHref}>
              <Plus className="h-4 w-4" />
              Create rule
            </Link>
          </Button>
        </div>
      ) : (
        /* Populated Rules List */
        <>
          <AlertRulesList
            rules={rules}
            onDeleteRule={handleDeleteRule}
            onToggleRule={handleToggleRule}
          />
          {hasNextPage && (
            <Button
              variant="outline"
              disabled={isFetchingNextPage}
              onClick={() => void fetchNextPage()}
            >
              {isFetchingNextPage
                ? "Loading rules…"
                : isFetchNextPageError
                  ? "Retry loading more rules"
                  : "Load more rules"}
            </Button>
          )}
        </>
      )}
    </div>
  );
}
