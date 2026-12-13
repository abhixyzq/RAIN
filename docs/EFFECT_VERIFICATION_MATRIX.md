# Phase 06 Effect & Capability Verification Matrix

| Capability | Module | Status | Notes / Observed Evidence |
| :--- | :--- | :--- | :--- |
| Effect Registry & Stack Lifecycle | `rain.edit.effects` | **VERIFIED** | 12 registered effects; attach/enable/reorder/serialize/restore tested. |
| Keyframe Engine & FFmpeg Expr | `rain.edit.keyframes` | **VERIFIED** | Linear, step, ease_in, ease_out, ease_in_out, bezier + `between(t,...)`. |
| Transitions (`xfade` / `acrossfade`) | `rain.edit.transitions` | **VERIFIED** | 15 mapped transitions; `wipe_left` & `cross_dissolve` rendered in 1080p demo. |
| Color Correction (`eq`, `colorbalance`) | `rain.edit.color_correction` | **VERIFIED** | Unit-tested + compiled in `effect_graph`. |
| Color Grading & 3D `.cube` LUT | `rain.edit.color_grading` | **VERIFIED** | Prompt-to-grade + generated `.cube` LUT rendered in `v1_pro_1080p.mp4`. |
| Color Scopes (Histogram/Waveform) | `rain.edit.color_scopes` | **VERIFIED** | OpenCV 32-bin scopes (`luma_mean=127.56` on demo frame). |
| Auto Color Matching | `rain.edit.color_matching` | **VERIFIED** | Frame-to-frame match (`brightness=0.1207` on demo frames). |
| Time Remapping (Speed/Reverse/Freeze) | `rain.edit.time_remap` | **VERIFIED** | `v3_reverse_freeze_720p.mp4` rendered (`2.0s`, `h264_qsv`). |
| 2-Pass VidStab Stabilization | `rain.edit.stabilization` | **VERIFIED** | `v1_stabilized.mp4` (`2.5s`, FFprobe status `valid`). |
| Multi-Layer Compositing / PiP / Aspect | `rain.edit.compositing` | **VERIFIED** | `16:9`, `9:16`, `1:1`, `21:9`, `4:5` presets; V2 PiP overlay rendered at `1080p`. |
| Text Overlays (English + Devanagari) | `rain.edit.text_overlay` | **VERIFIED** | `"RAIN नमस्ते"` rendered on `1080p` demo via `Nirmala.ttc`; `;` injection blocked. |
| Advanced Timeline Ops | `rain.timeline.operations` | **VERIFIED** | Ripple, roll, slip, slide, insert, overwrite, lift, extract, link/unlink, solo, snap. |
| Prompt-Based Effect Revisions | `rain.director.revision_engine` | **VERIFIED** | Transition swap + shadow cooling applied & re-rendered (`v2_pro_revised_1080p.mp4`). |
| OpenColorIO HDR Mastering | `rain.edit.color_management` | **UNVERIFIED** | `PyOpenColorIO` not installed on host; SDR `Rec.709` active. |
| Live MLT / Kdenlive GUI Playback | `rain.bridge.mlt_kdenlive` | **PARTIAL** | `.kdenlive` XML export `VERIFIED`; `melt`/`kdenlive` not installed (`UNVERIFIED`). |
| Live DaVinci Resolve Free Import | `rain.bridge.resolve_interchange` | **PARTIAL** | OTIO + CMX 3600 EDL export `VERIFIED`; Resolve Free not installed (`UNVERIFIED`). |
