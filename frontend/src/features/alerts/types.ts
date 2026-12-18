import { z } from "zod";

import { ALERT_RULE_NAME_MAX_LENGTH } from "./constants";

export type AlertSeverity = "info" | "warning" | "critical";

export type RuleType = "new_issue";

export type NotificationChannelType = "email" | "slack" | "webhook";

export interface NotificationChannel {
  id: string; // uuid
  name: string;
  channel_type?: NotificationChannelType;
  channelType?: NotificationChannelType;
  destination: string;
  enabled: boolean;
  created_at?: string;
  createdAt?: string;
}

export interface CreateNotificationChannelPayload {
  name: string;
  channel_type: "email" | "slack";
  destination: string;
  enabled?: boolean;
}

export interface AlertRuleChannel {
  id: string;
  name: string;
  channel_type: NotificationChannelType;
}

export interface AlertRule {
  id: string; // uuid
  name: string;
  rule_type: "new_issue";
  environment: string | null;
  severity: "info" | "warning" | "critical";
  enabled: boolean;
  channels: AlertRuleChannel[];
  created_at?: string; // ISO 8601 (snake_case)
  createdAt?: string; // ISO 8601 (camelCase from apiClient)
}

export interface CreateAlertRulePayload {
  name: string;
  rule_type: "new_issue";
  conditions: Record<string, never>;
  environment: string | null;
  severity: AlertSeverity;
  channel_ids: string[];
}

export const createAlertRuleSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, "Name is required")
    .max(
      ALERT_RULE_NAME_MAX_LENGTH,
      `Name must not exceed ${ALERT_RULE_NAME_MAX_LENGTH} characters`,
    ),
  rule_type: z.literal("new_issue").default("new_issue"),
  channel_ids: z
    .array(z.string().uuid("Invalid channel identifier"))
    .min(1, "At least one notification channel must be selected"),
  environment: z
    .string()
    .trim()
    .regex(
      /^[a-z0-9_-]+$/,
      "Environment must be lowercase and contain only letters, numbers, underscores, or hyphens",
    )
    .or(z.literal(""))
    .optional(),
  severity: z.enum(["info", "warning", "critical"] as const),
});

export type CreateAlertRuleFormData = z.infer<typeof createAlertRuleSchema>;

export interface AlertRuleListResponse {
  items: AlertRule[];
  meta: {
    limit: number;
    has_more: boolean;
    next_cursor: string | null;
  };
}

export interface AlertDetails {
  issueId?: string;
  title?: string;
  level?: string;
  environment?: string | null;
  release?: string | null;
  firstSeen?: string;
  [key: string]: unknown;
}

export interface Alert {
  id: string;
  projectId: string;
  ruleId: string;
  stateId: string;
  title: string;
  severity: AlertSeverity | string;
  status: string;
  occurrenceCount: number;
  firstTriggeredAt: string;
  lastTriggeredAt: string;
  acknowledgedBy: string | null;
  acknowledgedAt: string | null;
  recoveredAt: string | null;
  details: AlertDetails | null;
  createdAt: string;
  updatedAt: string | null;
}

export interface DeliveryAttempt {
  id: string;
  deliveryId: string;
  attemptNumber: number;
  status: string;
  httpStatusCode: number | null;
  responseSummary: string | null;
  errorMessage: string | null;
  startedAt: string;
  finishedAt: string | null;
}

export interface NotificationDelivery {
  id: string;
  projectId: string;
  alertId: string;
  channelId: string;
  idempotencyKey: string;
  status: "pending" | "delivered" | "failed" | string;
  attemptCount: number;
  nextAttemptAt: string | null;
  deliveredAt: string | null;
  lastError: string | null;
  payload: Record<string, unknown>;
  createdAt: string;
  updatedAt: string | null;
  channelName: string | null;
  channelType: NotificationChannelType | string | null;
  attempts: DeliveryAttempt[];
}
