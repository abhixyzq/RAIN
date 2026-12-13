"""OpenRouter API Adapter with strict zero-price verification and paid-fallback blocking."""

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
from rain.ai.providers.cloud_base import (
    BaseCloudProvider,
    DiscoveredCloudModel,
    ProviderApiError,
    parse_rate_limit_headers,
)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def _parse_price(raw: Any) -> float | None:
    if raw is None:
        return None
    try:
        return float(str(raw))
    except ValueError:
        return None


class OpenRouterProvider(BaseCloudProvider):
    """OpenRouter REST adapter enforcing exact zero pricing and `allow_fallbacks: false`."""

    def __init__(self, *, api_key: str, firewall: Any) -> None:
        super().__init__(api_key=api_key, firewall=firewall, endpoint_url=OPENROUTER_BASE_URL)

    @property
    def provider_id(self) -> str:
        return "openrouter"

    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            text_generation=True,
            structured_generation=True,
            chat_completion=True,
            streaming=True,
            embeddings=False,
            image_understanding=True,
            video_understanding=False,
            tool_calling=True,
            is_local=False,
            cost_classification=CostClassification.FREE_TIER_VERIFIED,
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/abhixyzq/RAIN",
            "X-Title": "RAIN Studio",
        }

    def discover_models(self, *, refresh: bool = False) -> list[DiscoveredCloudModel]:
        if not self.has_api_key:
            return []
        if self._discovered_cache and not refresh:
            return list(self._discovered_cache.values())

        with httpx.Client(timeout=12.0, verify=True) as client:
            resp = client.get(f"{self.endpoint_url}/models", headers=self._headers())
            self.last_rate_limit = parse_rate_limit_headers(resp.headers)
            if resp.status_code == 401:
                raise ProviderApiError("openrouter", "Authentication failed (HTTP 401).", status_code=401, is_auth_error=True)
            resp.raise_for_status()
            payload = resp.json()

        models: list[DiscoveredCloudModel] = []
        now = time.time()
        for item in payload.get("data") or []:
            mid = str(item.get("id") or "")
            if not mid:
                continue
            pricing = item.get("pricing") or {}
            p_in = _parse_price(pricing.get("prompt"))
            p_out = _parse_price(pricing.get("completion"))
            p_req = _parse_price(pricing.get("request", "0"))
            p_img = _parse_price(pricing.get("image", "0"))

            pricing_known = (p_in is not None) and (p_out is not None)
            all_zero = (
                pricing_known
                and p_in == 0.0
                and p_out == 0.0
                and (p_req is None or p_req == 0.0)
                and (p_img is None or p_img == 0.0)
            )
            # Never rely solely on ':free' in the name; verify all pricing components == 0
            cost_cls = (
                CostClassification.FREE_TIER_VERIFIED
                if all_zero
                else (CostClassification.PAID if pricing_known else CostClassification.UNVERIFIED_CLOUD)
            )

            supported_params = set(item.get("supported_parameters") or [])
            arch = item.get("architecture") or {}
            modalities = list(arch.get("input_modalities") or ["text"])
            dm = DiscoveredCloudModel(
                provider_id="openrouter",
                model_id=mid,
                display_name=str(item.get("name") or mid),
                family=mid.split("/", 1)[0] if "/" in mid else "openrouter",
                context_length=int(item.get("context_length") or 8192),
                modalities=modalities,
                supports_structured_output=("structured_outputs" in supported_params or "response_format" in supported_params),
                supports_tool_calling=("tools" in supported_params),
                supports_reasoning=(
                    "reasoning" in supported_params
                    or any(k in mid.lower() for k in ("r1", "qwen", "reasoning", "nemotron", "thinking"))
                ),
                pricing_known=pricing_known,
                input_price_per_token=p_in,
                output_price_per_token=p_out,
                cost_classification=cost_cls,
                account_eligible=all_zero,
                free_tier_conditions="OpenRouter $0/token verified free endpoint; paid fallbacks disabled." if all_zero else "Non-zero or unknown pricing.",
                verified_at_epoch=now,
            )
            self._discovered_cache[mid] = dm
            models.append(dm)
        return models

    def health_check(self) -> ProviderHealth:
        if not self.has_api_key:
            return ProviderHealth(provider_id="openrouter", available=False, endpoint=self.endpoint_url, error="OPENROUTER_API_KEY missing.")
        try:
            models = self.discover_models(refresh=True)
            free_models = [m.model_id for m in models if m.cost_classification == CostClassification.FREE_TIER_VERIFIED]
            return ProviderHealth(
                provider_id="openrouter",
                available=True,
                endpoint=self.endpoint_url,
                installed_models=free_models,
            )
        except Exception as exc:
            return ProviderHealth(provider_id="openrouter", available=False, endpoint=self.endpoint_url, error=str(exc))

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
            # Prevent OpenRouter from ever routing or falling back to a paid upstream provider
            "provider": {"allow_fallbacks": False},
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
                provider_id="openrouter",
                model_id=request.model_id,
                display_name=request.model_id,
                pricing_known=False,
                cost_classification=CostClassification.UNVERIFIED_CLOUD,
                account_eligible=False,
            )
        decision = self.check_firewall(meta, has_media_upload=False)
        if not decision.allowed:
            raise ProviderApiError("openrouter", f"{decision.status.value}: {decision.reason}")
        return meta

    def _parse_response(self, request: InferenceRequest, data: dict[str, Any], latency_ms: float) -> InferenceResponse:
        choice = (data.get("choices") or [{}])[0]
        msg = choice.get("message") or {}
        content = str(msg.get("content") or "")
        tool_calls = list(msg.get("tool_calls") or [])
        usage_raw = data.get("usage") or {}
        actual_model = str(data.get("model") or request.model_id)
        parsed_json = None
        if request.json_schema is not None and content.strip():
            try:
                obj = json.loads(content)
                if isinstance(obj, dict):
                    parsed_json = obj
            except json.JSONDecodeError:
                pass
        det = usage_raw.get("completion_tokens_details") or {}
        return InferenceResponse(
            model_id=actual_model,
            provider_id="openrouter",
            content=content,
            parsed_json=parsed_json,
            tool_calls=tool_calls,
            usage=UsageMetrics(
                prompt_tokens=usage_raw.get("prompt_tokens"),
                completion_tokens=usage_raw.get("completion_tokens"),
                reasoning_tokens=det.get("reasoning_tokens"),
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
            raise RuntimeError("OpenRouter inference cancelled.")
        self._authorize_request(request)
        payload = self._build_payload(request, stream=False)
        start = time.monotonic()
        with httpx.Client(timeout=request.timeout_seconds, verify=True) as client:
            resp = client.post(f"{self.endpoint_url}/chat/completions", headers=self._headers(), json=payload)
            self.last_rate_limit = parse_rate_limit_headers(resp.headers)
            if resp.status_code == 429:
                raise ProviderApiError("openrouter", "Rate limit exceeded (HTTP 429).", status_code=429, is_rate_limit=True)
            if resp.status_code >= 400:
                raise ProviderApiError("openrouter", f"HTTP {resp.status_code}: {resp.text[:300]}", status_code=resp.status_code)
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
                raise ProviderApiError("openrouter", "Rate limit exceeded (HTTP 429).", status_code=429, is_rate_limit=True)
            if resp.status_code >= 400:
                raise ProviderApiError("openrouter", f"HTTP {resp.status_code}: {resp.text[:300]}", status_code=resp.status_code)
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
                    raise ProviderApiError("openrouter", "Rate limit exceeded (HTTP 429).", status_code=429, is_rate_limit=True)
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
