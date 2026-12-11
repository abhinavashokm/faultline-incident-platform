import { z } from "zod";

import {
  DEFAULT_ISSUE_STATUS,
  DEFAULT_ISSUE_TIME_RANGE,
  DEFAULT_ISSUES_PAGE_SIZE,
  MAX_ISSUES_PAGE_SIZE,
  MIN_ISSUES_PAGE_SIZE,
} from "./constants";

export const issueFilterSchema = z.object({
  status: z.enum(["unresolved", "resolved", "ignored"]).default(DEFAULT_ISSUE_STATUS),
  environment: z.string().default("all"),
  timeRange: z.enum(["1h", "24h", "7d", "14d", "30d"]).default(DEFAULT_ISSUE_TIME_RANGE),
  search: z.string().optional(),
  cursor: z.string().optional(),
  limit: z
    .number()
    .int()
    .min(MIN_ISSUES_PAGE_SIZE)
    .max(MAX_ISSUES_PAGE_SIZE)
    .default(DEFAULT_ISSUES_PAGE_SIZE),
});

export type IssueFilterInput = z.infer<typeof issueFilterSchema>;

export const updateIssueStatusSchema = z.object({
  status: z.enum(["unresolved", "resolved", "ignored"]),
});

export type UpdateIssueStatusInput = z.infer<typeof updateIssueStatusSchema>;

export const bulkUpdateIssueStatusSchema = z.object({
  issueIds: z.array(z.string()).min(1, "Select at least one issue"),
  status: z.enum(["unresolved", "resolved", "ignored"]),
});

export type BulkUpdateIssueStatusInput = z.infer<typeof bulkUpdateIssueStatusSchema>;
