# RAIN — Media Transfer Policy

`rain.vision.privacy_gateway.MultimodalPrivacyGateway` enforces:
- Default-deny (`RAIN_ALLOW_EXTERNAL_MEDIA_UPLOAD=false`).
- Scoped `MediaTransferScope` grants bound to `(project_id, asset_id, provider_id, operation, media_type, max_transfer_bytes, expires_at_epoch, user_confirmed=True)`.
- Authorizing `frames` never authorizes `proxy_video` or `audio_chunk`.
- `build_preview()` discloses item count, bytes, duration, and provider data-use terms before transfer.
