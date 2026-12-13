"""Quality Regression Guard & Candidate Comparator (Prevents Degrading Previously Valid Gates)."""

from __future__ import annotations

from rain.quality.schemas import QualityComparison, QualityInspectionResult, QualityRegression


def check_quality_regression(
    before: QualityInspectionResult,
    after: QualityInspectionResult,
) -> QualityRegression:
    """Reject repairs that break mandatory gates, introduce critical/high defects, or drop overall score."""
    reasons: list[str] = []
    if before.passed_mandatory_gates and not after.passed_mandatory_gates:
        reasons.append("Repair broke a previously passing mandatory gate.")

    before_crit = sum(1 for d in before.defects if d.severity in {"CRITICAL", "HIGH"})
    after_crit = sum(1 for d in after.defects if d.severity in {"CRITICAL", "HIGH"})
    if after_crit > before_crit:
        reasons.append(f"Repair introduced new CRITICAL/HIGH defects ({before_crit} -> {after_crit}).")

    if after.scorecard.overall_score + 1.0 < before.scorecard.overall_score:
        reasons.append(
            f"Overall quality score regressed ({before.scorecard.overall_score} -> {after.scorecard.overall_score})."
        )

    return QualityRegression(regressed=bool(reasons), reasons=reasons)


def compare_candidates(a: QualityInspectionResult, b: QualityInspectionResult) -> QualityComparison:
    """Compare two candidate inspection results without ranking an invalid output above a valid one."""
    if a.passed_mandatory_gates and not b.passed_mandatory_gates:
        return QualityComparison(
            winner_path=a.output_path,
            candidate_a_score=a.scorecard.overall_score,
            candidate_b_score=b.scorecard.overall_score,
            rationale="Candidate A passed all mandatory quality gates while Candidate B failed.",
        )
    if b.passed_mandatory_gates and not a.passed_mandatory_gates:
        return QualityComparison(
            winner_path=b.output_path,
            candidate_a_score=a.scorecard.overall_score,
            candidate_b_score=b.scorecard.overall_score,
            rationale="Candidate B passed all mandatory quality gates while Candidate A failed.",
        )
    winner = a if a.scorecard.overall_score >= b.scorecard.overall_score else b
    return QualityComparison(
        winner_path=winner.output_path,
        candidate_a_score=a.scorecard.overall_score,
        candidate_b_score=b.scorecard.overall_score,
        rationale=f"Selected highest overall quality scorecard ({winner.scorecard.overall_score}).",
    )
