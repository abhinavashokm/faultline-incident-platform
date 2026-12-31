# Investigation RAG & AI Analysis

The `investigation` service (`services/investigation/`) combines live issue evidence from the `processing` service with PostgreSQL `pgvector` retrieval-augmented generation (RAG) and structured OpenAI analysis to explain incidents and propose recommendations.

## AI Models Used

| Role | Provider / Model | Configuration |
|---|---|---|
| **Embeddings** | OpenAI `text-embedding-3-small` (`1536` dimensions) | `INVESTIGATION_EMBEDDING_MODEL`, `INVESTIGATION_EMBEDDING_DIMENSIONS` |
| **LLM Analysis** | OpenAI `gpt-4o-mini` (set in `.env.example`; empty string default in `config.py`) | `INVESTIGATION_LLM_MODEL` (via `client.chat.completions.parse` structured output) |

Both clients use `INVESTIGATION_OPENAI_API_KEY` (or `OPENAI_API_KEY`) with a `30.0s` default timeout. `OpenAILLMClient` disables SDK retries (`max_retries=0`) so failure handling stays in one place.

## Knowledge Indexing Pipeline

1. **Documents (`knowledge_documents`)**: Stores tenant-scoped (`workspace_id`, `project_id`) knowledge sources (`runbook`, `resolved_incident`, `past_investigation`, `manual`), deduplicated by `content_hash` and `(workspace_id, source_type, source_uri)`.
2. **Chunking (`app/knowledge/chunker.py`)**: Splits markdown/text on paragraph and heading boundaries (falling back to sentences/words for oversized sections) into overlapping chunks (`300` tokens target, `50` tokens overlap, estimated at `1.33` tokens/word).
3. **Embedding & Storage (`app/knowledge/embedder.py`, `knowledge_chunks`)**: Embeds chunks in batches (default `64`) via `OpenAIEmbedder` and stores the `1536`-dim vectors in `pgvector`.
4. **Sample Seed Data**: `services/investigation/scripts/seed_knowledge.py` indexes 5 runbooks and 3 resolved incidents from `services/investigation/seed_data/knowledge/`.

## Investigation & Retrieval Flow

1. **Trigger (`POST /api/v1/projects/{project_id}/incidents/{incident_id}/investigations`)**:
   - Saves a `pending` investigation record with a `subject_snapshot` (`title`, `description`, linked `issues`) and notifies the async execution worker (`app/investigations/worker.py`), returning `202 Accepted`.
2. **Live Evidence Collection (`app/evidence/collector.py`)**:
   - Concurrently fetches issue details from `processing` (up to `5` linked issues, concurrency `3`).
3. **Vector Retrieval (`app/knowledge/retriever.py`, `app/knowledge/repository.py`)**:
   - Concatenates incident `title`, `description`, and linked issues' `issue_title` / `error_type` (max `2000` chars) and embeds the query once.
   - Runs two tenant-scoped (`workspace_id`, `project_id`, `status = 'ready'`, matching `embedding_model`) `pgvector` cosine-similarity queries (`1 - cosine_distance >= 0.35`):
     - Top `3` `runbook` chunks
     - Top `2` `resolved_incident` chunks
4. **Structured LLM Analysis (`app/analysis/service.py`, `app/analysis/llm_client.py`)**:
   - Builds a prompt from the incident snapshot, collected live evidence, and retrieved knowledge chunks, and requests a structured `LLMAnalysisOutput` (`summary`, `likely_cause`, `confidence_label`, `cited_evidence`, `recommendations`).
   - Validates `cited_evidence` IDs against the actual evidence map and caps `confidence_label`:
     - No collected live evidence → capped at `low`
     - No retrieved chunk with similarity ≥ `0.6` → capped at `medium`
   - Marks the investigation `completed` or `inconclusive` (or `failed` on fatal/LLM errors) and persists `investigation_evidence` and `recommendations`.
5. **Read Results (`GET /api/v1/projects/{project_id}/incidents/{incident_id}/investigations/latest`)**:
   - Returns the investigation summary, likely cause, confidence, model name, evidence items (with `cited_by_llm`), and proposed recommendations.

> **Note:** A local stdio MCP server (`services/investigation/app/mcp_server/server.py`) is implemented with `list_issues` and `get_issue_details` tools backed by `processing`. External MCP tool integrations (Loki, Prometheus, GitHub) are not implemented yet and are not wired into the collector.
