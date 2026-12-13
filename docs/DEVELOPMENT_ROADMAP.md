# RAIN — Development Roadmap

| Phase | Name | Scope & Key Deliverables | Status |
| :--- | :--- | :--- | :--- |
| **Phase 01** | **Project Foundation & System Intelligence** | Directory structure, Git, `AGENTS.md`, `pyproject.toml`, Pydantic config, structured logging, hardware/OS/FFmpeg detection, capability registry, `rain doctor` CLI, unit tests, Phase 01 report. | **Complete** |
| **Phase 02** | **Canonical Timeline & Media Engine** | `rain.timeline` (Pydantic + OpenTimelineIO + undo/redo), `rain.media` (FFprobe scanner, SQLite asset registry, QSV/CPU proxy generator, thumbnails, waveforms), `rain.render` (FFmpeg render backend), extended CLI. | **Complete** |
| **Phase 03** | **AI Intelligence, Model Hub & Agents** | `rain.ai` (Unified `InferenceProvider`, Ollama, Hugging Face, Model Hub, resource-aware router, `RainGuardian`, Cortex, structured schemas, Tool Registry, Skills, Agent runner, Project Memory, Benchmarks, `rain ai` CLI). | **Complete (Infra)** |
| **Phase 03.2** | **Cloud AI Gateway & Zero-Cost Firewall** | `RainCloudGateway` (Groq, Gemini, OpenRouter), `ZeroCostFirewall`, `QuotaManager`, `PulseMonitor`, `InferenceCache`, `NexusOrchestrator`, live free-tier verification. | **Complete (Verified)** |
| **Phase 04** | **Footage & Cinematography Intelligence** | `rain.vision` (adaptive frame sampling, PySceneDetect, OpenCV quality & Farneback motion, cinematography, audio DSP, reference analysis, SQLite Footage Index, `MultimodalPrivacyGateway`, `AnalysisJobEngine`, `rain vision` CLI). | **Complete (Verified)** |
| **Phase 05** | **Autonomous Creative Director** | `rain.director` (multilingual intent, adaptable strategy ranking, storytelling, storyboard JSON/MD/HTML, pacing/continuity, capability compiler, controlled execution, prompt revisions, layered Critic, `rain director` CLI). | **Complete (Verified)** |
| **Phase 04** | **Audio & Voice Pipeline** | Faster-Whisper / WhisperX transcription & word-level timestamps, Librosa beat detection, FFmpeg loudness normalization (`loudnorm`) & auto-ducking, Kokoro / Indic Parler-TTS adapters. | Planned |
| **Phase 05** | **Autonomous Creative Agents & Memory** | Shared local LLM adapter (Ollama / llama.cpp GGUF), LangGraph bounded state machine, Master Director / Script Writer / Timeline Editor / Quality Inspector roles, SQLite + vector memory. | Planned |
| **Phase 06** | **RAIN Studio UI & External Bridges** | FastAPI local backend, React/Next.js timeline & prompt workspace, DaVinci Resolve Free / Kdenlive project bridge, optional Hostinger metadata/remote dashboard sync. | Planned |
