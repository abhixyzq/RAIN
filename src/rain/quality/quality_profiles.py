"""Configurable Quality Profiles & Defect Definitions (Phase 12)."""

from __future__ import annotations

from rain.quality.schemas import QualityProfile

QUALITY_PROFILES: dict[str, QualityProfile] = {
    "product_ad": QualityProfile(
        profile_id="product_ad",
        duration_tolerance_sec=1.5,
        target_lufs=-14.0,
        lufs_tolerance=2.5,
        max_peak_dbfs=-0.3,
        max_black_frame_ratio=0.15,
        max_frozen_frame_ratio=0.45,
        min_sharpness_laplacian=10.0,
    ),
    "cinematic_montage": QualityProfile(
        profile_id="cinematic_montage",
        duration_tolerance_sec=2.0,
        target_lufs=-16.0,
        lufs_tolerance=3.0,
        max_peak_dbfs=-0.3,
        max_black_frame_ratio=0.25,  # allow intentional dark fades
        max_frozen_frame_ratio=0.50,
        min_sharpness_laplacian=6.0,
    ),
    "social_reel": QualityProfile(
        profile_id="social_reel",
        duration_tolerance_sec=1.0,
        target_lufs=-14.0,
        lufs_tolerance=2.0,
        max_peak_dbfs=-0.3,
        max_black_frame_ratio=0.10,
        max_frozen_frame_ratio=0.40,
        min_sharpness_laplacian=12.0,
    ),
}


def get_quality_profile(profile_id: str) -> QualityProfile:
    return QUALITY_PROFILES.get(profile_id, QUALITY_PROFILES["product_ad"])
