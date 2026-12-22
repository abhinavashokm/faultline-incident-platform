import { apiClient } from "@/lib/api-client";

export type RunbookStatus = "pending" | "ready" | "failed";

export type RunbookSummary = {
  documentId: string;
  projectId: string;
  title: string;
  sourceUri: string | null;
  status: RunbookStatus;
  updatedAt: string;
  createdAt: string;
};

export type RunbookDetail = RunbookSummary & {
  content: string;
};

export type CreateRunbookPayload = {
  title: string;
  content: string;
  sourceUri?: string | null;
};

export type UpdateRunbookPayload = {
  title: string;
  content: string;
};

export function runbooksQueryKey(projectId: string | undefined) {
  return ["runbooks", projectId] as const;
}

export function runbookDetailQueryKey(projectId: string | undefined, documentId: string) {
  return ["runbook-detail", projectId, documentId] as const;
}

export function listRunbooks(projectId: string, signal?: AbortSignal) {
  return apiClient.get<RunbookSummary[]>(`/api/v1/projects/${projectId}/runbooks`, { signal });
}

export function getRunbook(projectId: string, documentId: string, signal?: AbortSignal) {
  return apiClient.get<RunbookDetail>(
    `/api/v1/projects/${projectId}/runbooks/${encodeURIComponent(documentId)}`,
    { signal },
  );
}

export function createRunbook(projectId: string, payload: CreateRunbookPayload) {
  return apiClient.post<RunbookDetail>(`/api/v1/projects/${projectId}/runbooks`, payload);
}

export function updateRunbook(
  projectId: string,
  documentId: string,
  payload: UpdateRunbookPayload,
) {
  return apiClient.put<RunbookDetail>(
    `/api/v1/projects/${projectId}/runbooks/${encodeURIComponent(documentId)}`,
    payload,
  );
}

export function deleteRunbook(projectId: string, documentId: string) {
  return apiClient.delete<void>(
    `/api/v1/projects/${projectId}/runbooks/${encodeURIComponent(documentId)}`,
  );
}
