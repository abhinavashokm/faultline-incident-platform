from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.evidence.collector import EvidenceDraft
from app.knowledge.retriever import RetrievedChunk

ConfidenceLabel = Literal["low", "medium", "high"]
RecommendationActionType = Literal[
    "rollback",
    "config_change",
    "code_fix",
    "investigate_further",
    "other",
]
RecommendationPriority = Literal["low", "medium", "high"]
AnalysisStatus = Literal["completed", "inconclusive", "failed"]


class RecommendationOutput(BaseModel):
    """Structured recommendation produced by the LLM."""

    model_config = ConfigDict(extra="forbid")

    action_type: RecommendationActionType
    description: str = Field(min_length=1)
    rationale: str | None = None
    priority: RecommendationPriority

    @field_validator("description")
    @classmethod
    def _validate_description(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("description must not be blank")
        return cleaned

    @field_validator("rationale")
    @classmethod
    def _clean_rationale(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LLMAnalysisOutput(BaseModel):
    """Structured investigation analysis output validated from the LLM."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1)
    likely_cause: str = Field(min_length=1)
    confidence: ConfidenceLabel
    cited_evidence: list[str] = Field(default_factory=list)
    recommendations: list[RecommendationOutput] = Field(default_factory=list)

    @field_validator("summary", "likely_cause")
    @classmethod
    def _validate_non_blank_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("field must not be blank")
        return cleaned


@dataclass(frozen=True, slots=True)
class EvidenceReference:
    """Maps a prompt evidence ID (E1, E2, ...) back to its source object."""

    evidence_id: str
    kind: Literal["live_evidence", "retrieved_chunk"]
    draft: EvidenceDraft | None = None
    chunk: RetrievedChunk | None = None


@dataclass(frozen=True, slots=True)
class AnalyzedEvidenceItem:
    """In-memory evidence item annotated with its prompt ID and LLM citation status."""

    evidence_id: str | None
    kind: Literal["live_evidence", "retrieved_chunk"]
    draft: EvidenceDraft | None = None
    chunk: RetrievedChunk | None = None
    cited_by_llm: bool = False


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    """In-memory result of an investigation analysis step."""

    status: AnalysisStatus
    summary: str | None = None
    likely_cause: str | None = None
    confidence_label: ConfidenceLabel | None = None
    model_name: str | None = None
    cited_evidence: tuple[str, ...] = ()
    recommendations: tuple[RecommendationOutput, ...] = ()
    evidence_items: tuple[AnalyzedEvidenceItem, ...] = ()
    error_message: str | None = None
