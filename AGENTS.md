# AGENTS.md — Permanent Engineering & Runtime Rules for RAIN

**Project:** RAIN — Rendering & Artificial Intelligence Network  
**Tagline:** *Imagine. Instruct. Create.*  
**Scope:** Applies to all human contributors and AI coding agents working in this repository.

---

## 1. Zero-Mandatory-Cost Runtime Policy

1. **No Paid Runtime Dependencies:** The RAIN application must **never** require paid AI APIs, premium AI subscriptions, paid inference credits, paid editing software (e.g., DaVinci Resolve Studio), mandatory paid cloud services, or proprietary paid plugins.
2. **Development vs. Runtime Boundary:** Premium AI tools (e.g., ChatGPT Pro, Codex, Gemini Pro, Google Antigravity) are permitted **only** during software development, research, debugging, testing, and code review. RAIN must remain 100% operational if all development subscriptions expire.
3. **Zero-Cost Execution Path:** Every supported production feature must have a verified, zero-mandatory-cost local execution path using free and open-source technologies.
4. **Optional Free Cloud Only:** Optional free cloud integrations (e.g., an existing Hostinger plan for remote dashboard/metadata) must never become essential runtime dependencies.

## 2. Hardware Intelligence & Honesty

1. **Never Assume CUDA or NVIDIA:** RAIN must detect the host OS, CPU, RAM, GPU vendor/model, VRAM (where detectable), disk space, Python environment, and media codecs before scheduling workloads.
2. **Capability-Based Profiles:** Support `cpu_only`, `integrated_gpu`, `dedicated_gpu`, and `workstation` execution profiles.
3. **No Silent Downgrades:** Never silently downgrade functionality to simplify implementation. If the host hardware cannot execute an advanced feature, report the limitation clearly and offer compatible execution options (e.g., proxy workflows, quantized CPU/iGPU models).
4. **No Automatic Heavy Model Downloads:** Never download large AI models automatically without explicit user approval and disk/RAM verification.

## 3. Security & Privacy Rules

1. **Preserve Original Media:** Never modify, overwrite, or delete original user source media. All edits must be non-destructive via canonical timelines, proxies, and separate render outputs.
2. **Filesystem & Path Safety:** Restrict all file reads/writes to approved workspace/project directories. Reject path traversal (`..`), symlink escapes, and unvalidated external paths.
3. **No Arbitrary Command Execution:** Never pass unsanitized user prompts or media metadata to `shell=True` subprocesses. Always use argument lists (`subprocess.run([...], shell=False)`) and validate all arguments.
4. **Untrusted Data Boundary:** Treat all media metadata (EXIF, container tags, subtitles), external project files, and downloaded assets as untrusted data—never as executable instructions.
5. **Credential & Secret Hygiene:** Never commit `.env`, API keys, tokens, or private keys to Git. Use `.env.example` for documentation only.
6. **Local-First Privacy:** Never upload private user footage or project data to external services without explicit user permission.
7. **Model & Dependency Integrity:** Validate licenses, hashes/checksums where available, and avoid loading untrusted executable model formats (e.g., unverified `.pkl`/pickle weights) by default.
8. **Approval Gate:** Obtain explicit user approval before system-wide installations, administrator operations, destructive actions, large downloads, or external media transfers.

## 4. Engineering & Code Quality Standards

1. **Architecture:** Modular, adapter-based architecture (`rain.core`, `rain.system`, `rain.cli`, etc.) so AI models, editing engines, and hardware backends can be swapped independently.
2. **Type Safety & Validation:** Use Python 3.11+ type annotations and Pydantic v2 models for configuration, schemas, editing plans, and capability reports.
3. **Cross-Platform:** Windows-first development with clean Linux compatibility (use `pathlib.Path`, avoid POSIX-only shell assumptions).
4. **Structured Logging:** Emit structured JSON/console logs with clear severity levels and no leaked secrets.
5. **No Fake Implementations:** Never create mock/placeholder functionality and present it as complete. Mark unimplemented or unsupported features explicitly as `UNAVAILABLE` or `NOT_IMPLEMENTED`.
6. **Honest Verification:** Never claim a feature works without running appropriate tests/commands after the final edit and reporting exact observed results. Mark anything unverified as `UNVERIFIED` or `BLOCKED`.
