# DaVinci Resolve Free Interchange (`rain.bridge.resolve_interchange`)

`export_for_davinci_resolve(timeline, export_dir)` exports:

1. `main_timeline.otio` (OpenTimelineIO interchange)
2. `main_timeline.edl` (CMX 3600 EDL via `export_cmx3600_edl`)

- **Zero-Cost Policy:** Targets DaVinci Resolve Free without requiring DaVinci Resolve Studio scripting APIs.
- **Status:** `PARTIAL` — OTIO and CMX 3600 EDL file generation are `VERIFIED`; live import into DaVinci Resolve Free GUI is `UNVERIFIED` (not installed on host).
- **Documented Limitations:** Timing and source references transfer cleanly; RAIN-specific color grades, LUT paths, keyframes, and text overlays do not transfer automatically.
