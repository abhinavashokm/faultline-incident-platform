"use client";

import { BookOpenCheck, Loader2, Pencil, Plus } from "lucide-react";
import { useEffect, useId, useState, type FormEvent } from "react";

import { StatusBadge } from "@/components/ui/status-badge";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import type { IncidentSolution } from "@/features/investigations/api";

const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

export function IncidentSolutionPanel({
  solution,
  isLoading,
  isError,
  isSaving,
  saveError,
  onRetryLoad,
  onSave,
}: {
  solution: IncidentSolution | null | undefined;
  isLoading: boolean;
  isError: boolean;
  isSaving: boolean;
  saveError?: string;
  onRetryLoad: () => void;
  onSave: (values: { rootCause?: string; solution: string }) => Promise<void>;
}) {
  const [isEditing, setIsEditing] = useState(false);
  const [rootCauseInput, setRootCauseInput] = useState("");
  const [solutionInput, setSolutionInput] = useState("");
  const [validationError, setValidationError] = useState<string>();
  const rootCauseId = useId();
  const solutionId = useId();

  useEffect(() => {
    if (!isEditing) {
      setRootCauseInput(solution?.rootCause ?? "");
      setSolutionInput(solution?.solution ?? "");
      setValidationError(undefined);
    }
  }, [isEditing, solution]);

  function openEditor() {
    setRootCauseInput(solution?.rootCause ?? "");
    setSolutionInput(solution?.solution ?? "");
    setValidationError(undefined);
    setIsEditing(true);
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedSolution = solutionInput.trim();
    if (!trimmedSolution) {
      setValidationError("Please describe the solution or fix before saving.");
      return;
    }
    setValidationError(undefined);
    await onSave({
      rootCause: rootCauseInput.trim() || undefined,
      solution: trimmedSolution,
    });
    setIsEditing(false);
  }

  return (
    <section
      aria-labelledby="ai-solution-heading"
      className="rounded-xl border bg-card shadow-level-1"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 border-b px-5 py-3.5">
        <div className="flex flex-wrap items-center gap-2">
          <BookOpenCheck className="h-4 w-4 text-ai" aria-hidden="true" />
          <h2 id="ai-solution-heading" className="text-title-md">
            AI Knowledge Solution
          </h2>
          {solution && (
            <StatusBadge
              kind="knowledge"
              status={solution.status}
              label={solution.status === "ready" ? "Indexed for AI" : `Indexing ${solution.status}`}
            />
          )}
        </div>
        <div className="flex items-center gap-3">
          {solution?.updatedAt && (
            <span className="text-label-sm tabular-nums text-text-secondary">
              Updated {dateFormat.format(new Date(solution.updatedAt))}
            </span>
          )}
          {!isEditing && !isLoading && !isError && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={openEditor}
              className="gap-1.5"
            >
              {solution ? (
                <>
                  <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Edit solution</span>
                </>
              ) : (
                <>
                  <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Add solution to AI knowledge</span>
                </>
              )}
            </Button>
          )}
        </div>
      </div>

      <div className="p-5">
        {isLoading ? (
          <p role="status" className="text-body-sm text-text-secondary">
            Loading saved solution…
          </p>
        ) : isError ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p role="alert" className="text-body-sm text-text-secondary">
              Couldn’t load the saved AI knowledge solution.
            </p>
            <Button type="button" variant="outline" size="sm" onClick={onRetryLoad}>
              Try again
            </Button>
          </div>
        ) : isEditing ? (
          <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor={rootCauseId}>
                Root cause <span className="text-muted-foreground">(optional)</span>
              </Label>
              <textarea
                id={rootCauseId}
                rows={2}
                value={rootCauseInput}
                onChange={(event) => setRootCauseInput(event.target.value)}
                disabled={isSaving}
                placeholder="What caused this incident?"
                className="block w-full rounded-control border bg-canvas px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
              />
            </div>

            <div className="space-y-1.5">
              <Label htmlFor={solutionId}>Solution / fix</Label>
              <textarea
                id={solutionId}
                rows={4}
                required
                value={solutionInput}
                onChange={(event) => setSolutionInput(event.target.value)}
                disabled={isSaving}
                placeholder="Describe the fix, workaround, or rollback steps that resolved this incident…"
                className="block w-full rounded-control border bg-canvas px-3 py-2 text-sm text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
              />
            </div>

            {(validationError || saveError) && (
              <p role="alert" className="text-sm text-error">
                {validationError ?? saveError}
              </p>
            )}

            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isSaving}
                onClick={() => setIsEditing(false)}
              >
                Cancel
              </Button>
              <Button type="submit" size="sm" disabled={isSaving} className="gap-1.5">
                {isSaving && <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />}
                <span>{isSaving ? "Indexing…" : "Save to AI knowledge"}</span>
              </Button>
            </div>
          </form>
        ) : solution ? (
          <div className="space-y-4">
            {solution.rootCause && (
              <div>
                <h3 className="text-label-sm text-text-secondary">Root cause</h3>
                <p className="mt-1 whitespace-pre-wrap break-words text-body-md text-foreground">
                  {solution.rootCause}
                </p>
              </div>
            )}
            <div>
              <h3 className="text-label-sm text-text-secondary">Solution / fix</h3>
              <p className="mt-1 whitespace-pre-wrap break-words text-body-md text-foreground">
                {solution.solution}
              </p>
            </div>
          </div>
        ) : (
          <p className="text-body-sm text-text-secondary">
            Save the root cause and fix for this resolved incident so future AI investigations can
            reference it automatically.
          </p>
        )}
      </div>
    </section>
  );
}
