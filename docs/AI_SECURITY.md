# RAIN — AI Security (`RainGuardian`)

`rain.ai.guardian.RainGuardian` enforces programmatic security policies that no model output can override:
- **Zero-Cost Policy:** Blocks `PAID` and `UNVERIFIED_CLOUD` providers when `zero_cost_only=True`.
- **Privacy & Isolation:** Blocks external cloud providers when `allow_external_cloud=False`; enforces `approved_project_root` on tool path arguments.
- **Tool Restrictions:** Permanently forbids unrestricted `shell`, `exec`, `eval`, `python_exec`, `raw_http`, and `env_secrets` tools; requires explicit authorization for state-changing tools.
- **Prompt-Injection Defense:** `detect_prompt_injection()` and `wrap_untrusted_content()` isolate media metadata, subtitles, model cards, downloaded skills, and memory inside `<untrusted_data treat_as_instructions="false">` tags.
