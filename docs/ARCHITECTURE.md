# RAIN — System Architecture

## 1. Architectural Principles
1. **Local-First Execution:** AI inference, media probing, proxy generation, timeline assembly, and rendering run locally on the user's machine.
2. **Modular Adapter Pattern:** All AI models, media engines, and external NLE bridges sit behind typed Python interfaces so implementations can be swapped without rewriting core orchestration.
3. **Canonical Timeline Core:** RAIN maintains a single internal timeline schema (backed by Pydantic v2 and OpenTimelineIO) as the source of truth.
4. **Non-Destructive Media Handling:** Original source footage is strictly read-only. Proxies, intermediate caches, and renders live in isolated project directories.
5. **Bounded Autonomous Agents:** Specialized logical roles (Master Director, Script Writer, Footage Analyst, Timeline Editor, Colorist, Sound Engineer, Quality Inspector, etc.) share inference resources and produce validated, schema-checked plans with retry limits and execution budgets.

## 2. Long-Term Module Map

| Module | Package Path | Responsibility |
| :--- | :--- | :--- |
| **RAIN Core** | `rain.core` | Configuration, logging, schemas, security boundaries, orchestration |
| **RAIN System** | `rain.system` | Hardware detection, dependency probing, capability registry, execution profiles |
| **RAIN CLI** | `rain.cli` | Diagnostic CLI (`rain doctor`) and headless automation entrypoints |
| **RAIN Timeline** | `rain.timeline` | Canonical timeline model, OpenTimelineIO & MLT/Kdenlive adapters *(Phase 02+)* |
| **RAIN Vision** | `rain.vision` | Scene detection, CLIP/DINOv2 embeddings, SAM 2/Florence-2/MediaPipe *(Phase 03+)* |
| **RAIN Audio / Voice** | `rain.audio`, `rain.voice` | WhisperX/Faster-Whisper, Demucs, DeepFilterNet, Kokoro/Indic Parler-TTS *(Phase 04+)* |
| **RAIN Render** | `rain.render` | FFmpeg/QSV/VAAPI/NVENC render pipeline, proxy workflows *(Phase 02+)* |
| **RAIN Flow** | `rain.flow` | LangGraph-based bounded agent roles & plan validation *(Phase 05+)* |
| **RAIN Memory** | `rain.memory` | SQLite metadata + FAISS/ChromaDB semantic media & creative memory *(Phase 05+)* |
| **RAIN Sentinel** | `rain.sentinel` | Multimodal quality inspection, path/command validation, license/hash checks *(Phase 01+)* |
| **RAIN Studio / Bridge** | `rain.studio`, `rain.bridge` | FastAPI + React/Next.js workspace; DaVinci Resolve Free / Kdenlive / Hostinger bridges *(Phase 06+)* |

## 3. Phase 01 Architecture Decisions (Evidence-Based)
- **Python 3.11 + Pydantic v2:** Verified installed (`Python 3.11.9`); Pydantic v2 provides Rust-backed validation and MIT licensing.
- **FFmpeg 9.0.2 (`gyan.dev` full build) as Primary Media Engine:** Already installed on host with QSV (`libvpl`), D3D11VA, D3D12VA, OpenCL, Vulkan, `libsvtav1`, `libx264`, `libx265`, `libvidstab`, `libvmaf`, and `whisper` filter support.
- **OpenTimelineIO + Pure-Python MLT XML over Native SWIG MLT Bindings:** Native SWIG MLT Python bindings are fragile on Windows; OTIO has official Python 3.11 Windows wheels (Apache 2.0), and MLT/Kdenlive `.kdenlive` files can be generated cleanly in pure Python XML.
- **Intel OpenVINO + ONNX Runtime for Integrated GPU Host:** Host has Intel Core i5-1335U + Intel Iris Xe Graphics (no NVIDIA/CUDA). OpenVINO Execution Provider for ONNX Runtime natively accelerates inference on Intel Iris Xe on Windows.
