# RAIN Generative AI Architecture (`rain.generate`) — v0.10.0

`rain.generate` provides an extensible, zero-cost-enforced asset generation subsystem (`GenerationProviderRegistry`, `GenerationFirewall`, `compile_generation_prompt`, `execute_generation_request`, `GenerationJobManager`, `GenerationCache`, `check_reference_consistency`, `enhance_image_classical`, `interpolate_frames_blend`, and `comfyui_adapter`).

- **Verified Local Execution:** Procedural studio image/video/audio generation (`media_origin="procedural_generated"`), classical Lanczos enhancement, and linear frame blending.
- **Blocked / Hardware-Gated Neural Models:** `flux1_schnell_local`, `sdxl_turbo_local`, `wan21_t2v_1_3b`, `realesrgan_x4`, `rife_v4`, `audiocraft_musicgen_small`, and `comfyui_local_api`.
