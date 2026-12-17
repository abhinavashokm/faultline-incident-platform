import asyncio
import logging
from typing import Protocol

from openai import APITimeoutError, AsyncOpenAI, OpenAIError
from pydantic import ValidationError

from app.analysis.schemas import LLMAnalysisOutput
from app.core.config import Settings
from app.core.constants import DEFAULT_LLM_TIMEOUT_SECONDS
from app.core.exceptions import InvestigationError

logger = logging.getLogger(__name__)


class LLMError(InvestigationError):
    """Base exception for LLM analysis client failures."""


class LLMInvalidOutputError(LLMError):
    """Raised when the LLM returns unparseable or schema-invalid output."""


class LLMRefusalError(LLMError):
    """Raised when the LLM refuses to produce the requested analysis."""


class LLMTimeoutError(LLMError):
    """Raised when the LLM request times out."""


class LLMAPIError(LLMError):
    """Raised when the LLM provider returns an API or transport error."""


class LLMClientProtocol(Protocol):
    """Interface for structured-output incident analysis LLM clients."""

    @property
    def model(self) -> str: ...

    async def analyze(self, *, system_prompt: str, user_prompt: str) -> LLMAnalysisOutput: ...


class OpenAILLMClient:
    """Async OpenAI structured-output client with no tools and SDK retries disabled."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float = DEFAULT_LLM_TIMEOUT_SECONDS,
        client: AsyncOpenAI | None = None,
    ) -> None:
        if not model.strip():
            raise ValueError("LLM_MODEL must be configured")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if client is None and not api_key.strip():
            raise ValueError("OPENAI_API_KEY must be configured")

        self._api_key = api_key
        self._model = model.strip()
        self._timeout_seconds = timeout_seconds
        self._client = client

    @property
    def model(self) -> str:
        return self._model

    def _get_client(self) -> AsyncOpenAI:
        if self._client is not None:
            return self._client
        # Disable SDK automatic retries so retry/failure behavior is controlled in one place.
        self._client = AsyncOpenAI(
            api_key=self._api_key,
            timeout=self._timeout_seconds,
            max_retries=0,
        )
        return self._client

    async def analyze(self, *, system_prompt: str, user_prompt: str) -> LLMAnalysisOutput:
        """Call OpenAI structured outputs (no tools) and return validated LLMAnalysisOutput."""
        client = self._get_client()
        try:
            response = await asyncio.wait_for(
                client.chat.completions.parse(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format=LLMAnalysisOutput,
                ),
                timeout=self._timeout_seconds,
            )
        except (TimeoutError, APITimeoutError) as exc:
            logger.warning(
                "LLM analysis request timed out after %.1fs (model=%s)",
                self._timeout_seconds,
                self._model,
            )
            raise LLMTimeoutError(f"LLM analysis timed out after {self._timeout_seconds}s") from exc
        except OpenAIError as exc:
            logger.warning(
                "OpenAI LLM analysis request failed (model=%s, error=%s)",
                self._model,
                type(exc).__name__,
            )
            raise LLMAPIError(f"OpenAI LLM request failed: {type(exc).__name__}") from exc

        if not response.choices:
            raise LLMInvalidOutputError("LLM response contained no choices")

        message = response.choices[0].message
        refusal = getattr(message, "refusal", None)
        if refusal:
            raise LLMRefusalError(f"LLM refused request: {refusal}")

        parsed = getattr(message, "parsed", None)
        if parsed is None:
            raise LLMInvalidOutputError("LLM response did not contain parsed structured output")

        try:
            return LLMAnalysisOutput.model_validate(parsed)
        except (ValidationError, ValueError) as exc:
            raise LLMInvalidOutputError(f"Invalid LLM structured output: {exc}") from exc


def create_llm_client(settings: Settings) -> OpenAILLMClient:
    """Create the configured LLM client; requires LLM_MODEL and OPENAI_API_KEY."""
    return OpenAILLMClient(
        api_key=settings.openai_api_key,
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
    )
