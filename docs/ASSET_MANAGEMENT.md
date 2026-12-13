# RAIN — Media Asset Management

`rain.media.assets.AssetRegistry` persists media metadata and provenance in SQLite (`schema_migrations` version `1`):
- **Efficient Fingerprinting:** Uses `fast_fingerprint` (SHA-256 of file size + first 64 KB + last 64 KB) for fast duplicate detection, with optional full `content_sha256`.
- **Provenance & Lifecycle:** Tracks `imported` vs `generated` assets (`generated_assets` table for proxies, thumbnails, contact sheets, waveforms, renders), `project_assets` links, missing-media detection (`check_missing_assets()`), and `relink_asset()`.
