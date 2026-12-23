"use client";

import * as Dialog from "@radix-ui/react-dialog";
import { skipToken, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BookOpen, Loader2, Pencil, Plus, Search, Trash2, Upload } from "lucide-react";
import { useId, useRef, useState, type ChangeEvent, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { ConfirmationDialog } from "@/components/ui/confirmation-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { StatusBadge } from "@/components/ui/status-badge";
import { toast } from "@/components/ui/use-toast";
import { useProjectBySlug } from "@/features/projects/hooks";
import { MarkdownPreview } from "@/features/runbooks/components/markdown-preview";
import {
  createRunbook,
  deleteRunbook,
  getRunbook,
  listRunbooks,
  runbookDetailQueryKey,
  runbooksQueryKey,
  updateRunbook,
  type RunbookDetail,
  type RunbookSummary,
} from "@/features/runbooks/api";

const updatedDate = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

function statusLabel(status: RunbookSummary["status"]) {
  if (status === "ready") return "Indexed";
  if (status === "failed") return "Failed";
  return "Pending";
}

export default function RunbooksPage({
  params,
}: {
  params: { workspaceSlug: string; projectSlug: string };
}) {
  const projectQuery = useProjectBySlug(params.projectSlug);
  const projectId = projectQuery.project?.id;
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState<string>();
  const [dialogMode, setDialogMode] = useState<"create" | "edit" | null>(null);
  const [editingId, setEditingId] = useState<string>();
  const [titleInput, setTitleInput] = useState("");
  const [contentInput, setContentInput] = useState("");
  const [sourceUriInput, setSourceUriInput] = useState("");
  const [validationError, setValidationError] = useState<string>();
  const [contentTab, setContentTab] = useState<"write" | "preview">("write");
  const [isLoadingEditContent, setIsLoadingEditContent] = useState(false);
  const [runbookToDelete, setRunbookToDelete] = useState<RunbookSummary>();

  const titleId = useId();
  const contentId = useId();
  const sourceUriId = useId();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const runbooks = useQuery({
    queryKey: runbooksQueryKey(projectId),
    queryFn: projectId ? ({ signal }) => listRunbooks(projectId, signal) : skipToken,
  });

  const detail = useQuery({
    queryKey: selectedId ? runbookDetailQueryKey(projectId, selectedId) : ["runbook-detail-none"],
    queryFn:
      projectId && selectedId
        ? ({ signal }) => getRunbook(projectId, selectedId, signal)
        : skipToken,
  });

  const saveMutation = useMutation({
    mutationFn: async (input: {
      mode: "create" | "edit";
      documentId?: string;
      title: string;
      content: string;
      sourceUri?: string;
    }) => {
      if (!projectId) throw new Error("Project not loaded.");
      if (input.mode === "create") {
        return createRunbook(projectId, {
          title: input.title,
          content: input.content,
          sourceUri: input.sourceUri || undefined,
        });
      }
      return updateRunbook(projectId, input.documentId!, {
        title: input.title,
        content: input.content,
      });
    },
    onSuccess: (saved: RunbookDetail, variables) => {
      if (!projectId) return;
      queryClient.setQueryData(runbookDetailQueryKey(projectId, saved.documentId), saved);
      void queryClient.invalidateQueries({ queryKey: runbooksQueryKey(projectId), exact: true });
      setSelectedId(saved.documentId);
      setDialogMode(null);
      setEditingId(undefined);
      toast({
        title: variables.mode === "create" ? "Runbook added & indexed" : "Runbook updated",
        variant: "success",
      });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: async (target: RunbookSummary) => {
      if (!projectId) throw new Error("Project not loaded.");
      await deleteRunbook(projectId, target.documentId);
      return target;
    },
    onSuccess: (target) => {
      if (!projectId) return;
      queryClient.setQueryData<RunbookSummary[]>(runbooksQueryKey(projectId), (items) =>
        items?.filter((item) => item.documentId !== target.documentId),
      );
      queryClient.removeQueries({
        queryKey: runbookDetailQueryKey(projectId, target.documentId),
        exact: true,
      });
      void queryClient.invalidateQueries({ queryKey: runbooksQueryKey(projectId), exact: true });
      if (selectedId === target.documentId) {
        setSelectedId(undefined);
      }
      setRunbookToDelete(undefined);
      toast({ title: "Runbook deleted", variant: "success" });
    },
  });

  const items = runbooks.data ?? [];
  const searchTerm = search.trim().toLowerCase();
  const filtered = items.filter(
    (item) =>
      item.title.toLowerCase().includes(searchTerm) ||
      (item.sourceUri ?? "").toLowerCase().includes(searchTerm),
  );

  function openCreate() {
    saveMutation.reset();
    setEditingId(undefined);
    setTitleInput("");
    setContentInput("");
    setSourceUriInput("");
    setValidationError(undefined);
    setContentTab("write");
    setDialogMode("create");
  }

  async function openEdit(item: RunbookSummary) {
    saveMutation.reset();
    setEditingId(item.documentId);
    setSelectedId(item.documentId);
    setTitleInput(item.title);
    setContentInput("");
    setSourceUriInput(item.sourceUri ?? "");
    setValidationError(undefined);
    setContentTab("write");
    setDialogMode("edit");

    const cached = projectId
      ? queryClient.getQueryData<RunbookDetail>(runbookDetailQueryKey(projectId, item.documentId))
      : undefined;
    if (cached) {
      setTitleInput(cached.title);
      setContentInput(cached.content);
      setSourceUriInput(cached.sourceUri ?? "");
      return;
    }

    if (!projectId) return;
    setIsLoadingEditContent(true);
    try {
      const loaded = await queryClient.fetchQuery({
        queryKey: runbookDetailQueryKey(projectId, item.documentId),
        queryFn: ({ signal }) => getRunbook(projectId, item.documentId, signal),
      });
      setTitleInput(loaded.title);
      setContentInput(loaded.content);
      setSourceUriInput(loaded.sourceUri ?? "");
    } catch {
      setDialogMode(null);
      setEditingId(undefined);
      toast({ title: "Couldn’t load runbook content", variant: "destructive" });
    } finally {
      setIsLoadingEditContent(false);
    }
  }

  function handleDialogOpenChange(nextOpen: boolean) {
    if (!nextOpen && !saveMutation.isPending) {
      setDialogMode(null);
      setEditingId(undefined);
      setValidationError(undefined);
      saveMutation.reset();
    }
  }

  function handleFileUpload(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const text = typeof reader.result === "string" ? reader.result : "";
      setContentInput(text);
      if (!titleInput.trim()) {
        setTitleInput(file.name.replace(/\.(md|markdown|txt)$/i, ""));
      }
      if (!sourceUriInput.trim() && dialogMode === "create") {
        setSourceUriInput(`runbooks/${file.name}`);
      }
    };
    reader.readAsText(file);
    event.target.value = "";
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const title = titleInput.trim();
    const content = contentInput.trim();
    if (!title) {
      setValidationError("Please enter a runbook title.");
      return;
    }
    if (!content) {
      setValidationError("Please enter the runbook content.");
      return;
    }
    setValidationError(undefined);
    try {
      await saveMutation.mutateAsync({
        mode: dialogMode === "edit" ? "edit" : "create",
        documentId: editingId,
        title,
        content,
        sourceUri: sourceUriInput.trim() || undefined,
      });
    } catch {
      // Error displayed inline from saveMutation.error
    }
  }

  const loading = projectQuery.isLoading || runbooks.isLoading;
  const pageError = projectQuery.isError
    ? "Couldn’t load the project."
    : !projectId
      ? "Project not found."
      : runbooks.isError
        ? runbooks.error.message
        : null;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-headline-md font-semibold tracking-tight text-text-primary">
            Runbooks
          </h1>
          <p className="mt-0.5 text-body-sm text-text-secondary">
            Manage markdown runbooks indexed for AI incident investigations.
          </p>
        </div>
        <Button size="sm" onClick={openCreate} disabled={!projectId} className="gap-2">
          <Plus className="h-4 w-4" aria-hidden="true" />
          Add runbook
        </Button>
      </header>

      <div className="flex flex-wrap items-center gap-2 rounded-lg border bg-card p-2.5 shadow-level-1">
        <div className="relative min-w-[220px] flex-1">
          <Search
            className="pointer-events-none absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
            aria-hidden="true"
          />
          <Input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search runbooks…"
            className="h-8 pl-8 text-sm"
            aria-label="Search runbooks"
          />
        </div>
      </div>

      {loading ? (
        <div className="rounded-xl border bg-card p-6 text-body-sm text-text-secondary shadow-level-1">
          Loading runbooks…
        </div>
      ) : pageError ? (
        <div
          role="alert"
          className="rounded-xl border bg-card p-6 text-body-sm text-text-secondary shadow-level-1"
        >
          {pageError}
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-12">
          <section
            aria-label="Runbook list"
            className="flex h-[32rem] flex-col overflow-hidden rounded-xl border bg-card shadow-level-1 lg:col-span-5 lg:h-[calc(100dvh-16rem)] lg:min-h-[420px]"
          >
            {filtered.length === 0 ? (
              <div className="flex flex-1 flex-col items-center justify-center px-6 py-12 text-center">
                <BookOpen className="h-8 w-8 text-text-muted" aria-hidden="true" />
                <p className="mt-3 text-title-sm text-text-primary">
                  {items.length === 0 ? "No runbooks yet" : "No matching runbooks"}
                </p>
                <p className="mt-1 text-body-sm text-text-secondary">
                  {items.length === 0
                    ? "Add a runbook so AI investigations can reference your team’s troubleshooting steps."
                    : "Try a different search term."}
                </p>
                {items.length === 0 && (
                  <Button type="button" size="sm" className="mt-4 gap-1.5" onClick={openCreate}>
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    Add your first runbook
                  </Button>
                )}
              </div>
            ) : (
              <ul className="min-h-0 flex-1 divide-y overflow-y-auto">
                {filtered.map((item) => {
                  const isSelected = selectedId === item.documentId;
                  return (
                    <li
                      key={item.documentId}
                      className={`flex items-start justify-between gap-3 border-l-2 px-4 py-3.5 transition-colors ${
                        isSelected
                          ? "border-l-primary bg-primary-tint"
                          : "border-l-transparent hover:bg-canvas/60"
                      }`}
                    >
                      <button
                        type="button"
                        aria-pressed={isSelected}
                        onClick={() => setSelectedId(item.documentId)}
                        className="min-w-0 flex-1 rounded text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`truncate text-body-sm font-semibold ${
                              isSelected ? "text-primary" : "text-text-primary"
                            }`}
                          >
                            {item.title}
                          </span>
                          <StatusBadge
                            kind="knowledge"
                            status={item.status}
                            label={statusLabel(item.status)}
                          />
                        </div>
                        <p className="mt-1 truncate text-label-sm text-text-secondary">
                          Updated {updatedDate.format(new Date(item.updatedAt))}
                          {item.sourceUri ? ` · ${item.sourceUri}` : ""}
                        </p>
                      </button>
                      <div className="flex shrink-0 items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8"
                          aria-label={`Edit ${item.title}`}
                          onClick={() => void openEdit(item)}
                        >
                          <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 text-text-secondary hover:text-error"
                          aria-label={`Delete ${item.title}`}
                          onClick={() => setRunbookToDelete(item)}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>

          <section className="flex h-[32rem] flex-col overflow-hidden rounded-xl border bg-card p-5 shadow-level-1 lg:col-span-7 lg:h-[calc(100dvh-16rem)] lg:min-h-[420px]">
            {!selectedId ? (
              <div className="flex flex-1 flex-col items-center justify-center py-14 text-center">
                <BookOpen className="h-8 w-8 text-text-muted" aria-hidden="true" />
                <p className="mt-3 text-title-sm text-text-primary">
                  Select a runbook or add a new one
                </p>
                <p className="mt-1 max-w-sm text-body-sm text-text-secondary">
                  Runbooks are chunked and embedded automatically so AI investigations can retrieve
                  relevant troubleshooting steps.
                </p>
              </div>
            ) : detail.isLoading ? (
              <p role="status" className="text-body-sm text-text-secondary">
                Loading runbook…
              </p>
            ) : detail.isError || !detail.data ? (
              <p role="alert" className="text-body-sm text-error">
                Couldn’t load this runbook.
              </p>
            ) : (
              <div className="flex min-h-0 flex-1 flex-col gap-4">
                <div className="flex shrink-0 flex-wrap items-start justify-between gap-3 border-b pb-3.5">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-title-md break-words">{detail.data.title}</h2>
                      <StatusBadge
                        kind="knowledge"
                        status={detail.data.status}
                        label={statusLabel(detail.data.status)}
                      />
                    </div>
                    <p className="mt-1 text-label-sm text-text-secondary">
                      Updated {updatedDate.format(new Date(detail.data.updatedAt))}
                      {detail.data.sourceUri ? ` · ${detail.data.sourceUri}` : ""}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="gap-1.5"
                      onClick={() => void openEdit(detail.data)}
                    >
                      <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                      Edit
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="gap-1.5 text-error hover:text-error"
                      onClick={() => setRunbookToDelete(detail.data)}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Delete
                    </Button>
                  </div>
                </div>
                <div className="min-h-0 flex-1 overflow-y-auto rounded-lg border bg-canvas p-5">
                  <MarkdownPreview content={detail.data.content} />
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      <Dialog.Root open={dialogMode !== null} onOpenChange={handleDialogOpenChange}>
        <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-50 bg-black/50" />
          <Dialog.Content className="fixed left-1/2 top-1/2 z-50 max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-2xl -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-lg border border-border bg-card shadow-level-3">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-6 py-4">
              <div>
                <Dialog.Title className="text-headline-sm font-semibold">
                  {dialogMode === "edit" ? "Edit runbook" : "Add runbook"}
                </Dialog.Title>
                <Dialog.Description className="mt-0.5 text-label-sm text-text-secondary">
                  Chunked and embedded automatically for AI incident investigations.
                </Dialog.Description>
              </div>
              <div>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".md,.markdown,.txt,text/markdown,text/plain"
                  onChange={handleFileUpload}
                  className="hidden"
                />
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={saveMutation.isPending || isLoadingEditContent}
                  onClick={() => fileInputRef.current?.click()}
                  className="gap-1.5"
                >
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  Upload .md file
                </Button>
              </div>
            </div>

            {isLoadingEditContent ? (
              <div className="flex items-center gap-2 p-6 text-body-sm text-text-secondary">
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Loading runbook content…
              </div>
            ) : (
              <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4 p-6">
                <div className="space-y-1.5">
                  <Label htmlFor={titleId}>Title</Label>
                  <Input
                    id={titleId}
                    value={titleInput}
                    onChange={(event) => setTitleInput(event.target.value)}
                    disabled={saveMutation.isPending}
                    placeholder="e.g. Postgres Connection Pool Exhausted"
                    required
                  />
                </div>

                {dialogMode === "create" && (
                  <div className="space-y-1.5">
                    <Label htmlFor={sourceUriId}>
                      Source identifier <span className="text-muted-foreground">(optional)</span>
                    </Label>
                    <Input
                      id={sourceUriId}
                      value={sourceUriInput}
                      onChange={(event) => setSourceUriInput(event.target.value)}
                      disabled={saveMutation.isPending}
                      placeholder="e.g. runbooks/postgres-pool.md"
                    />
                  </div>
                )}

                <div className="space-y-1.5">
                  <div className="flex items-center justify-between gap-2">
                    <Label htmlFor={contentId}>Markdown content</Label>
                    <div
                      role="tablist"
                      aria-label="Content editor mode"
                      className="inline-flex rounded-md border border-border bg-muted/60 p-0.5 text-label-sm"
                    >
                      <button
                        type="button"
                        role="tab"
                        aria-selected={contentTab === "write"}
                        onClick={() => setContentTab("write")}
                        className={`rounded px-2.5 py-1 font-medium transition-colors ${
                          contentTab === "write"
                            ? "bg-card text-text-primary shadow-level-1"
                            : "text-text-secondary hover:text-text-primary"
                        }`}
                      >
                        Write
                      </button>
                      <button
                        type="button"
                        role="tab"
                        aria-selected={contentTab === "preview"}
                        onClick={() => setContentTab("preview")}
                        className={`rounded px-2.5 py-1 font-medium transition-colors ${
                          contentTab === "preview"
                            ? "bg-card text-text-primary shadow-level-1"
                            : "text-text-secondary hover:text-text-primary"
                        }`}
                      >
                        Preview
                      </button>
                    </div>
                  </div>
                  {contentTab === "write" ? (
                    <textarea
                      id={contentId}
                      rows={12}
                      required
                      value={contentInput}
                      onChange={(event) => setContentInput(event.target.value)}
                      disabled={saveMutation.isPending}
                      placeholder={`# Runbook Title\n\n## Symptoms\n...\n\n## Diagnosis\n...\n\n## Remediation\n...`}
                      className="block w-full rounded-control border bg-canvas px-3 py-2 font-mono text-xs leading-relaxed text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
                    />
                  ) : (
                    <div className="min-h-[240px] max-h-[340px] overflow-auto rounded-control border bg-canvas p-4">
                      {contentInput.trim() ? (
                        <MarkdownPreview content={contentInput} />
                      ) : (
                        <p className="text-body-sm text-text-muted">Nothing to preview yet.</p>
                      )}
                    </div>
                  )}
                </div>

                {(validationError || saveMutation.error) && (
                  <p role="alert" className="text-sm text-error">
                    {validationError ?? saveMutation.error?.message}
                  </p>
                )}

                <div className="flex justify-end gap-2 border-t border-border pt-4">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    disabled={saveMutation.isPending}
                    onClick={() => handleDialogOpenChange(false)}
                  >
                    Cancel
                  </Button>
                  <Button
                    type="submit"
                    size="sm"
                    disabled={saveMutation.isPending}
                    className="gap-1.5"
                  >
                    {saveMutation.isPending && (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    )}
                    <span>
                      {saveMutation.isPending
                        ? "Indexing…"
                        : dialogMode === "edit"
                          ? "Update runbook"
                          : "Save & index runbook"}
                    </span>
                  </Button>
                </div>
              </form>
            )}
          </Dialog.Content>
        </Dialog.Portal>
      </Dialog.Root>

      {runbookToDelete && (
        <ConfirmationDialog
          title="Delete runbook?"
          confirmLabel={deleteMutation.isPending ? "Deleting…" : "Delete runbook"}
          confirmVariant="destructive"
          pending={deleteMutation.isPending}
          onCancel={() => setRunbookToDelete(undefined)}
          onConfirm={() => deleteMutation.mutate(runbookToDelete)}
        >
          “{runbookToDelete.title}” and its AI search embeddings will be permanently removed.
        </ConfirmationDialog>
      )}
    </div>
  );
}
