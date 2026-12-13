# Color Management (`rain.edit.color_management`)

`rain.edit.color_management` defines `ColorSpaceSpec` (supporting `Rec.709`, `sRGB`, `Rec.2020`, `Log-C`) and reports runtime availability via `get_color_management_status()`.

- **Current Host Status:** `PyOpenColorIO` is **not installed** on the development host, so OpenColorIO-based HDR mastering and ACES/OCIO config transforms are reported honestly as `UNVERIFIED` / `UNAVAILABLE`.
- **Active Working Space:** `Rec.709` SDR (`yuv420p`) via FFmpeg.
