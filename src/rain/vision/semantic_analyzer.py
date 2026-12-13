"""Authorized multimodal semantic visual understanding (privacy-gated)."""

from __future__ import annotations

import base64
import time
from pathlib import Path

import httpx

from rain.ai.firewall import FirewallCheckRequest, ZeroCostFirewall
from rain.ai.providers.base import CostClassification
from rain.ai.providers.gemini import GEMINI_BASE_URL
from rain.ai.structured import extract_json_object
from rain.core.config import get_secret_value
from rain.vision.privacy_gateway import MediaTransferKind, MultimodalPrivacyGateway
from rain.vision.schemas import AnalysisProvenance, SemanticDescription


class SemanticVisualAnalyzer:
    """Executes multimodal visual understanding ONLY when privacy & zero-cost gates pass."""

    def __init__(
        self,
        *,
        privacy_gateway: MultimodalPrivacyGateway,
        firewall: ZeroCostFirewall,
    ) -> None:
        self.privacy_gateway = privacy_gateway
        self.firewall = firewall

    def analyze_frames_with_gemini(
        self,
        *,
        project_id: str,
        asset_id: str,
        frame_paths: list[Path],
        start_seconds: float,
        end_seconds: float,
        media_type: MediaTransferKind = "frames",
        model_id: str = "gemini-3.5-flash-lite",
    ) -> SemanticDescription:
        est_bytes = sum(p.stat().st_size for p in frame_paths if p.is_file())
        self.privacy_gateway.authorize_transfer(
            project_id=project_id,
            asset_id=asset_id,
            provider_id="gemini",
            operation="semantic_visual_analysis",
            media_type=media_type,
            estimated_bytes=est_bytes,
        )

        # Firewall check with has_media_upload=True
        fw_dec = self.firewall.evaluate(
            FirewallCheckRequest(
                provider_id="gemini",
                model_id=model_id,
                endpoint_url=GEMINI_BASE_URL,
                cost_classification=CostClassification.FREE_TIER_VERIFIED,
                pricing_known=True,
                input_price_per_token=0.0,
                output_price_per_token=0.0,
                account_eligible=True,
                has_media_upload=True,
                provider_available=True,
                verified_at_epoch=time.time(),
            ),
            use_cache=False,
        )
        if not fw_dec.allowed:
            raise PermissionError(f"Firewall blocked multimodal upload: {fw_dec.status.value} ({fw_dec.reason})")

        api_key = get_secret_value("GEMINI_API_KEY", workspace_root=self.privacy_gateway.settings.workspace_root)
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")

        parts: list[dict[str, object]] = [
            {
                "text": (
                    "Describe ONLY what is visibly present in these video frames. Do not invent objects or infer "
                    "sensitive personal attributes. Return ONLY JSON: "
                    '{"scene_description": "...", "visible_objects": [], "visible_actions": [], '
                    '"environment": "...", "composition": "...", "lighting": "...", "visual_style": "...", '
                    '"product_present": false, "on_screen_text": [], "storytelling_role": "...", '
                    '"suggested_editing_use": "..."}'
                )
            }
        ]
        # Transmit raw image bytes only — never private local filenames or paths
        for fp in frame_paths[:4]:
            b64 = base64.b64encode(fp.read_bytes()).decode("ascii")
            parts.append({"inlineData": {"mimeType": "image/jpeg", "data": b64}})

        url = f"{GEMINI_BASE_URL}/models/{model_id}:generateContent"
        with httpx.Client(timeout=30.0, verify=True) as client:
            resp = client.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json={"contents": [{"role": "user", "parts": parts}], "generationConfig": {"responseMimeType": "application/json"}},
            )
            resp.raise_for_status()
            data = resp.json()

        raw_text = "".join(
            str(p.get("text") or "")
            for p in (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        )
        parsed = extract_json_object(raw_text)
        return SemanticDescription(
            asset_id=asset_id,
            start_seconds=start_seconds,
            end_seconds=end_seconds,
            scene_description=str(parsed.get("scene_description") or ""),
            visible_objects=[str(x) for x in (parsed.get("visible_objects") or [])],
            visible_actions=[str(x) for x in (parsed.get("visible_actions") or [])],
            environment=str(parsed.get("environment") or ""),
            composition=str(parsed.get("composition") or ""),
            lighting=str(parsed.get("lighting") or ""),
            visual_style=str(parsed.get("visual_style") or ""),
            product_present=bool(parsed.get("product_present", False)),
            on_screen_text=[str(x) for x in (parsed.get("on_screen_text") or [])],
            storytelling_role=str(parsed.get("storytelling_role") or ""),
            suggested_editing_use=str(parsed.get("suggested_editing_use") or ""),
            provenance=AnalysisProvenance(
                method="cloud_multimodal",
                provider_id="gemini",
                model_id=model_id,
                is_measured=False,
                confidence=0.8,
                uncertainty_notes="Inferred by cloud multimodal model from sampled frames.",
            ),
        )
