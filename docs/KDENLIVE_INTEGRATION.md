# Kdenlive Integration (`rain.bridge.mlt_kdenlive`)

`export_mlt_kdenlive_xml` writes `.kdenlive` project files compatible with Kdenlive's MLT XML structure (video/audio tracks, clip in/out timings, source paths).

- **Status:** `PARTIAL` — `.kdenlive` file export is `VERIFIED`; opening in the Kdenlive desktop application is `UNVERIFIED` because `kdenlive` is not installed on the current host.
- **Limitation:** RAIN-specific parametric grades, keyframed zoom expressions, and `.cube` LUT effects are not automatically translated into Kdenlive MLT filter XML.
