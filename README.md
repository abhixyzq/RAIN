# RAIN — Rendering & Artificial Intelligence Network

**Imagine. Instruct. Create.**

RAIN is an autonomous, local-first, zero-mandatory-cost AI video production and editing studio. It is designed to understand natural language instructions, analyze raw footage, make structured creative decisions, and produce professionally edited videos with editable, non-destructive timelines.

> **Current Status:** Phase 09 (v0.9.0) — Motion Graphics (`rain.motion`), 10 Easing Modes, AST-Safe Procedural Animation, English/Hindi Kinetic Typography, Vector Shapes & SVG Sanitizer, Seeded Particles, Audio-Reactive Graphics, VFX Node Graph (`rain.vfx`), Transparent Alpha MOV, Targeted Revisions, and Approval-Gated Blender 3D Backend.

---

## Key Principles

- **Zero Mandatory Runtime Cost:** Built strictly on free and open-source technologies. No paid AI APIs, subscriptions, or proprietary editing software required at runtime.
- **Local-First & Privacy-Preserving:** Media analysis, timeline editing, and rendering run on your local machine. Original source footage is never modified.
- **Hardware-Aware Execution:** Automatically detects CPU, RAM, GPU (Intel/AMD/NVIDIA/CPU-only), FFmpeg codecs, and acceleration backends to select a compatible execution profile.
- **Modular & Replaceable:** Adapter-based design across core intelligence, timeline (`OpenTimelineIO`), media processing (`FFmpeg`/`FFprobe`), and AI runtimes (`OpenVINO`, `ONNX Runtime`, `llama.cpp`, `Ollama`).

---

## Phase 01 Capabilities

- **Validated Configuration (`rain.core.config`):** Pydantic v2 settings with `.env` loading, environment variable overrides, and path-traversal protection.
- **Structured Logging (`rain.core.logging`):** JSON and human-readable console/file logging.
- **System & Hardware Intelligence (`rain.system.hardware`):** Cross-platform detection of OS, CPU model/cores, physical & available RAM, GPU vendor/model/VRAM, disk space, and Python runtime.
- **Dependency Availability (`rain.system.dependencies`):** Probes for `ffmpeg`, `ffprobe`, `git`, `node`, `docker`, `ollama`, `blender`, `kdenlive`, `melt`, and Python packages (`pydantic`, `opentimelineio`, `openvino`, `onnxruntime`, `fastapi`, etc.).
- **Capability Registry (`rain.system.capabilities`):** Maps detected hardware and dependencies into concrete execution profiles (`cpu_only`, `integrated_gpu`, `dedicated_gpu`, `workstation`) and reports supported vs. unsupported features honestly.
- **Diagnostic CLI (`rain`):** Run `rain doctor` (or `python -m rain.cli.main doctor`) for a full system, hardware, dependency, and capability report.

---

## Quick Start (Phase 01)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install RAIN in editable mode with dev dependencies
pip install -e ".[dev]"

# 3. Run diagnostics
rain doctor
rain doctor --json

# 4. Run automated tests
pytest
```

---

## Documentation

- [AGENTS.md](AGENTS.md) — Permanent engineering, security, and zero-cost runtime rules
- [Project Vision](docs/PROJECT_VISION.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Development Roadmap](docs/DEVELOPMENT_ROADMAP.md)
- [Runtime Policy](docs/RUNTIME_POLICY.md)
- [Technology Matrix](docs/TECHNOLOGY_MATRIX.md)
- [Hardware Strategy](docs/HARDWARE_STRATEGY.md)
- [Security Policy](docs/SECURITY_POLICY.md)
- [License Register](docs/LICENSE_REGISTER.md)
- [Testing Strategy](docs/TESTING_STRATEGY.md)
- [Phase 01 Report](docs/PHASE_01_REPORT.md)
