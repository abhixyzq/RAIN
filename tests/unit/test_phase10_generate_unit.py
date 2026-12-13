"""Unit tests for Phase 10 Generative Infrastructure (Registry, Firewall, Jobs, Cache, ComfyUI, Consistency)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from rain.generate.comfyui_adapter import get_comfyui_status, validate_comfyui_workflow
from rain.generate.frame_interpolation import interpolate_frames_blend
from rain.generate.generation_gateway import GenerationFirewall
from rain.generate.generation_jobs import GenerationCache, GenerationJobManager
from rain.generate.image_enhancement import enhance_image_classical
from rain.generate.procedural_provider import execute_generation_request
from rain.generate.prompt_compiler import compile_generation_prompt
from rain.generate.provider_registry import GenerationProviderRegistry
from rain.generate.reference_engine import check_reference_consistency
from rain.generate.schemas import (
    EnhancementRequest,
    GenerationConstraints,
    GenerationProvenance,
    GenerationRequest,
)


def test_registry_firewall_and_blocked_neural_providers(tmp_path: Path) -> None:
    reg = GenerationProviderRegistry(models_root=tmp_path / "models")
    assert reg.get_provider("rain_procedural_visual").status == "VERIFIED"
    assert reg.get_provider("flux1_schnell_local").status == "UNSUPPORTED_HARDWARE"
    assert reg.get_provider("realesrgan_x4").status == "BLOCKED"
    assert reg.get_provider("sdxl_turbo_local").commercial_use_allowed is False

    fw = GenerationFirewall(reg)
    paid_req = GenerationRequest(
        project_id="p1",
        modality="TEXT_TO_IMAGE",
        constraints=GenerationConstraints(allow_paid=True),
    )
    _, paid_cost = fw.authorize(paid_req)
    assert paid_cost.allowed is False and paid_cost.classification == "PAID_MODEL_BLOCKED"

    # Explicit request to blocked neural provider fails closed
    flux_req = GenerationRequest(project_id="p1", modality="TEXT_TO_IMAGE", provider_id="flux1_schnell_local")
    res = execute_generation_request(flux_req, tmp_path / "flux.png", firewall=fw)
    assert res.status == "BLOCKED"


def test_jobs_cache_comfyui_security_consistency_and_enhance(tmp_path: Path) -> None:
    jm = GenerationJobManager()
    job = jm.create_job("p1", "BACKGROUND_GENERATION")
    assert job.state == "PENDING"
    jm.cancel_job(job.job_id)
    assert jm.get_job(job.job_id).state == "CANCELLED"

    # ComfyUI gate & untrusted node rejection
    assert get_comfyui_status(port=59999)["status"] == "BLOCKED"
    errs = validate_comfyui_workflow({"1": {"class_type": "PythonExec"}, "2": {"class_type": "KSampler"}})
    assert len(errs) == 1

    # Reference consistency & classical enhancement
    ref = tmp_path / "ref.png"
    tgt = tmp_path / "tgt.png"
    img = np.full((64, 64, 3), (40, 120, 200), dtype=np.uint8)
    cv2.rectangle(img, (16, 16), (48, 48), (200, 180, 60), -1)
    cv2.imwrite(str(ref), img)
    cv2.imwrite(str(tgt), img)
    cp = check_reference_consistency(ref, tgt, reference_asset_id="prod1")
    assert cp.passed is True and cp.histogram_similarity > 0.9

    up = enhance_image_classical(EnhancementRequest(input_path=str(ref), output_path=str(tmp_path / "up.png"), scale_factor=2))
    assert cv2.imread(str(up)).shape[:2] == (128, 128)

    # Frame blend interpolation
    vid = tmp_path / "v.mp4"
    w = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (64, 64))
    for _ in range(4):
        w.write(img)
    w.release()
    blended = interpolate_frames_blend(vid, tmp_path / "v_2x.mp4")
    assert blended.is_file()

    # Cache isolation
    gc = GenerationCache(tmp_path / "gcache.db")
    prov = GenerationProvenance(
        asset_id="a1",
        media_origin="procedural_generated",
        provider_id="rain_procedural_visual",
        model_id="rain_procedural_visual",
        prompt="warm gold",
        file_sha256="abc",
        license="MIT",
    )
    gc.put(project_id="p1", cache_key="k1", output_path=str(ref), provenance=prov)
    assert gc.get(project_id="p1", cache_key="k1") is not None
    assert gc.get(project_id="p2", cache_key="k1") is None
