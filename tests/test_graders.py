"""Tests for the rubric-based grading engine."""
import pytest

from incident_env.server.graders import grade_diagnosis
from incident_env.server.tasks.easy_db_timeout import get_task as get_easy
from incident_env.server.tasks.medium_config_drift import get_task as get_medium
from incident_env.server.tasks.hard_phantom_deploy import get_task as get_hard


class TestScoreClamping:
    """Scores must be strictly in (0, 1) — never exactly 0.0 or 1.0."""

    def test_empty_diagnosis_above_zero(self):
        task = get_easy()
        score = grade_diagnosis({"root_cause": "", "affected_services": [], "severity": "", "remediation": ""}, task, set())
        assert score > 0.0
        assert score == 0.01

    def test_perfect_diagnosis_below_one(self):
        task = get_easy()
        score = grade_diagnosis(
            {"root_cause": "port 5433 misconfigured", "affected_services": ["user-service", "postgres-db", "api-gateway"], "severity": "critical", "remediation": "fix port 5432 config change"},
            task, {"user-service", "postgres-db", "api-gateway"},
        )
        assert score < 1.0
        assert score == 0.99


class TestCoverageGate:
    """Agent must investigate services to get full credit."""

    def test_no_investigation_reduces_score(self):
        task = get_easy()
        diagnosis = {"root_cause": "port 5433 wrong", "affected_services": ["user-service"], "severity": "high", "remediation": "fix port 5432"}

        score_no_inv = grade_diagnosis(diagnosis, task, investigated_services=set())
        score_full_inv = grade_diagnosis(diagnosis, task, investigated_services={"user-service", "postgres-db"})

        assert score_no_inv < score_full_inv, "Coverage gate should reduce score without investigation"

    def test_partial_investigation_partial_credit(self):
        task = get_easy()
        diagnosis = {"root_cause": "port 5433 wrong", "affected_services": ["user-service"], "severity": "high", "remediation": "fix port 5432"}

        score_none = grade_diagnosis(diagnosis, task, set())
        score_partial = grade_diagnosis(diagnosis, task, {"user-service"})
        score_full = grade_diagnosis(diagnosis, task, {"user-service", "postgres-db"})

        assert score_none <= score_partial <= score_full


class TestFalsePositivePenalty:
    """Listing red herrings as affected should deduct points."""

    def test_red_herring_penalty_medium(self):
        task = get_medium()
        base = {"root_cause": "replica lag", "affected_services": ["postgres-replica"], "severity": "high", "remediation": "fix replication"}
        with_rh = {"root_cause": "replica lag", "affected_services": ["postgres-replica", "elasticsearch"], "severity": "high", "remediation": "fix replication"}

        score_clean = grade_diagnosis(base, task, {"postgres-replica"})
        score_rh = grade_diagnosis(with_rh, task, {"postgres-replica"})

        assert score_rh < score_clean, "Listing red herring should reduce score"

    def test_red_herring_penalty_hard(self):
        task = get_hard()
        base = {"root_cause": "rollback timed out node-2", "affected_services": ["node-2", "deployment-service"], "severity": "critical", "remediation": "redeploy node-2"}
        with_rh = {"root_cause": "rollback timed out node-2", "affected_services": ["node-2", "payment-service", "node-3"], "severity": "critical", "remediation": "redeploy node-2"}

        score_clean = grade_diagnosis(base, task, {"node-2", "deployment-service"})
        score_rh = grade_diagnosis(with_rh, task, {"node-2", "deployment-service"})

        assert score_rh < score_clean, "Two red herrings should deduct more"


class TestRubricWeights:
    """All task rubric weights must sum to 1.0."""

    @pytest.mark.parametrize("get_task", [get_easy, get_medium, get_hard])
    def test_weights_sum_to_one(self, get_task):
        task = get_task()
        total = sum(item.weight for item in task.grading_rubric)
        assert abs(total - 1.0) < 0.01, f"Rubric weights sum to {total}, expected 1.0"


class TestDifficultyProgression:
    """Harder tasks should yield lower scores for the same generic diagnosis."""

    def test_generic_diagnosis_scores_decrease(self):
        generic = {"root_cause": "something broke", "affected_services": ["unknown"], "severity": "high", "remediation": "fix it"}
        easy_score = grade_diagnosis(generic, get_easy(), set())
        medium_score = grade_diagnosis(generic, get_medium(), set())
        hard_score = grade_diagnosis(generic, get_hard(), set())

        assert easy_score >= medium_score, "Easy should score >= medium for generic diagnosis"
        assert medium_score >= hard_score, "Medium should score >= hard for generic diagnosis"
