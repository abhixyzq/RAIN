"""Google Gemini API Adapter (REST v1beta via httpx, zero-cost free-tier gated)."""

from __future__ import annotations

import json
import threading
import time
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
from rain.ai.providers.cloud_base import BaseCloudProvider, DiscoveredCloudModel, ProviderApiError

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(BaseCloudProvider):
    """Google Gemini REST API adapter (header auth via x-goog-api-key, never logged)."""

    def __init__(self, *, api_key: str, firewall: Any) -> None:
        super().__init__(api_key=api_key, firewall=firewall, endpoint_url=GEMINI_BASE_URL)

    @property
    def provider_id(self) -> str:
        return "gemini"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            structured_generation=True,
            chat_completion=True,
            streaming=True,
            embeddings=True,
            image_understanding=True,  # Future media upload gated by allow_external_media_upload
            video_understanding=True,
            tool_calling=True,
            is_local=False,
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
        )

    def _headers(self) -> dict[str, str]:
        return {
            "x-goog-api-key": self._api_key,
            "Content-Type": "application/json",
        }

    def discover_models(self, *, refresh: bool = False) -> list[DiscoveredCloudModel]:
        if not self.has_api_key:
            return []
        if self._discovered_cache and not refresh:
            return list(self._discovered_cache.values())

        with httpx.Client(timeout=10.0, verify=True) as client:
            resp = client.get(f"{self.endpoint_url}/models", headers=self._headers(), params={"pageSize": 100})
            if resp.status_code in {401, 403}:
                raise ProviderApiError("gemini", f"Authentication failed (HTTP {resp.status_code}).", status_code=resp.status_code, is_auth_error=True)
            resp.raise_for_status()
            payload = resp.json()

        models: list[DiscoveredCloudModel] = []
        now = time.time()
        for item in payload.get("models") or []:
            full_name = str(item.get("name") or "")
            mid = full_name.removeprefix("models/")
            methods = set(item.get("supportedGenerationMethods") or [])
            if "generateContent" not in methods:
                continue
            low = mid.lower()
            # Conservative free-tier eligibility: Flash / Flash-Lite text/multimodal models are eligible on AI Studio Free Tier;
            # Pro / Ultra / Imagen / Veo / Robotics / TTS / Live-only are NOT assumed free.
            is_free_eligible = ("flash" in low) and not any(
                excl in low for excl in ("image", "veo", "imagen", "tts", "audio-only")
            )
            cost_cls = (
                CostClassification.FREE_TIER_VERIFIED
                if is_free_eligible
                else CostClassification.UNVERIFIED_CLOUD
            )
            dm = DiscoveredCloudModel(
                provider_id="gemini",
                model_id=mid,
                display_name=str(item.get("displayName") or mid),
                family="gemini",
                context_length=int(item.get("inputTokenLimit") or 32768),
                modalities=["text", "image", "video", "audio"],
                supports_structured_output=True,
                supports_tool_calling=True,
                supports_reasoning=("2.5" in low or "3" in low or "thinking" in low),
                pricing_known=is_free_eligible,
                input_price_per_token=0.0 if is_free_eligible else None,
                output_price_per_token=0.0 if is_free_eligible else None,
                cost_classification=cost_cls,
                account_eligible=is_free_eligible,
                free_tier_conditions=(
                    "Google AI Studio Free Tier (RPM/TPM/RPD per project; prompts may be reviewed outside EEA/UK)."
                    if is_free_eligible
                    else "Not verified as free-tier eligible; blocked under FREE_ONLY."
                ),
                verified_at_epoch=now,
            )
            self._discovered_cache[mid] = dm
            models.append(dm)
        return models

    def health_check(self) -> ProviderHealth:
        if not self.has_api_key:
            return ProviderHealth(provider_id="gemini", available=False, endpoint=self.endpoint_url, error="GEMINI_API_KEY missing.")
        try:
            models = self.discover_models(refresh=True)
            free_models = [m.model_id for m in models if m.account_eligible]
            return ProviderHealth(
                provider_id="gemini",
                available=True,
                endpoint=self.endpoint_url,
                installed_models=free_models,
            )
        except Exception as exc:
            return ProviderHealth(provider_id="gemini", available=False, endpoint=self.endpoint_url, error=str(exc))

    def _build_payload(self, request: InferenceRequest) -> dict[str, Any]:
        contents: list[dict[str, Any]] = []
        if request.messages:
            for m in request.messages:
                role = "model" if m.role == "assistant" else "user"
                contents.append({"role": role, "parts": [{"text": m.content}]})
        elif request.prompt:
            contents.append({"role": "user", "parts": [{"text": request.prompt}]})

        gen_cfg: dict[str, Any] = {
            "temperature": request.temperature,
            "maxOutputTokens": request.max_tokens,
        }
        if request.json_schema is not None:
            gen_cfg["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": gen_cfg,
        }
        if request.system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": request.system_instruction}]}
        if request.tools:
            decls = [t.get("function", t) for t in request.tools]
            payload["tools"] = [{"functionDeclarations": decls}]
        return payload

    def _authorize_request(self, request: InferenceRequest) -> DiscoveredCloudModel:
        if not self._discovered_cache:
            self.discover_models()
        meta = self._discovered_cache.get(request.model_id)
        if meta is None:
            meta = DiscoveredCloudModel(
                provider_id="gemini",
                model_id=request.model_id,
                display_name=request.model_id,
                pricing_known=False,
                cost_classification=CostClassification.UNVERIFIED_CLOUD,
                account_eligible=False,
            )
        decision = self.check_firewall(meta, has_media_upload=False)
        if not decision.allowed:
            raise ProviderApiError("gemini", f"{decision.status.value}: {decision.reason}")
        return meta

    def _parse_response(self, request: InferenceRequest, data: dict[str, Any], latency_ms: float) -> InferenceResponse:
        candidates = data.get("candidates") or []
        content_parts: list[str] = []
        tool_calls: list[dict[str, Any]] = []
        finish_reason = "stop"
        if candidates:
            cand = candidates[0]
            finish_reason = str(cand.get("finishReason") or "stop").lower()
            for part in (cand.get("content") or {}).get("parts") or []:
                if "text" in part:
                    content_parts.append(str(part["text"]))
                elif "functionCall" in part:
                    tool_calls.append({"function": part["functionCall"]})

        content = "".join(content_parts)
        parsed_json = None
        if request.json_schema is not None and content.strip():
            try:
                obj = json.loads(content)
                if isinstance(obj, dict):
                    parsed_json = obj
            except json.JSONDecodeError:
                pass

        usage_meta = data.get("usageMetadata") or {}
        return InferenceResponse(
            model_id=request.model_id,
            provider_id="gemini",
            content=content,
            parsed_json=parsed_json,
            tool_calls=tool_calls,
            usage=UsageMetrics(
                prompt_tokens=usage_meta.get("promptTokenCount"),
                completion_tokens=usage_meta.get("candidatesTokenCount"),
                total_tokens=usage_meta.get("totalTokenCount"),
                latency_ms=latency_ms,
            ),
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
            finish_reason=finish_reason,
        )

    def generate(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> InferenceResponse:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError("Gemini inference cancelled.")
        self._authorize_request(request)
        payload = self._build_payload(request)
        url = f"{self.endpoint_url}/models/{request.model_id}:generateContent"

        start = time.monotonic()
        with httpx.Client(timeout=request.timeout_seconds, verify=True) as client:
            resp = client.post(url, headers=self._headers(), json=payload)
            if resp.status_code == 429:
                raise ProviderApiError("gemini", "Rate limit / quota exceeded (HTTP 429).", status_code=429, is_rate_limit=True)
            if resp.status_code >= 400:
                raise ProviderApiError("gemini", f"HTTP {resp.status_code}: {resp.text[:300]}", status_code=resp.status_code)
            data = resp.json()

        return self._parse_response(request, data, round((time.monotonic() - start) * 1000.0, 2))

    async def agenerate(self, request: InferenceRequest) -> InferenceResponse:
        self._authorize_request(request)
        payload = self._build_payload(request)
        url = f"{self.endpoint_url}/models/{request.model_id}:generateContent"
        start = time.monotonic()
        async with httpx.AsyncClient(timeout=request.timeout_seconds, verify=True) as client:
            resp = await client.post(url, headers=self._headers(), json=payload)
            if resp.status_code == 429:
                raise ProviderApiError("gemini", "Rate limit / quota exceeded (HTTP 429).", status_code=429, is_rate_limit=True)
            if resp.status_code >= 400:
                raise ProviderApiError("gemini", f"HTTP {resp.status_code}: {resp.text[:300]}", status_code=resp.status_code)
            data = resp.json()
        return self._parse_response(request, data, round((time.monotonic() - start) * 1000.0, 2))

    def stream(
        self,
        request: InferenceRequest,
        *,
        cancel_event: threading.Event | None = None,
    ) -> Iterator[StreamChunk]:
        self._authorize_request(request)
        payload = self._build_payload(request)
        url = f"{self.endpoint_url}/models/{request.model_id}:streamGenerateContent"
        with httpx.Client(timeout=request.timeout_seconds, verify=True) as client:
            with client.stream("POST", url, headers=self._headers(), params={"alt": "sse"}, json=payload) as resp:
                if resp.status_code == 429:
                    raise ProviderApiError("gemini", "Rate limit exceeded (HTTP 429).", status_code=429, is_rate_limit=True)
                resp.raise_for_status()
                for line in resp.iter_lines():
                    if cancel_event is not None and cancel_event.is_set():
                        break
                    if not line or not line.startswith("data: "):
                        continue
                    chunk = json.loads(line[6:].strip())
                    cands = chunk.get("candidates") or []
                    if cands:
                        parts = (cands[0].get("content") or {}).get("parts") or []
                        text = "".join(str(p.get("text") or "") for p in parts)
                        if text:
                            yield StreamChunk(delta=text, done=False)
                yield StreamChunk(delta="", done=True)
