# Bounded Self-Correction (`refinement_engine.py`)

**Version:** RAIN v0.12.0

## Refinement Loop

`run_bounded_refinement(project, insp_request, output_dir, max_iterations=2, ...)` executes a strictly bounded repair cycle:

1. Run baseline `RainInspector.inspect_output(insp_request)`.
2. Stop immediately if `passed_mandatory_gates` is `True` and no actionable defects remain.
3. For iteration `1..max_iterations`:
   - Build `RepairPlan` via `build_repair_plan(...)`.
   - Stop if no repair operations apply.
   - Execute `execute_repair_plan(...)` into `iter_{i}.mp4`.
   - Re-inspect candidate output.
   - Validate via `check_quality_regression(current, candidate)`:
     - If `regressed=True`, reject candidate, record rejection reason, and stop.
     - Otherwise accept candidate and advance `current_inspection`.
4. Return `FinalQualityReport` with full iteration history and provenance.
