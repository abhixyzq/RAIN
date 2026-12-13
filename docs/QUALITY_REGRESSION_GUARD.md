# Quality Regression Guard (`regression_guard.py`)

**Version:** RAIN v0.12.0

## Regression Rules

`check_quality_regression(before, after)` rejects any repair candidate that:

1. Breaks a previously passing mandatory quality gate (`before.passed_mandatory_gates and not after.passed_mandatory_gates`).
2. Introduces new `CRITICAL` or `HIGH` defects (`after_crit > before_crit`).
3. Drops `scorecard.overall_score` by more than `1.0` point.

`compare_candidates(a, b)` enforces gate-first ranking so an invalid candidate never outranks a valid one.
