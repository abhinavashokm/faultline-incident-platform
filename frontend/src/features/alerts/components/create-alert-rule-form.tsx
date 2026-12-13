"use client";

import React, { useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import { useForm, Controller } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Check, Loader2, AlertCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { useToast } from "@/components/ui/use-toast";
import { NotificationChannelSelect } from "./notification-channel-select";
import {
  NotificationChannel,
  CreateAlertRuleFormData,
  CreateAlertRulePayload,
  createAlertRuleSchema,
} from "../types";
import { createAlertRule } from "../api/alertRulesApi";
import { ALERT_RULE_NAME_MAX_LENGTH, DEFAULT_ALERT_SEVERITY } from "../constants";

interface CreateAlertRuleFormProps {
  projectId: string;
  channels: NotificationChannel[];
}

export function CreateAlertRuleForm({ projectId, channels }: CreateAlertRuleFormProps) {
  const { workspaceSlug, projectSlug } = useParams<{
    workspaceSlug: string;
    projectSlug: string;
  }>();
  const router = useRouter();
  const queryClient = useQueryClient();
  const { toast } = useToast();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const form = useForm<CreateAlertRuleFormData>({
    resolver: zodResolver(createAlertRuleSchema),
    defaultValues: {
      name: "",
      rule_type: "new_issue",
      channel_ids: [],
      environment: "",
      severity: DEFAULT_ALERT_SEVERITY,
    },
    mode: "onChange",
  });

  const {
    register,
    handleSubmit,
    control,
    watch,
    reset,
    formState: { errors },
  } = form;

  const watchedName = watch("name");
  const watchedChannelIds = watch("channel_ids");

  const isSubmitDisabled =
    isSubmitting ||
    !watchedName ||
    watchedName.trim().length === 0 ||
    !watchedChannelIds ||
    watchedChannelIds.length === 0;

  const onSubmit = async (data: CreateAlertRuleFormData) => {
    setIsSubmitting(true);
    setSubmitError(null);

    const payload: CreateAlertRulePayload = {
      name: data.name.trim(),
      rule_type: "new_issue",
      conditions: {},
      environment:
        data.environment && data.environment.trim().length > 0
          ? data.environment.trim().toLowerCase()
          : null,
      severity: data.severity,
      channel_ids: data.channel_ids,
    };

    try {
      await createAlertRule(projectId, payload);

      toast({
        title: "Alert rule created",
        description: `Rule "${payload.name}" has been configured successfully.`,
        variant: "success",
      });

      void queryClient.invalidateQueries({ queryKey: ["alert-rules", projectId, workspaceSlug] });
      router.replace(`/${workspaceSlug}/${projectSlug}/alerts/rules`);
    } catch (err: unknown) {
      const errorMessage = err instanceof Error ? err.message : "Failed to create alert rule";
      setSubmitError(errorMessage);
      toast({
        title: "Submission failed",
        description: errorMessage,
        variant: "destructive",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit(onSubmit)} className="space-y-6">
      {submitError && (
        <div
          role="alert"
          className="flex items-center gap-2.5 rounded-lg border border-error/30 bg-error-container/50 px-4 py-3 text-sm font-medium text-error"
        >
          <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{submitError}</span>
        </div>
      )}

      {/* Section 1: Trigger */}
      <section className="rounded-lg border border-border bg-card p-5 shadow-level-1 sm:p-6">
        <div className="border-b border-border pb-4">
          <h2 className="text-headline-sm font-semibold text-text-primary">Rule trigger</h2>
          <p className="mt-1 text-body-sm text-text-secondary">
            Select the telemetry event that activates this alert rule.
          </p>
        </div>

        <div className="mt-5 space-y-1.5">
          <Label htmlFor="rule-type" className="text-label-md font-medium text-text-primary">
            Trigger event <span className="text-error">*</span>
          </Label>
          <Controller
            name="rule_type"
            control={control}
            render={({ field }) => (
              <Select value={field.value} onValueChange={field.onChange} disabled={isSubmitting}>
                <SelectTrigger id="rule-type" className="w-full text-body-sm">
                  <SelectValue placeholder="Select trigger" />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="new_issue">New issue detected</SelectItem>
                </SelectContent>
              </Select>
            )}
          />
          <p className="text-xs text-text-muted">
            Triggers immediately when a previously unseen error fingerprint or issue group occurs.
          </p>
        </div>
      </section>

      {/* Section 2: Configuration */}
      <section className="rounded-lg border border-border bg-card p-5 shadow-level-1 sm:p-6">
        <div className="border-b border-border pb-4">
          <h2 className="text-headline-sm font-semibold text-text-primary">Rule configuration</h2>
          <p className="mt-1 text-body-sm text-text-secondary">
            Define notification targets, severity, and delivery criteria.
          </p>
        </div>

        <div className="mt-5 space-y-5">
          {/* Rule Name */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <Label htmlFor="name" className="text-label-md font-medium text-text-primary">
                Rule name <span className="text-error">*</span>
              </Label>
              <span className="font-mono text-[11px] text-text-muted">
                {watchedName?.length || 0}/{ALERT_RULE_NAME_MAX_LENGTH}
              </span>
            </div>
            <Input
              id="name"
              placeholder="e.g. Production critical errors"
              maxLength={ALERT_RULE_NAME_MAX_LENGTH}
              {...register("name")}
              className={
                errors.name
                  ? "border-error text-body-sm placeholder:text-body-sm focus-visible:ring-error"
                  : "text-body-sm placeholder:text-body-sm"
              }
            />
            {errors.name ? (
              <p className="text-xs text-error">{errors.name.message}</p>
            ) : (
              <p className="text-xs text-text-muted">
                A concise, recognizable name describing what triggers this rule.
              </p>
            )}
          </div>

          {/* Notification Channels */}
          <div className="space-y-1.5">
            <div className="flex items-center justify-between gap-2">
              <Label className="text-label-md font-medium text-text-primary">
                Notification channels <span className="text-error">*</span>
              </Label>
              <span className="text-[11px] text-text-muted">At least 1 required</span>
            </div>
            <Controller
              name="channel_ids"
              control={control}
              render={({ field }) => (
                <NotificationChannelSelect
                  channels={channels}
                  value={field.value}
                  onChange={field.onChange}
                  disabled={isSubmitting}
                  hasError={!!errors.channel_ids}
                />
              )}
            />
            {errors.channel_ids ? (
              <p className="text-xs text-error">{errors.channel_ids.message}</p>
            ) : (
              <p className="text-xs text-text-muted">
                Select one or more configured channels where notifications will be delivered.
              </p>
            )}
          </div>

          {/* Environment & Severity */}
          <div className="grid grid-cols-1 gap-5 sm:grid-cols-2">
            <div className="space-y-1.5">
              <Label htmlFor="environment" className="text-label-md font-medium text-text-primary">
                Environment <span className="text-xs font-normal text-text-muted">(Optional)</span>
              </Label>
              <Input
                id="environment"
                placeholder="All environments"
                {...register("environment")}
                className={
                  errors.environment
                    ? "border-error text-body-sm placeholder:text-body-sm focus-visible:ring-error"
                    : "text-body-sm placeholder:text-body-sm"
                }
              />
              {errors.environment ? (
                <p className="text-xs text-error">{errors.environment.message}</p>
              ) : (
                <p className="text-xs text-text-muted">
                  Leave blank for all environments. Lowercase only (e.g.{" "}
                  <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">
                    production
                  </code>
                  ).
                </p>
              )}
            </div>

            <div className="space-y-1.5">
              <Label htmlFor="severity" className="text-label-md font-medium text-text-primary">
                Severity <span className="text-xs font-normal text-text-muted">(Optional)</span>
              </Label>
              <Controller
                name="severity"
                control={control}
                render={({ field }) => (
                  <Select
                    value={field.value}
                    onValueChange={field.onChange}
                    disabled={isSubmitting}
                  >
                    <SelectTrigger id="severity" className="w-full text-body-sm">
                      <SelectValue placeholder="Select severity" />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="info">
                        <span className="flex items-center gap-2">
                          <span className="h-2 w-2 shrink-0 rounded-full bg-info" />
                          <span>Info</span>
                        </span>
                      </SelectItem>
                      <SelectItem value="warning">
                        <span className="flex items-center gap-2">
                          <span className="h-2 w-2 shrink-0 rounded-full bg-warning" />
                          <span>Warning</span>
                        </span>
                      </SelectItem>
                      <SelectItem value="critical">
                        <span className="flex items-center gap-2">
                          <span className="h-2 w-2 shrink-0 rounded-full bg-error" />
                          <span>Critical</span>
                        </span>
                      </SelectItem>
                    </SelectContent>
                  </Select>
                )}
              />
              {errors.severity ? (
                <p className="text-xs text-error">{errors.severity.message}</p>
              ) : (
                <p className="text-xs text-text-muted">
                  Defaults to{" "}
                  <code className="rounded bg-muted px-1 py-0.5 font-mono text-[11px]">warning</code>
                  . Used to classify alerting urgency.
                </p>
              )}
            </div>
          </div>
        </div>
      </section>

      {/* Action Footer */}
      <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border pt-4">
        <Button
          type="button"
          variant="outline"
          disabled={isSubmitting}
          onClick={() =>
            reset({
              name: "",
              rule_type: "new_issue",
              channel_ids: [],
              environment: "",
              severity: DEFAULT_ALERT_SEVERITY,
            })
          }
        >
          Reset
        </Button>
        <Button
          type="submit"
          disabled={isSubmitDisabled}
          className="min-w-36 gap-2"
          aria-busy={isSubmitting}
        >
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              <span>Saving…</span>
            </>
          ) : (
            <>
              <Check className="h-4 w-4" aria-hidden="true" />
              <span>Save alert rule</span>
            </>
          )}
        </Button>
      </div>
    </form>
  );
}
