import { ApiError, apiClient } from "@/lib/api-client";

export type InvestigationStatus = "pending" | "running" | "completed" | "inconclusive" | "failed";
export type InvestigationConfidence = "low" | "medium" | "high";

export type StartIncidentInvestigationPayload = {
  title?: string | null;
  description?: string | null;
  issues: {
    issueId: string;
    issueTitle?: string | null;
    errorType?: string | null;
  }[];
};

export type CreatedInvestigation = {
  investigationId: string;
  status: InvestigationStatus;
};

export type InvestigationEvidenceItem = {
  id: string;
  sourceType: string;
  sourceRecordId: string | null;
  sourceReference: string | null;
  collectionStatus: "collected" | "unavailable" | "empty";
  evidenceSummary: string | null;
  relevanceScore: string | number | null;
  citedByLlm: boolean;
  collectedAt: string;
  metadata: Record<string, unknown> | null;
};

export type InvestigationRecommendationItem = {
  id: string;
  actionType: "rollback" | "config_change" | "code_fix" | "investigate_further" | "other";
  description: string;
  rationale: string | null;
  priority: "low" | "medium" | "high" | null;
  status: string;
  createdAt: string;
};

export type IncidentInvestigationDetail = {
  investigationId: string;
  workspaceId: string;
  projectId: string;
  subjectType: string;
  subjectId: string;
  status: InvestigationStatus;
  summary: string | null;
  likelyCause: string | null;
  confidenceLabel: InvestigationConfidence | null;
  modelName: string | null;
  startedAt: string | null;
  completedAt: string | null;
  errorMessage: string | null;
  createdAt: string;
  evidence: InvestigationEvidenceItem[];
  recommendations: InvestigationRecommendationItem[];
};

export function latestInvestigationQueryKey(projectId: string | undefined, incidentId: string) {
  return ["incident-investigation-latest", projectId, incidentId] as const;
}

export function startIncidentInvestigation(
  projectId: string,
  incidentId: string,
  payload: StartIncidentInvestigationPayload,
) {
  return apiClient.post<CreatedInvestigation>(
    `/api/v1/projects/${projectId}/incidents/${encodeURIComponent(incidentId)}/investigations`,
    payload,
  );
}

export async function getLatestIncidentInvestigation(
  projectId: string,
  incidentId: string,
  signal?: AbortSignal,
): Promise<IncidentInvestigationDetail | null> {
  try {
    return await apiClient.get<IncidentInvestigationDetail>(
      `/api/v1/projects/${projectId}/incidents/${encodeURIComponent(incidentId)}/investigations/latest`,
      { signal },
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null;
    }
    throw error;
  }
}

export type IncidentSolution = {
  documentId: string;
  incidentId: string;
  status: string;
  rootCause: string | null;
  solution: string;
  updatedAt: string;
  createdAt: string;
};

export type UpsertIncidentSolutionPayload = {
  title: string;
  description?: string | null;
  issues: {
    issueId: string;
    issueTitle?: string | null;
    errorType?: string | null;
  }[];
  rootCause?: string | null;
  solution: string;
};

export function incidentSolutionQueryKey(projectId: string | undefined, incidentId: string) {
  return ["incident-solution", projectId, incidentId] as const;
}

export async function getIncidentSolution(
  projectId: string,
  incidentId: string,
  signal?: AbortSignal,
): Promise<IncidentSolution | null> {
  try {
    return await apiClient.get<IncidentSolution>(
      `/api/v1/projects/${projectId}/incidents/${encodeURIComponent(incidentId)}/investigations/solution`,
      { signal },
    );
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return null;
    }
    throw error;
  }
}

export function upsertIncidentSolution(
  projectId: string,
  incidentId: string,
  payload: UpsertIncidentSolutionPayload,
) {
  return apiClient.put<IncidentSolution>(
    `/api/v1/projects/${projectId}/incidents/${encodeURIComponent(incidentId)}/investigations/solution`,
    payload,
  );
}
