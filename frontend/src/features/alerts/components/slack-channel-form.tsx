"use client";

import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { Info } from "lucide-react";
import { z } from "zod";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import type { CreateNotificationChannelPayload, NotificationChannel } from "../types";
import { ALERT_RULE_NAME_MAX_LENGTH } from "../constants";

const slackSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Channel name is required.")
    .max(ALERT_RULE_NAME_MAX_LENGTH, `Use ${ALERT_RULE_NAME_MAX_LENGTH} characters or fewer.`),
  destination: z
    .string()
    .trim()
    .min(1, "Slack webhook URL is required.")
    .url("Enter a valid URL.")
    .refine((value) => {
      try {
        const url = new URL(value);
        return (
          url.protocol === "https:" &&
          url.hostname.toLowerCase() === "hooks.slack.com" &&
          url.pathname.startsWith("/services/") &&
          !url.username &&
          !url.password &&
          !value.includes("#")
        );
      } catch {
        return false;
      }
    }, "Use a valid Slack Incoming Webhook URL (https://hooks.slack.com/services/...)."),
  enabled: z.boolean(),
});

type SlackFormData = z.infer<typeof slackSchema>;

type SlackChannelFormProps = {
  formId: string;
  channelName: string;
  onChannelNameChange: (name: string) => void;
  editingChannel?: NotificationChannel;
  onSave: (payload: CreateNotificationChannelPayload) => Promise<void>;
};

export function SlackChannelForm({
  formId,
  channelName,
  onChannelNameChange,
  editingChannel,
  onSave,
}: SlackChannelFormProps) {
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<SlackFormData>({
    resolver: zodResolver(slackSchema),
    defaultValues: {
      name: editingChannel?.name ?? channelName,
      destination: editingChannel?.destination ?? "",
      enabled: editingChannel?.enabled ?? true,
    },
  });

  const nameField = register("name");

  return (
    <form
      id={formId}
      className="space-y-4"
      onSubmit={handleSubmit(async (data) => {
        await onSave({
          name: data.name,
          channel_type: "slack",
          destination: data.destination,
          enabled: data.enabled,
        });
      })}
    >
      <Field label="Channel Name" htmlFor="slackChannelName">
        <Input
          id="slackChannelName"
          placeholder="e.g. #alerts-prod"
          disabled={isSubmitting}
          aria-invalid={Boolean(errors.name)}
          {...nameField}
          onChange={(event) => {
            nameField.onChange(event);
            onChannelNameChange(event.target.value);
          }}
        />
        {errors.name?.message && (
          <p role="alert" className="text-xs text-error">
            {errors.name.message}
          </p>
        )}
      </Field>

      <Field label="Slack Incoming Webhook URL" htmlFor="slackWebhookUrl">
        <Input
          id="slackWebhookUrl"
          type="url"
          placeholder="https://hooks.slack.com/services/T00000000/B00000000/XXXXXXXXXXXXXXXX"
          autoComplete="off"
          spellCheck={false}
          disabled={isSubmitting}
          aria-invalid={Boolean(errors.destination)}
          {...register("destination")}
        />
        {errors.destination?.message && (
          <p role="alert" className="text-xs text-error">
            {errors.destination.message}
          </p>
        )}
      </Field>

      <p className="flex items-start gap-2 rounded-lg border border-border bg-muted/40 p-3 text-xs text-muted-foreground">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
        <span>
          Create an Incoming Webhook in your Slack app settings and paste the{" "}
          <code className="font-mono">https://hooks.slack.com/services/...</code> URL here.
        </span>
      </p>

      {editingChannel && (
        <Label className="flex items-center gap-2">
          <input type="checkbox" disabled={isSubmitting} {...register("enabled")} />
          Enabled
        </Label>
      )}
    </form>
  );
}
