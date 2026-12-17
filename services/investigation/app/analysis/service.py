import logging
from collections.abc import Sequence

from app.analysis.llm_client import (
    LLMAPIError,
    LLMClientProtocol,
    LLMInvalidOutputError,
    LLMRefusalError,
    LLMTimeoutError,
)
from app.analysis.prompt import build_analysis_prompt
from app.analysis.schemas import (
    AnalysisResult,
    AnalyzedEvidenceItem,
    ConfidenceLabel,
    EvidenceReference,
    LLMAnalysisOutput,
)
from app.core.constants import (
    CONFIDENCE_HIGH,
    CONFIDENCE_LOW,
    CONFIDENCE_MEDIUM,
    DEFAULT_CONFIDENCE_STRONG_THRESHOLD,
    EVIDENCE_COLLECTION_STATUS_COLLECTED,
    INVESTIGATION_STATUS_COMPLETED,
    INVESTIGATION_STATUS_FAILED,
    INVESTIGATION_STATUS_INCONCLUSIVE,
)
from app.evidence.collector import EvidenceDraft
from app.knowledge.retriever import IncidentSnapshot, RetrievedChunk

logger = logging.getLogger(__name__)

_CONFIDENCE_RANK: dict[ConfidenceLabel, int] = {
    CONFIDENCE_LOW: 0,
    CONFIDENCE_MEDIUM: 1,
    CONFIDENCE_HIGH: 2,
}


def _min_confidence(a: ConfidenceLabel, b: ConfidenceLabel) -> ConfidenceLabel:
    return a if _CONFIDENCE_RANK[a] <= _CONFIDENCE_RANK[b] else b


def _build_evidence_items(
    *,
    evidence_map: dict[str, EvidenceReference],
    unavailable_drafts: Sequence[EvidenceDraft],
    cited_ids: set[str],
) -> tuple[AnalyzedEvidenceItem, ...]:
    items: list[AnalyzedEvidenceItem] = [
        AnalyzedEvidenceItem(
            evidence_id=ref.evidence_id,
            kind=ref.kind,
            draft=ref.draft,
            chunk=ref.chunk,
            cited_by_llm=ref.evidence_id in cited_ids,
        )
        for ref in evidence_map.values()
    ]
    for draft in unavailable_drafts:
        items.append(
            AnalyzedEvidenceItem(
                evidence_id=None,
                kind="live_evidence",
                draft=draft,
                chunk=None,
                cited_by_llm=False,
            )
        )
    return tuple(items)


def _filter_citations(
    cited_evidence: Sequence[str],
    evidence_map: dict[str, EvidenceReference],
) -> tuple[str, ...]:
    seen: set[str] = set()
    valid: list[str] = []
    for raw_id in cited_evidence:
        cleaned = raw_id.strip()
        if cleaned in evidence_map and cleaned not in seen:
            seen.add(cleaned)
            valid.append(cleaned)
    return tuple(valid)


def _cap_confidence(
    *,
    model_confidence: ConfidenceLabel,
    has_collected_live_evidence: bool,
    has_strong_chunk: bool,
) -> ConfidenceLabel:
    cap: ConfidenceLabel = CONFIDENCE_HIGH
    if not has_collected_live_evidence:
        cap = _min_confidence(cap, CONFIDENCE_LOW)
    if not has_strong_chunk:
        cap = _min_confidence(cap, CONFIDENCE_MEDIUM)
    return _min_confidence(model_confidence, cap)


class InvestigationAnalysisService:
    """Runs in-memory LLM analysis over incident snapshots, live evidence, and retrieved chunks."""

    def __init__(
        self,
        *,
        llm_client: LLMClientProtocol,
        strong_match_threshold: float = DEFAULT_CONFIDENCE_STRONG_THRESHOLD,
    ) -> None:
        if not 0.0 <= strong_match_threshold <= 1.0:
            raise ValueError("strong_match_threshold must be between 0.0 and 1.0")
        self._llm_client = llm_client
        self._strong_match_threshold = strong_match_threshold

    async def analyze(
        self,
        *,
        snapshot: IncidentSnapshot,
        evidence_drafts: Sequence[EvidenceDraft],
        retrieved_chunks: Sequence[RetrievedChunk],
    ) -> AnalysisResult:
        """Analyze gathered evidence with the LLM and apply deterministic post-LLM rules."""
        has_collected_live = any(
            draft.collection_status == EVIDENCE_COLLECTION_STATUS_COLLECTED
            for draft in evidence_drafts
        )

        if not has_collected_live and not retrieved_chunks:
            logger.info("Skipping LLM analysis: no collected live evidence or retrieved chunks")
            unavailable_items = tuple(
                AnalyzedEvidenceItem(
                    evidence_id=None,
                    kind="live_evidence",
                    draft=draft,
                    chunk=None,
                    cited_by_llm=False,
                )
                for draft in evidence_drafts
            )
            return AnalysisResult(
                status=INVESTIGATION_STATUS_INCONCLUSIVE,
                summary=(
                    "Insufficient evidence: all live sources were unavailable or empty "
                    "and no knowledge chunks were retrieved."
                ),
                confidence_label=CONFIDENCE_LOW,
                evidence_items=unavailable_items,
            )

        built = build_analysis_prompt(
            snapshot=snapshot,
            evidence_drafts=evidence_drafts,
            retrieved_chunks=retrieved_chunks,
        )

        output: LLMAnalysisOutput | None = None
        last_error: str | None = None

        for attempt in range(2):
            try:
                output = await self._llm_client.analyze(
                    system_prompt=built.system_prompt,
                    user_prompt=built.user_prompt,
                )
                break
            except (LLMInvalidOutputError, LLMRefusalError) as exc:
                last_error = str(exc) or type(exc).__name__
                logger.warning(
                    "LLM returned invalid or refused output (attempt=%d, error=%s)",
                    attempt + 1,
                    type(exc).__name__,
                )
                if attempt == 0:
                    continue
            except (LLMAPIError, LLMTimeoutError) as exc:
                last_error = str(exc) or type(exc).__name__
                logger.warning(
                    "LLM call failed with provider/timeout error (error=%s)",
                    type(exc).__name__,
                )
                break
            except Exception as exc:
                last_error = f"Unexpected LLM error: {type(exc).__name__}"
                logger.exception("Unexpected error during LLM analysis")
                break

        if output is None:
            return AnalysisResult(
                status=INVESTIGATION_STATUS_FAILED,
                model_name=self._llm_client.model,
                evidence_items=_build_evidence_items(
                    evidence_map=built.evidence_map,
                    unavailable_drafts=built.unavailable_drafts,
                    cited_ids=set(),
                ),
                error_message=last_error or "LLM analysis failed",
            )

        valid_citations = _filter_citations(output.cited_evidence, built.evidence_map)
        cited_set = set(valid_citations)
        has_strong_chunk = any(
            chunk.score >= self._strong_match_threshold for chunk in retrieved_chunks
        )
        final_confidence = _cap_confidence(
            model_confidence=output.confidence,
            has_collected_live_evidence=has_collected_live,
            has_strong_chunk=has_strong_chunk,
        )

        return AnalysisResult(
            status=INVESTIGATION_STATUS_COMPLETED,
            summary=output.summary,
            likely_cause=output.likely_cause,
            confidence_label=final_confidence,
            model_name=self._llm_client.model,
            cited_evidence=valid_citations,
            recommendations=tuple(output.recommendations),
            evidence_items=_build_evidence_items(
                evidence_map=built.evidence_map,
                unavailable_drafts=built.unavailable_drafts,
                cited_ids=cited_set,
            ),
        )
