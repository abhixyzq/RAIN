# AI Creative Review (`AI_CREATIVE_REVIEW.md`)

**Version:** RAIN v0.12.0

## Privacy-Preserving Metadata Review

When `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false` (default), RAIN **never** uploads raw video frames, images, or audio files to cloud APIs.

Instead, `run_ai_metadata_review(inspection, gateway=gw, candidates=[...])` sends **only** sanitized structured inspection metadata (`scorecard`, `defects`, `requirements`) to verified free-tier cloud text models via `RainCloudGateway`.

- **Honest Capability Classification:**
  - `AI_TEXT_REVIEW` (structured metadata): `VERIFIED` via free-tier cloud text inference (`$0.00`).
  - `MULTIMODAL_CLOUD_VISUAL_REVIEW`: `BLOCKED` by `RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`.
