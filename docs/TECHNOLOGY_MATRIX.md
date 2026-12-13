# RAIN — Technology Matrix

Evaluation of candidate technologies based on verified compatibility, Windows/Linux support, licensing, and hardware fit on the current host (Windows 11, Intel Core i5-1335U, Intel Iris Xe, 15.69 GB RAM, no CUDA).

| Domain | Technology | License | Status / Decision | Justification |
| :--- | :--- | :--- | :--- | :--- |
| **Core** | Python 3.11 | PSF | **Selected (Installed)** | Installed (`3.11.9`); broad AI/media ecosystem support. |
| **Core** | Pydantic v2 | MIT | **Selected (Phase 01)** | Rust-backed validation, Python 3.11 native, FastAPI compatible. |
| **Core** | FastAPI | MIT | **Selected (Phase 06)** | Lightweight local API server for RAIN Studio UI. |
| **Core** | OpenTimelineIO | Apache-2.0 | **Selected (Installed 0.18.1)** | Official Python 3.11 Windows wheels; canonical NLE timeline interchange. |
| **Core** | SQLite | Public Domain | **Selected (Phase 02 Active)** | Zero-config local project & media asset registry (`rain.media.assets`). |
| **Core** | PostgreSQL | PostgreSQL | **Optional** | Only for multi-user/server deployments; not required locally. |
| **Video** | FFmpeg / FFprobe | GPLv3 (full build) | **Selected (Installed)** | Installed (`9.0.2-full_build`); supports QSV, D3D11VA, `xfade`, `acrossfade`, `lut3d`, `vidstabdetect`/`vidstabtransform`, `drawtext`, `loudnorm`, `blend`, `reverse`, `atempo`. |
| **Video** | Kdenlive / MLT XML | GPLv3 / LGPLv2.1 | **Implemented (`rain.bridge.mlt_kdenlive`)** | Generates `.kdenlive` MLT XML in pure Python without fragile Windows SWIG bindings; `melt`/`kdenlive` binaries not installed on host (GUI launch `UNVERIFIED`). |
| **Video** | PySceneDetect | BSD-3-Clause | **Selected (Phase 03)** | Lightweight CPU scene boundary detection. |
| **Video** | DaVinci Resolve Free | Proprietary (Free) | **Implemented (`rain.bridge.resolve_interchange`)** | Exports OTIO + CMX 3600 EDL for DaVinci Resolve Free; never assumes Studio-only scripting or codecs. |
| **Video** | OpenColorIO (OCIO) | BSD-3-Clause | **Optional (`UNVERIFIED` on host)** | Pure-Python Rec.709 / sRGB / Rec.2020 color-space spec active; `PyOpenColorIO` not installed on host. |
| **Video** | Blender / Blender API | GPLv3 | **Optional (Phase 06)** | 3D motion graphics/VFX when installed; not currently installed on host. |
| **AI Runtime** | ONNX Runtime + OpenVINO | MIT / Apache-2.0 | **Approval-Gated (`BLOCKED` on host)** | Not yet installed on host; `VisualModelRegistry` keeps ONNX CV models (`RT-DETR`, `Grounding DINO`, `SAM 2.1`, `Depth Anything V2`, `RVM`) `BLOCKED` until approved. |
| **Vision** | OpenCV (`cv2`) + NumPy | Apache-2.0 / BSD | **Selected (Installed & Verified)** | Powers Phase 07 classical detection, MOT, LK optical flow, ORB+RANSAC planar tracking, GrabCut/ChromaKey, rotoscoping, and Telea inpainting offline. |
| **AI Runtime** | Ollama / llama.cpp (GGUF) | MIT | **Selected (Provider Implemented)** | Local LLM inference via `rain.ai.providers.ollama`; runtime not yet installed on host. |
| **AI Runtime** | huggingface_hub | Apache-2.0 | **Selected (Installed 0.36.2)** | Anonymous metadata/license inspection and approval-gated GGUF/safetensors downloads. |
| **AI Runtime** | LangGraph | MIT | **Deferred (Optional)** | Replaced in Phase 03 core by lightweight independent `ControlledAgentRunner`. |
| **AI Runtime** | FAISS | MIT | **Selected (Phase 03/05)** | Fast local vector similarity search for semantic footage retrieval. |
| **Audio** | Faster-Whisper / WhisperX | MIT / BSD-4 | **Approval-Gated (`BLOCKED` on host)** | Not yet installed on host; `VoiceRegistry` keeps local STT `BLOCKED` until approved. |
| **Audio** | FFmpeg 9.0.2 Audio DSP + SciPy/NumPy | GPLv3 / BSD | **Selected (Installed & Verified)** | Powers Phase 08 signal analysis, restoration, beat detection, mixing, ducking, mastering, and subtitle burn-in offline. |
| **Audio** | Kokoro / Indic Parler-TTS / Piper | Apache-2.0 / MIT | **Approval-Gated (`BLOCKED` on host)** | Registered in `VoiceRegistry` with licenses/sizes; requires explicit user approval before weight download. |
| **Generative** | FLUX.1 / SDXL / Wan / AudioCraft | Various | **Hardware-Gated (`UNSUPPORTED_HARDWARE` / `BLOCKED`)** | Registered in `GenerationProviderRegistry`; requires 6–12+ GB VRAM / weights approval; never faked. |
| **Generative** | RAIN Procedural + OpenCV Classical | MIT / Apache-2.0 | **Selected (Installed & Verified)** | Powers Phase 10 procedural studio backgrounds, animated spotlight/particle videos, ambient/SFX audio, and classical upscaling/blending at `$0.00`. |
| **Motion** | Pillow (`PIL`) + OpenCV + FFmpeg | HPND / Apache-2.0 / GPLv3 | **Selected (Installed & Verified)** | Powers Phase 09 layered RGBA motion compositions, kinetic typography (`Nirmala.ttc`), vector shapes, particles, and 2D VFX (`raqm` HarfBuzz `false` on host). |
| **3D / VFX** | Blender / Blender API | GPLv3 | **Approval-Gated (`BLOCKED` on host)** | `blender` not installed on host; `Scene3DSpec` contract ready, execution `BLOCKED`. |
| **Quality** | FFmpeg `ssim` / `psnr` / `ebur128` + OpenCV Streaming | GPLv3 / Apache-2.0 | **Selected (Installed & Verified)** | Powers Phase 12 deterministic quality inspection, full-reference SSIM/PSNR, EBU R128 loudness, bounded repair, and regression guarding (`$0.00`). |
| **Quality AI** | Groq Free-Tier Metadata Review (`RainCloudGateway`) | Provider ToS (Free Tier) | **Selected (Metadata-Only)** | `AI_TEXT_REVIEW` verified via `groq/allam-2-7b` (`$0.00`); `MULTIMODAL_CLOUD_VISUAL_REVIEW` remains `BLOCKED` by `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`. |
