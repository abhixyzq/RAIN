"""Advanced Color Grading, 3D CUBE LUT Validation/Generation, and Prompt-to-Grade Translation."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from rain.core.security import atomic_write_text, validate_local_path


class ColorGradeParams(BaseModel):
    """Creative color-grading parameters."""

    shadows_warmth: float = Field(default=0.0, ge=-1.0, le=1.0)
    highlights_warmth: float = Field(default=0.0, ge=-1.0, le=1.0)
    midtones_contrast: float = Field(default=1.0, ge=0.5, le=2.0)
    saturation: float = Field(default=1.0, ge=0.0, le=2.5)
    intensity: float = Field(default=1.0, ge=0.0, le=1.0)


def prompt_to_color_grade(direction: str) -> ColorGradeParams:
    """Translate natural-language grading direction into validated ColorGradeParams."""
    low = direction.lower()
    shadows = 0.0
    highlights = 0.0
    contrast = 1.05
    sat = 1.0

    if "warm" in low and "highlight" in low:
        highlights = 0.35
    if "cool" in low and "shadow" in low:
        shadows = -0.35
    if "warm" in low and "highlight" not in low and "shadow" not in low:
        highlights = 0.25
        shadows = 0.15
    if "cool" in low and "shadow" not in low:
        shadows = -0.25
        highlights = -0.15
    if "soft contrast" in low or "muted" in low:
        contrast = 0.90
        sat = 0.78
    if "dark" in low or "dramatic" in low:
        contrast = 1.22
        sat = 0.92
    if "natural" in low or "product" in low:
        contrast = 1.06
        sat = 1.05

    return ColorGradeParams(
        shadows_warmth=shadows,
        highlights_warmth=highlights,
        midtones_contrast=contrast,
        saturation=sat,
        intensity=0.85,
    )


def build_color_grade_filters(params: ColorGradeParams) -> list[str]:
    """Compile ColorGradeParams into FFmpeg colorbalance + eq filters."""
    k = params.intensity
    filters: list[str] = []
    if abs(params.shadows_warmth) > 1e-4 or abs(params.highlights_warmth) > 1e-4:
        rs = max(-1.0, min(1.0, params.shadows_warmth * 0.4 * k))
        bs = max(-1.0, min(1.0, -params.shadows_warmth * 0.4 * k))
        rh = max(-1.0, min(1.0, params.highlights_warmth * 0.4 * k))
        bh = max(-1.0, min(1.0, -params.highlights_warmth * 0.4 * k))
        filters.append(f"colorbalance=rs={rs:.4f}:bs={bs:.4f}:rh={rh:.4f}:bh={bh:.4f}")

    eff_contrast = 1.0 + (params.midtones_contrast - 1.0) * k
    eff_sat = 1.0 + (params.saturation - 1.0) * k
    if abs(eff_contrast - 1.0) > 1e-4 or abs(eff_sat - 1.0) > 1e-4:
        filters.append(f"eq=contrast={eff_contrast:.4f}:saturation={eff_sat:.4f}")
    return filters


def validate_cube_lut(lut_path: Path | str, approved_roots: list[Path] | None = None) -> Path:
    """Validate a 3D .cube LUT file safely (path traversal + header + dimensions)."""
    resolved = validate_local_path(lut_path, approved_roots=approved_roots, must_exist=True)
    if resolved.suffix.lower() != ".cube":
        raise ValueError(f"Unsupported LUT extension '{resolved.suffix}'; expected '.cube'.")

    size: int | None = None
    data_rows = 0
    for raw_line in resolved.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.upper().startswith("LUT_3D_SIZE"):
            parts = line.split()
            if len(parts) != 2 or not parts[1].isdigit():
                raise ValueError("Invalid LUT_3D_SIZE header.")
            size = int(parts[1])
            continue
        if line.upper().startswith(("TITLE", "DOMAIN_MIN", "DOMAIN_MAX")):
            continue
        parts = line.split()
        if len(parts) == 3:
            try:
                [float(p) for p in parts]
                data_rows += 1
            except ValueError as exc:
                raise ValueError(f"Invalid numeric RGB triplet in LUT: '{line}'") from exc

    if size is None or size < 2 or size > 65:
        raise ValueError("Missing or out-of-range LUT_3D_SIZE.")
    if data_rows != size**3:
        raise ValueError(f"LUT entry count mismatch: expected {size**3}, found {data_rows}.")
    return resolved


def generate_sample_cube_lut(output_path: Path, *, size: int = 9, warm_highlights: float = 0.08, cool_shadows: float = 0.06) -> Path:
    """Generate a mathematically defined 3D .cube LUT (teal-orange cinema look) for testing/demos."""
    lines = [
        f'TITLE "RAIN Sample Warm-Cool Cinema LUT"',
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    denom = float(size - 1)
    for b_i in range(size):
        for g_i in range(size):
            for r_i in range(size):
                r, g, b = r_i / denom, g_i / denom, b_i / denom
                lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
                # Cool shadows, warm highlights
                r_out = max(0.0, min(1.0, r + warm_highlights * lum - cool_shadows * (1.0 - lum) * 0.5))
                g_out = max(0.0, min(1.0, g))
                b_out = max(0.0, min(1.0, b + cool_shadows * (1.0 - lum) - warm_highlights * lum * 0.5))
                lines.append(f"{r_out:.6f} {g_out:.6f} {b_out:.6f}")
    return atomic_write_text(output_path.resolve(), "\n".join(lines) + "\n")
