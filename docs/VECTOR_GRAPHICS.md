# Vector Graphics, Particles & Audio-Reactive Motion

- **Vector Shapes (`rain.motion.vector_shapes`):** Programmable `rect`, `rounded_rect`, `circle`, `ellipse`, `line`, `polygon`, `progress_bar`, plus sanitized SVG export (`sanitize_svg_content` blocks `<script>`, `<!ENTITY`, `on*=`, and `http://` external refs).
- **Particles (`rain.motion.particles`):** Bounded (`<= 500` particles), seeded deterministic `dust`, `sparks`, `confetti`, and `light_orbs`.
- **Audio-Reactive (`rain.motion.audio_reactive`):** `compute_beat_pulse` drives layer scale/opacity from Phase 08 measured `BeatEvent`s.
