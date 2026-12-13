"""Unified, provider-agnostic AI inference interfaces and capability registry."""

from __future__ import annotations

import threading
from abc import ABC, abstractmethod
from enum import Enum
from typing import Any, Iterator, Literal

from pydantic import BaseModel, Field


class UnsupportedProviderOperationError(NotImplementedError):
    """Raised when a provider does not support a requested capability."""


class CostClassification(str, Enum):
    """Runtime monetary cost classification for an inference request."""

    ZERO_LOCAL = "zero_local"
    FREE_TIER_VERIFIED = "free_tier_verified"
    UNVERIFIED_CLOUD = "unverified_cloud"
    PAID = "paid"


class ChatMessage(BaseModel):
    """Normalized chat message."""

    role: Literal["system", "user", "assistant", "tool"]
    content: str
    name: str | None = None
    tool_call_id: str | None = None


class ProviderCapabilities(BaseModel):
    """Explicitly declared capabilities of an inference provider."""

    text_generation: bool = False
    structured_generation: bool = False
    chat_completion: bool = False
    streaming: bool = False
    embeddings: bool = False
    image_understanding: bool = False
    video_understanding: bool = False
    tool_calling: bool = False
    is_local: bool = True
    cost_classification: CostClassification = CostClassification.ZERO_LOCAL


class ProviderHealth(BaseModel):
    """Health check result for an inference provider."""

    provider_id: str
    available: bool
    endpoint: str | None = None
    installed_models: list[str] = Field(default_factory=list)
    error: str = ""


class UsageMetrics(BaseModel):
    """Measured or reported token and latency usage."""

    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    latency_ms: float = 0.0
    first_token_ms: float | None = None


class InferenceRequest(BaseModel):
    """Normalized inference request across all providers."""

    model_id: str
    provider_id: str | None = None
    messages: list[ChatMessage] = Field(default_factory=list)
    prompt: str | None = None
    system_instruction: str | None = None
    context_references: list[str] = Field(default_factory=list)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_tokens: int = Field(default=1024, ge=1, le=32768)
    json_schema: dict[str, Any] | None = None
    tools: list[dict[str, Any]] = Field(default_factory=list)
    timeout_seconds: float = Field(default=60.0, gt=0.0)
    estimated_ram_gb: float | None = None


class InferenceResponse(BaseModel):
    """Normalized inference response."""

    model_id: str
    provider_id: str
    content: str
    parsed_json: dict[str, Any] | None = None
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    usage: UsageMetrics = Field(default_factory=UsageMetrics)
    cost_classification: CostClassification
    finish_reason: str = "stop"


class StreamChunk(BaseModel):
    """Single streaming token/delta chunk."""

    delta: str
    done: bool = False
    usage: UsageMetrics | None = None


class EmbeddingRequest(BaseModel):
    """Normalized embedding request."""

    model_id: str
    texts: list[str]
    timeout_seconds: float = 30.0


class EmbeddingResponse(BaseModel):
    """Normalized embedding response."""

    model_id: str
    provider_id: str
    embeddings: list[list[float]]
    cost_classification: CostClassification


class InferenceProvider(ABC):
    """Abstract base class for local and optional free-cloud AI providers."""

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """Unique provider identifier (e.g. 'ollama', 'llama_cpp', 'free_cloud')."""

    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        """Return supported operations for this provider."""

    @abstractmethod
    def health_check(self) -> ProviderHealth:
        """Probe provider availability and discover installed models."""

    @abstractmethod
    def generate(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> InferenceResponse:
        """Execute text, chat, or structured JSON generation."""

    def stream(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[StreamChunk]:
        raise UnsupportedProviderOperationError(
            f"Provider '{self.provider_id}' does not support streaming."
        )

    def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        raise UnsupportedProviderOperationError(
            f"Provider '{self.provider_id}' does not support embeddings."
        )


class ProviderRegistry:
    """Registry of configured inference providers and capability discovery."""

    def __init__(self) -> None:
        self._providers: dict[str, InferenceProvider] = {}

    def register(self, provider: InferenceProvider) -> None:
        self._providers[provider.provider_id] = provider

    def get(self, provider_id: str) -> InferenceProvider:
        if provider_id not in self._providers:
            raise KeyError(f"Inference provider '{provider_id}' is not registered.")
        return self._providers[provider_id]

    def list_providers(self) -> list[InferenceProvider]:
        return list(self._providers.values())

    def discover_health(self) -> list[ProviderHealth]:
        return [p.health_check() for p in self._providers.values()]
