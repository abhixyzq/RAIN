"""Zero-Cost Procedural Asset Generator (Explicitly Labeled Procedural, Never Neural)."""

from __future__ import annotations

import time
from pathlib import Path

import cv2
import numpy as np

from rain.audio.sound_design import synthesize_procedural_sfx
from rain.core.security import validate_local_path
from rain.generate.asset_validator import validate_generated_image, validate_generated_video
from rain.generate.generation_gateway import GenerationFirewall
from rain.generate.schemas import (
    AssetQualityReport,
    GeneratedAsset,
    GenerationCostReport,
    GenerationProvenance,
    GenerationRequest,
    GenerationResult,
)
from rain.media.assets import compute_full_sha256
from rain.motion.motion_render import render_motion_composition
from rain.motion.schemas import (
    AnimationExpression,
    GraphicsStyle,
    MotionComposition,
    MotionEffect,
    ParticleEmitter,
    RenderSpecification,
    ShapeLayer,
)


def _render_procedural_studio_image(
    output_path: Path,
    *,
    width: int,
    height: int,
    primary_rgb: tuple[int, int, int],
    accent_rgb: tuple[int, int, int],
    seed: int,
) -> Path:
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:height, 0:width]
    cx, cy = width * 0.5, height * 0.42
    dist = np.sqrt(((xx - cx) / max(1.0, width * 0.55)) ** 2 + ((yy - cy) / max(1.0, height * 0.55)) ** 2)
    radial = np.clip(1.0 - dist, 0.0, 1.0)[..., None]

    base = np.array(primary_rgb, dtype=np.float32)[None, None, :]
    acc = np.array(accent_rgb, dtype=np.float32)[None, None, :]
    img_rgb = base * (0.45 + 0.55 * radial) + acc * (0.35 * (radial ** 2))

    # Subtle studio grain
    grain = rng.normal(0.0, 2.5, (height, width, 1)).astype(np.float32)
    img_rgb = np.clip(img_rgb + grain, 0, 255).astype(np.uint8)
    img_bgr = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2BGR)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(output_path), img_bgr)
    return output_path


def execute_generation_request(
    request: GenerationRequest,
    output_path: Path | str,
    *,
    firewall: GenerationFirewall | None = None,
) -> GenerationResult:
    """Execute a generation request through ZeroCostFirewall (fails closed for blocked neural models)."""
    fw = firewall or GenerationFirewall()
    t0 = time.perf_counter()
    prov, cost = fw.authorize(request)
    if not cost.allowed or prov is None:
        return GenerationResult(
            request_id=request.request_id,
            job_id=f"job_{request.request_id}",
            status="BLOCKED",
            cost=cost,
            latency_seconds=round(time.perf_counter() - t0, 3),
            error=cost.reason,
        )

    out_p = validate_local_path(output_path)
    out_p.parent.mkdir(parents=True, exist_ok=True)

    if request.image_spec is not None:
        sp = request.image_spec
        _render_procedural_studio_image(
            out_p,
            width=sp.width,
            height=sp.height,
            primary_rgb=sp.primary_rgb,
            accent_rgb=sp.accent_rgb,
            seed=sp.seed,
        )
        qual = validate_generated_image(out_p)
        prompt_str = sp.prompt
        seed_val = sp.seed
    elif request.video_spec is not None:
        vp = request.video_spec
        comp = MotionComposition(
            name="ProceduralBg",
            width=vp.width,
            height=vp.height,
            fps=vp.fps,
            duration_seconds=vp.duration_seconds,
            transparent_bg=False,
            background_rgba=(vp.primary_rgb[0], vp.primary_rgb[1], vp.primary_rgb[2], 255),
            layers=[
                ShapeLayer(
                    name="Spotlight",
                    shape_type="circle",
                    x=vp.width / 2.0,
                    y=vp.height * 0.45,
                    width=vp.width * 0.5,
                    height=vp.width * 0.5,
                    style=GraphicsStyle(fill_rgba=(vp.accent_rgb[0], vp.accent_rgb[1], vp.accent_rgb[2], 65)),
                    expressions=[AnimationExpression(property_name="x", expression=f"{vp.width/2.0} + 60 * sin(0.6 * t)", seed=vp.seed)],
                    effects=[MotionEffect(effect_type="glow", intensity=1.0)],
                    order=0,
                ),
                ParticleEmitter(
                    name="AmbientParticles",
                    particle_style="light_orbs",
                    max_particles=max(1, vp.particle_count),
                    seed=vp.seed,
                    order=1,
                ),
            ],
        )
        render_motion_composition(comp, RenderSpecification(output_path=str(out_p), format="mp4", use_qsv=True))
        qual = validate_generated_video(out_p)
        prompt_str = vp.prompt
        seed_val = vp.seed
    elif request.audio_spec is not None:
        ap = request.audio_spec
        synthesize_procedural_sfx(ap.kind, out_p, duration_sec=ap.duration_seconds, sample_rate=ap.sample_rate)
        qual = AssetQualityReport(valid=out_p.is_file(), duration_seconds=ap.duration_seconds)
        prompt_str = ap.prompt
        seed_val = None
    else:
        return GenerationResult(
            request_id=request.request_id,
            job_id=f"job_{request.request_id}",
            status="FAILED",
            cost=cost,
            error="No ImageGenerationSpec, VideoGenerationSpec, or AudioGenerationSpec provided.",
        )

    sha = compute_full_sha256(out_p)
    provenance = GenerationProvenance(
        asset_id=f"gen_{request.request_id}",
        media_origin="procedural_generated",
        provider_id=prov.provider_id,
        model_id=prov.provider_id,
        prompt=prompt_str,
        reference_asset_ids=[r.asset_id for r in request.references],
        seed=seed_val,
        file_sha256=sha,
        license=prov.software_license,
        reported_cost_usd=0.0,
    )
    asset = GeneratedAsset(
        project_id=request.project_id,
        file_path=str(out_p),
        modality=request.modality,
        provenance=provenance,
        quality=qual,
    )
    return GenerationResult(
        request_id=request.request_id,
        job_id=f"job_{request.request_id}",
        status="COMPLETED" if qual.valid else "FAILED",
        asset=asset,
        cost=cost,
        latency_seconds=round(time.perf_counter() - t0, 3),
    )
