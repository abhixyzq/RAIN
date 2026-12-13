# Subject-Aware Reframing (`rain.visual.subject_reframing`)

`build_subject_reframing_plan` converts real `ObjectTrack` trajectories into smoothed (`smoothing_alpha`) dynamic crop windows (`ReframingCropFrame`) for `9:16`, `1:1`, `4:5`, `16:9`, and `21:9` (`center` or `rule_of_thirds` with headroom), explicitly recording `tracking_loss_frames` when fallback is used.
