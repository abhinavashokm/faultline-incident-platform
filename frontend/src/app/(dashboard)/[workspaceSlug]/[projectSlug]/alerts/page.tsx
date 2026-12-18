"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bell, Plus, Radio, SlidersHorizontal } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useToast } from "@/components/ui/use-toast";
import { useProjectBySlug } from "@/features/projects/hooks";
import {
  listAlerts,
  listNotificationDeliveries,
  retryNotificationDelivery,
} from "@/features/alerts/api/alertRulesApi";
import { AlertsList } from "@/features/alerts/components/alerts-list";
import { NotificationDelivery } from "@/features/alerts/types";

export default function AlertsPage() {
  const params = useParams();
  const workspaceSlug = (params?.workspaceSlug as string) || "";
  const projectSlug = (params?.projectSlug as string) || "";
  const channelsHref = `/${workspaceSlug}/${projectSlug}/alerts/channels`;
  const rulesHref = `/${workspaceSlug}/${projectSlug}/alerts/rules`;

  const { project, isLoading: isProjectLoading } = useProjectBySlug(projectSlug);
  const projectId = project?.id;
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [retryingDeliveryId, setRetryingDeliveryId] = useState<string | null>(null);

  const {
    data: alerts = [],
    isLoading: isAlertsLoading,
    isError,
    error,
    refetch,
  } = useQuery({
    queryKey: ["alerts", projectId, workspaceSlug],
    queryFn: () => listAlerts(projectId!),
    enabled: Boolean(projectId),
  });

  const { data: deliveries = [] } = useQuery({
    queryKey: ["notification-deliveries", projectId],
    queryFn: () => listNotificationDeliveries(projectId!, { limit: 100 }),
    enabled: Boolean(projectId),
  });

  const deliveriesByAlertId = useMemo(() => {
    const grouped: Record<string, NotificationDelivery[]> = {};
    for (const delivery of deliveries) {
      if (!grouped[delivery.alertId]) {
        grouped[delivery.alertId] = [];
      }
      grouped[delivery.alertId].push(delivery);
    }
    return grouped;
  }, [deliveries]);

  const retryMutation = useMutation({
    mutationFn: (deliveryId: string) => retryNotificationDelivery(projectId!, deliveryId),
    onMutate: (deliveryId) => {
      setRetryingDeliveryId(deliveryId);
    },
    onSuccess: () => {
      toast({ title: "Notification queued for retry", variant: "success" });
      void queryClient.invalidateQueries({ queryKey: ["notification-deliveries", projectId] });
    },
    onError: (err) => {
      toast({
        title: "Failed to retry notification",
        description: err instanceof Error ? err.message : "An unexpected error occurred",
        variant: "destructive",
      });
    },
    onSettled: () => {
      setRetryingDeliveryId(null);
    },
  });

  const isLoading = isProjectLoading || (Boolean(projectId) && isAlertsLoading);
  const loadError = isError
    ? error instanceof Error
      ? error.message
      : "Failed to load alerts"
    : null;

  return (
    <div className="flex-1 space-y-6 p-6">
      {/* Page Header */}
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between border-b pb-5">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Alerts</h1>
          <p className="text-sm text-muted-foreground mt-1">
            View fired alerts and manage notification destinations for{" "}
            {projectSlug || "your project"}.
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-2 sm:justify-start">
          <Button variant="outline" className="gap-2" asChild>
            <Link href={channelsHref}>
              <Radio className="h-4 w-4" />
              Notification channels
            </Link>
          </Button>
          <Button variant="outline" className="gap-2" asChild>
            <Link href={rulesHref}>
              <SlidersHorizontal className="h-4 w-4" />
              Alert rules
            </Link>
          </Button>
        </div>
      </div>

      {/* Main Content Area */}
      {isLoading ? (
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
        <div className="flex min-h-[360px] flex-col items-center justify-center rounded-xl border border-dashed border-error/40 p-8 text-center bg-error-container/10">
          <div className="flex h-14 w-14 items-center justify-center rounded-full bg-error/10 text-error mb-4">
            <AlertTriangle className="h-7 w-7" />
          </div>
          <h2 className="text-lg font-semibold text-foreground mb-1">Failed to load alerts</h2>
          <p className="text-sm text-muted-foreground max-w-md mb-6">{loadError}</p>
          <Button variant="outline" onClick={() => refetch()}>
            Retry
          </Button>
        </div>
      ) : alerts.length === 0 ? (
        <div className="flex min-h-[420px] flex-col items-center justify-center rounded-lg border border-dashed p-8 text-center animate-in fade-in-50">
          <div className="flex h-16 w-16 items-center justify-center rounded-full bg-primary/10 text-primary mb-4">
            <Bell className="h-8 w-8" />
          </div>
          <h2 className="text-lg font-semibold text-foreground mb-1">
            No alerts yet. Create a rule to get notified.
          </h2>
          <p className="text-sm text-muted-foreground max-w-md mb-6">
            Set up automated alert rules to trigger when issues, spikes, or error regressions occur
            in real time.
          </p>
          <Button asChild className="gap-2">
            <Link href={`${rulesHref}/new`}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Create alert rule
            </Link>
          </Button>
        </div>
      ) : (
        <AlertsList
          alerts={alerts}
          workspaceSlug={workspaceSlug}
          projectSlug={projectSlug}
          deliveriesByAlertId={deliveriesByAlertId}
          retryingDeliveryId={retryingDeliveryId}
          onRetryDelivery={(deliveryId) => retryMutation.mutate(deliveryId)}
        />
      )}
    </div>
  );
}
