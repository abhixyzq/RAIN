# VFX Architecture, Node Graph & Blender Gate (`rain.vfx`)

- **VFX Effects (`rain.vfx.visual_effects`):** Deterministic 2D `glow`, `bloom`, `gaussian_blur`, `vignette`, `film_grain`, `chromatic_aberration`, `pixelate`, and `distortion` (artistic approximations, not physical optical simulation).
- **Node Graph (`rain.vfx.node_graph`):** Typed `VFXGraph` DAG with topological execution and cycle detection.
- **Blender (`rain.vfx.blender_backend`):** `get_blender_status()` dynamically probes `blender` (`installed=false`, `status="BLOCKED"` on host). 3D rendering is never fabricated.
