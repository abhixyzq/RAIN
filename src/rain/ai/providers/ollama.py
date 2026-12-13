"""Ollama local inference provider (HTTP REST API, zero mandatory cost)."""

from __future__ import annotations

import json
import threading
import time
from typing import Any, Iterator

import httpx

from rain.ai.providers.base import (
    CostClassification,
    EmbeddingRequest,
    EmbeddingResponse,
    InferenceProvider,
    InferenceRequest,
    InferenceResponse,
    ProviderCapabilities,
    ProviderHealth,
    StreamChunk,
    UsageMetrics,
)


class OllamaProvider(InferenceProvider):
    """Local Ollama REST API provider (default http://127.0.0.1:11434)."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434") -> None:
        self.base_url = base_url.rstrip("/")

    @property
    def provider_id(self) -> str:
        return "ollama"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            structured_generation=True,
            chat_completion=True,
            streaming=True,
            embeddings=True,
            image_understanding=True,
            video_understanding=False,
            tool_calling=True,
            is_local=True,
            cost_classification=CostClassification.ZERO_LOCAL,
        )

    def health_check(self) -> ProviderHealth:
        try:
            with httpx.Client(timeout=3.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                return ProviderHealth(
                    provider_id=self.provider_id,
                    available=True,
                    endpoint=self.base_url,
                    installed_models=models,
                )
        except Exception as exc:
            return ProviderHealth(
                provider_id=self.provider_id,
                available=False,
                endpoint=self.base_url,
                error=f"Ollama server unreachable at {self.base_url}: {exc}",
            )

    def get_model_metadata(self, model_id: str) -> dict[str, Any]:
        """Retrieve model metadata from `/api/show`."""
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(f"{self.base_url}/api/show", json={"name": model_id})
            resp.raise_for_status()
            return dict(resp.json())

    def _build_chat_payload(self, request: InferenceRequest, *, stream: bool) -> dict[str, Any]:
        messages: list[dict[str, Any]] = []
        if request.system_instruction:
            messages.append({"role": "system", "content": request.system_instruction})
        if request.messages:
            for msg in request.messages:
                messages.append({"role": msg.role, "content": msg.content})
        elif request.prompt:
            messages.append({"role": "user", "content": request.prompt})

        payload: dict[str, Any] = {
            "model": request.model_id,
            "messages": messages,
            "stream": stream,
            "options": {
                "temperature": request.temperature,
                "num_predict": request.max_tokens,
            },
        }
        if request.json_schema is not None:
            payload["format"] = request.json_schema
        if request.tools:
            payload["tools"] = request.tools
        return payload

    def generate(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> InferenceResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Inference cancelled before execution.")

        payload = self._build_chat_payload(request, stream=False)
        start = time.monotonic()
        with httpx.Client(timeout=request.timeout_seconds) as client:
            resp = client.post(f"{self.base_url}/api/chat", json=payload)
            resp.raise_for_status()
            data = resp.json()

        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Inference cancelled.")

        latency_ms = round((time.monotonic() - start) * 1000.0, 2)
        message = data.get("message") or {}
        content = str(message.get("content") or "")
        tool_calls = list(message.get("tool_calls") or [])

        parsed_json: dict[str, Any] | None = None
        if request.json_schema is not None and content.strip():
            try:
                loaded = json.loads(content)
                if isinstance(loaded, dict):
                    parsed_json = loaded
            except json.JSONDecodeError:
                pass

        prompt_tok = data.get("prompt_eval_count")
        comp_tok = data.get("eval_count")
        total_tok = (prompt_tok + comp_tok) if (prompt_tok is not None and comp_tok is not None) else None

        return InferenceResponse(
            model_id=request.model_id,
            provider_id=self.provider_id,
            content=content,
            parsed_json=parsed_json,
            tool_calls=tool_calls,
            usage=UsageMetrics(
                prompt_tokens=prompt_tok,
                completion_tokens=comp_tok,
                total_tokens=total_tok,
                latency_ms=latency_ms,
            ),
            cost_classification=CostClassification.ZERO_LOCAL,
            finish_reason=str(data.get("done_reason") or "stop"),
        )

    def stream(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[StreamChunk]:
        payload = self._build_chat_payload(request, stream=True)
        with httpx.Client(timeout=request.timeout_seconds) as client:
            with client.stream("POST", f"{self.base_url}/api/chat", json=payload) as resp:
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    if not line:
                        continue
                    chunk = json.loads(line)
                    msg = chunk.get("message") or {}
                    done = bool(chunk.get("done", False))
                    usage = None
                    if done:
                        p = chunk.get("prompt_eval_count")
                        c = chunk.get("eval_count")
                        usage = UsageMetrics(
                            prompt_tokens=p,
                            completion_tokens=c,
                            total_tokens=(p + c) if (p is not None and c is not None) else None,
                        )
                    yield StreamChunk(delta=str(msg.get("content") or ""), done=done, usage=usage)

    def embed(self, request: EmbeddingRequest) -> EmbeddingResponse:
        with httpx.Client(timeout=request.timeout_seconds) as client:
            resp = client.post(
                f"{self.base_url}/api/embed",
                json={"model": request.model_id, "input": request.texts},
            )
            resp.raise_for_status()
            data = resp.json()
        return EmbeddingResponse(
            model_id=request.model_id,
            provider_id=self.provider_id,
            embeddings=list(data.get("embeddings") or []),
            cost_classification=CostClassification.ZERO_LOCAL,
        )
