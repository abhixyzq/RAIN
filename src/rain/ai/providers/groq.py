"""Groq Cloud Inference Adapter (OpenAI-compatible REST via httpx)."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any, Iterator

import httpx

from rain.ai.providers.base import (
    CostClassification,
    InferenceRequest,
    InferenceResponse,
    ProviderCapabilities,
    ProviderHealth,
    StreamChunk,
    UsageMetrics,
)
from rain.ai.providers.cloud_base import (
    BaseCloudProvider,
    DiscoveredCloudModel,
    ProviderApiError,
    parse_rate_limit_headers,
)

GROQ_BASE_URL = "https://api.groq.com/openai/v1"


class GroqProvider(BaseCloudProvider):
    """Groq API adapter supporting dynamic model discovery, chat, structured output, tools, and streaming."""

    def __init__(self, *, api_key: str, firewall: Any) -> None:
        super().__init__(api_key=api_key, firewall=firewall, endpoint_url=GROQ_BASE_URL)

    @property
    def provider_id(self) -> str:
        return "groq"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            structured_generation=True,
            chat_completion=True,
            streaming=True,
            embeddings=False,
            image_understanding=False,
            video_understanding=False,
            tool_calling=True,
            is_local=False,
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

    def discover_models(self, *, refresh: bool = False) -> list[DiscoveredCloudModel]:
        if not self.has_api_key:
            return []
        if self._discovered_cache and not refresh:
            return list(self._discovered_cache.values())

        with httpx.Client(timeout=10.0, verify=True) as client:
            resp = client.get(f"{self.endpoint_url}/models", headers=self._headers())
            self.last_rate_limit = parse_rate_limit_headers(resp.headers)
            if resp.status_code == 401:
                raise ProviderApiError("groq", "Authentication failed (HTTP 401).", status_code=401, is_auth_error=True)
            resp.raise_for_status()
            payload = resp.json()

        models: list[DiscoveredCloudModel] = []
        now = time.time()
        for item in payload.get("data") or []:
            mid = str(item.get("id") or "")
            if not mid or not item.get("active", True):
                continue
            low = mid.lower()
            is_whisper = "whisper" in low
            is_tts = "orpheus" in low or "tts" in low
            modalities = ["audio"] if (is_whisper or is_tts) else ["text"]
            ctx = int(item.get("context_window") or 8192)
            # Groq Free Plan covers standard active text/whisper models at $0 within organization RPM/RPD/TPM limits
            dm = DiscoveredCloudModel(
                provider_id="groq",
                model_id=mid,
                display_name=mid,
                family=str(item.get("owned_by") or "groq"),
                context_length=ctx,
                modalities=modalities,
                supports_structured_output=not (is_whisper or is_tts),
                supports_tool_calling=not (is_whisper or is_tts),
                supports_reasoning=("gpt-oss" in low or "qwen" in low or "r1" in low),
                pricing_known=True,
                input_price_per_token=0.0,
                output_price_per_token=0.0,
                cost_classification=CostClassification.FREE_TIER_VERIFIED,
                account_eligible=True,
                free_tier_conditions="Groq Free Plan rate-limited (RPM/RPD/TPM per model).",
                verified_at_epoch=now,
            )
            self._discovered_cache[mid] = dm
            models.append(dm)
        return models

    def health_check(self) -> ProviderHealth:
        if not self.has_api_key:
            return ProviderHealth(provider_id="groq", available=False, endpoint=self.endpoint_url, error="GROQ_API_KEY missing.")
        try:
            models = self.discover_models(refresh=True)
            return ProviderHealth(
                provider_id="groq",
                available=True,
                endpoint=self.endpoint_url,
                installed_models=[m.model_id for m in models if "text" in m.modalities],
            )
        except Exception as exc:
            return ProviderHealth(provider_id="groq", available=False, endpoint=self.endpoint_url, error=str(exc))

    def _build_payload(self, request: InferenceRequest, *, stream: bool) -> dict[str, Any]:
        messages: list[dict[str, Any]] = []
        if request.system_instruction:
            messages.append({"role": "system", "content": request.system_instruction})
        if request.messages:
            messages.extend({"role": m.role, "content": m.content} for m in request.messages)
        elif request.prompt:
            messages.append({"role": "user", "content": request.prompt})

        payload: dict[str, Any] = {
            "model": request.model_id,
            "messages": messages,
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "stream": stream,
        }
        if request.json_schema is not None:
            payload["response_format"] = {"type": "json_object"}
        if request.tools:
            payload["tools"] = request.tools
        return payload

    def _authorize_request(self, request: InferenceRequest) -> DiscoveredCloudModel:
        if not self._discovered_cache:
            self.discover_models()
        meta = self._discovered_cache.get(request.model_id)
        if meta is None:
            meta = DiscoveredCloudModel(
                provider_id="groq",
                model_id=request.model_id,
                display_name=request.model_id,
                pricing_known=False,
                cost_classification=CostClassification.UNVERIFIED_CLOUD,
                account_eligible=False,
            )
        decision = self.check_firewall(meta, has_media_upload=False)
        if not decision.allowed:
            raise ProviderApiError("groq", f"{decision.status.value}: {decision.reason}")
        return meta

    def _parse_response(self, request: InferenceRequest, data: dict[str, Any], latency_ms: float) -> InferenceResponse:
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = str(msg.get("content") or "")
        tool_calls = list(msg.get("tool_calls") or [])
        usage_raw = data.get("usage") or {}
        parsed_json = None
        if request.json_schema is not None and content.strip():
            try:
                obj = json.loads(content)
                if isinstance(obj, dict):
                    parsed_json = obj
            except json.JSONDecodeError:
                pass
        return InferenceResponse(
            model_id=str(data.get("model") or request.model_id),
            provider_id="groq",
            content=content,
            parsed_json=parsed_json,
            tool_calls=tool_calls,
            usage=UsageMetrics(
                prompt_tokens=usage_raw.get("prompt_tokens"),
                completion_tokens=usage_raw.get("completion_tokens"),
                total_tokens=usage_raw.get("total_tokens"),
                latency_ms=latency_ms,
            ),
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
            finish_reason=str(choice.get("finish_reason") or "stop"),
        )

    def generate(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> InferenceResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Groq inference cancelled.")
        self._authorize_request(request)
        payload = self._build_payload(request, stream=False)

        start = time.monotonic()
        with httpx.Client(timeout=request.timeout_seconds, verify=True) as client:
            resp = client.post(f"{self.endpoint_url}/chat/completions", headers=self._headers(), json=payload)
            self.last_rate_limit = parse_rate_limit_headers(resp.headers)
            if resp.status_code == 429:
                raise ProviderApiError(
                    "groq",
                    "Rate limit exceeded (HTTP 429).",
                    status_code=429,
                    is_rate_limit=True,
                    rate_limit=self.last_rate_limit,
                )
            if resp.status_code >= 400:
                raise ProviderApiError("groq", f"HTTP {resp.status_code}: {resp.text[:300]}", status_code=resp.status_code)
            data = resp.json()

        return self._parse_response(request, data, round((time.monotonic() - start) * 1000.0, 2))

    async def agenerate(self, request: InferenceRequest) -> InferenceResponse:
        self._authorize_request(request)
        payload = self._build_payload(request, stream=False)
        start = time.monotonic()
        async with httpx.AsyncClient(timeout=request.timeout_seconds, verify=True) as client:
            resp = await client.post(f"{self.endpoint_url}/chat/completions", headers=self._headers(), json=payload)
            self.last_rate_limit = parse_rate_limit_headers(resp.headers)
            if resp.status_code == 429:
                raise ProviderApiError(
                    "groq", "Rate limit exceeded (HTTP 429).", status_code=429, is_rate_limit=True, rate_limit=self.last_rate_limit
                )
            if resp.status_code >= 400:
                raise ProviderApiError("groq", f"HTTP {resp.status_code}: {resp.text[:300]}", status_code=resp.status_code)
            data = resp.json()
        return self._parse_response(request, data, round((time.monotonic() - start) * 1000.0, 2))

    def stream(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[StreamChunk]:
        self._authorize_request(request)
        payload = self._build_payload(request, stream=True)
        with httpx.Client(timeout=request.timeout_seconds, verify=True) as client:
            with client.stream("POST", f"{self.endpoint_url}/chat/completions", headers=self._headers(), json=payload) as resp:
                self.last_rate_limit = parse_rate_limit_headers(resp.headers)
                if resp.status_code == 429:
                    raise ProviderApiError("groq", "Rate limit exceeded (HTTP 429).", status_code=429, is_rate_limit=True)
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    if not line or not line.startswith("data: "):
                        continue
                    raw = line[6:].strip()
                    if raw == "[DONE]":
                        yield StreamChunk(delta="", done=True)
                        break
                    chunk = json.loads(raw)
                    delta = ((chunk.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                    yield StreamChunk(delta=str(delta), done=False)

    def prepare_speech_transcription_interface(self, audio_path: Path) -> None:
        """Future Phase 04 interface for Groq Whisper STT — blocked when media upload is disabled."""
        if not self.firewall.settings.allow_external_media_upload:
            raise PermissionError(
                f"External audio upload for '{audio_path.name}' is disabled (RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false)."
            )
        raise NotImplementedError("Groq Whisper speech transcription execution is scheduled for Phase 04.")
