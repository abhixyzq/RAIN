# RAIN — Timeline Interchange (OpenTimelineIO)

`rain.timeline.otio_adapter` integrates `opentimelineio` (Apache-2.0) for NLE timeline interchange:
- **Supported Round-Trip:** Timeline frame rate/resolution, video & audio tracks, gaps, clips with `ExternalReference` media URLs, exact `source_range` timing, track mute/lock/visibility, and timeline markers.
- **Documented Limitations:** RAIN-specific effects, keyframes, and non-1.0 playback speeds are preserved in OTIO `metadata["rain"]` and generate explicit conversion warnings, as external editors (Kdenlive, DaVinci Resolve Free) may not interpret custom RAIN effect nodes natively.
