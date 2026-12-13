# RAIN — Runtime Policy

## 1. Zero-Mandatory-Cost Guarantee
RAIN must execute all supported production features with **zero mandatory runtime cost**:
- **No Paid AI APIs:** No mandatory OpenAI, Anthropic, Google Gemini API, ElevenLabs, Runway, or Sora keys.
- **No Paid Subscriptions or Credits:** RAIN must remain 100% functional if all developer subscriptions expire.
- **No Paid Editing Software:** DaVinci Resolve Studio, Adobe Premiere Pro, and After Effects are never required.
- **No Mandatory Cloud Services:** All core workflows run locally. Optional free/existing hosting (e.g., Hostinger for a remote dashboard or metadata) must be strictly opt-in.

## 2. Development vs. Runtime Separation
- **Development Time:** Premium AI coding assistants (e.g., ChatGPT Pro, Codex, Gemini Pro, Google Antigravity) may be used for architecture, coding, debugging, and testing.
- **Runtime:** The shipped RAIN codebase must contain zero runtime calls to paid AI APIs unless explicitly configured by the user as an optional, non-default adapter—and even then, a free local fallback must exist.

## 3. Honesty & Transparency Rules
- Never silently downgrade quality or skip requested processing without informing the user.
- If a feature requires hardware not present on the host (e.g., 12+ GB NVIDIA VRAM for local text-to-video diffusion), report the exact limitation and suggest supported alternatives (e.g., stock/user footage editing, 2D motion graphics, or proxy workflows).
