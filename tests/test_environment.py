"""Tests for the core IncidentEnvironment."""
import pytest

from incident_env.server.environment import IncidentEnvironment
from incident_env.models import IncidentAction


@pytest.fixture
def env():
    return IncidentEnvironment()


class TestReset:
    """reset() should produce a clean initial observation."""

    def test_reset_returns_observation(self, env):
        obs = env.reset(task_id="easy_db_timeout")
        assert obs.task_id == "easy_db_timeout"
        assert obs.done is False
        assert 0 < obs.reward < 1  # Clamped to strict (0, 1)
        assert obs.step_number == 0
        assert len(obs.active_alerts) > 0
        assert len(obs.available_commands) > 0

    def test_reset_clears_state(self, env):
        env.reset(task_id="easy_db_timeout")
        env.step(IncidentAction(command='list_services()'))
        # Reset should clear step count
        obs = env.reset(task_id="easy_db_timeout")
        assert obs.step_number == 0

    def test_reset_different_tasks(self, env):
        obs1 = env.reset(task_id="easy_db_timeout")
        assert obs1.max_steps == 20
        obs2 = env.reset(task_id="medium_config_drift")
        assert obs2.max_steps == 35
        obs3 = env.reset(task_id="hard_phantom_deploy")
        assert obs3.max_steps == 50


class TestStep:
    """step() should process commands and return results."""

    def test_step_valid_command(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(command='list_services()'))
        assert obs.done is False
        assert obs.result_type == "services"
        assert obs.step_number == 1

    def test_step_empty_command(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(command=''))
        assert "error" in obs.last_command_status
        assert 0 < obs.reward < 1  # Clamped (was negative, now 0.01)

    def test_step_repeated_command_penalty(self, env):
        env.reset(task_id="easy_db_timeout")
        obs1 = env.step(IncidentAction(command='get_alerts()'))
        obs2 = env.step(IncidentAction(command='get_alerts()'))
        assert obs2.reward <= obs1.reward, "Repeated command should not have higher reward"

    def test_step_increments_count(self, env):
        env.reset(task_id="easy_db_timeout")
        for i in range(3):
            obs = env.step(IncidentAction(command='list_services()'))
        assert obs.step_number == 3

    def test_observation_doesnt_leak_alerts_after_step(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(command='list_services()'))
        assert obs.active_alerts == [], "Alerts should only be sent on reset"
        assert obs.available_commands == [], "Commands should only be sent on reset"


class TestDiagnosis:
    """Diagnosis should grade and end the episode."""

    def test_diagnosis_ends_episode(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(
            command='diagnose("port 5433 wrong", "user-service,api-gateway", "high", "fix port 5432")'
        ))
        assert obs.done is True
        assert obs.reward > 0

    def test_diagnosis_score_in_range(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(
            command='diagnose("something", "something", "low", "something")'
        ))
        assert 0.0 < obs.reward < 1.0, f"Score {obs.reward} must be strictly in (0, 1)"

    def test_post_diagnosis_step_returns_done(self, env):
        env.reset(task_id="easy_db_timeout")
        env.step(IncidentAction(command='diagnose("x", "x", "x", "x")'))
        obs = env.step(IncidentAction(command='list_services()'))
        assert obs.done is True
        assert "already finished" in obs.result.lower()


class TestMaxStepsTimeout:
    """Exceeding max steps should end the episode."""

    def test_max_steps_terminates(self, env):
        env.reset(task_id="easy_db_timeout")
        for _ in range(20):
            obs = env.step(IncidentAction(command='list_services()'))
        assert obs.done is True
        assert 0 < obs.reward < 1  # Clamped (was -0.05, now 0.01)


class TestState:
    """state property should return current state."""

    def test_state_after_reset(self, env):
        env.reset(task_id="easy_db_timeout")
        state = env.state
        assert state.task_id == "easy_db_timeout"
        assert state.current_score == 0.0
        assert state.root_cause_found is False

    def test_state_after_diagnosis(self, env):
        env.reset(task_id="easy_db_timeout")
        env.step(IncidentAction(command='check_config("user-service")'))
        env.step(IncidentAction(
            command='diagnose("port 5433 misconfigured", "user-service,postgres-db", "high", "fix port 5432")'
        ))
        state = env.state
        assert state.current_score > 0

    def test_state_outcome_metrics(self, env):
        env.reset(task_id="easy_db_timeout")
        env.step(IncidentAction(command='search_logs("api-gateway", "500")'))
        env.step(IncidentAction(command='check_config("redis-cache")'))
        state = env.state
        assert state.services_investigated_count == 2
        assert state.red_herrings_visited_count == 1  # redis-cache is a red herring


class TestAccessControl:
    """Partial observability: some services require access request."""

    def test_locked_service_denied(self, env):
        env.reset(task_id="hard_phantom_deploy")
        obs = env.step(IncidentAction(command='check_config("deployment-service")'))
        assert "access denied" in obs.last_command_status.lower()

    def test_request_access_then_investigate(self, env):
        env.reset(task_id="hard_phantom_deploy")
        env.step(IncidentAction(command='request_access("deployment-service")'))
        obs = env.step(IncidentAction(command='check_config("deployment-service")'))
        assert obs.result_type == "config"
        assert "TIMED_OUT" in obs.result

    def test_unlocked_service_no_access_needed(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(command='check_config("user-service")'))
        assert obs.result_type == "config"  # No access control on easy task


class TestInterventions:
    """Intervention commands: restart, rollback, scale."""

    def test_correct_restart_gives_bonus(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(command='restart_service("user-service")'))
        assert obs.result_type == "intervention"
        assert obs.reward > 0  # Bonus for correct intervention

    def test_wrong_restart_no_bonus(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(command='restart_service("postgres-db")'))
        assert obs.result_type == "intervention"
        assert 0 < obs.reward < 1  # Clamped to strict (0, 1)

    def test_correct_rollback(self, env):
        env.reset(task_id="hard_phantom_deploy")
        obs = env.step(IncidentAction(command='rollback_deploy("node-2")'))
        assert obs.result_type == "intervention"
        assert obs.reward > 0  # Bonus for correct rollback

    def test_scale_service(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(command='scale_service("api-gateway", "3")'))
        assert obs.result_type == "intervention"
        assert "Scaling" in obs.result

    def test_diagnosis_includes_correct_answer(self, env):
        env.reset(task_id="easy_db_timeout")
        obs = env.step(IncidentAction(
            command='diagnose("test", "test", "high", "test")'
        ))
        assert "Actual Root Cause" in obs.result
        assert "Affected Services" in obs.result


class TestSeedVariation:
    """Seed-based data variation for preventing memorization."""

    def test_same_seed_same_data(self):
        env1 = IncidentEnvironment()
        env2 = IncidentEnvironment()
        obs1 = env1.reset(seed=42, task_id="easy_db_timeout")
        obs2 = env2.reset(seed=42, task_id="easy_db_timeout")
        assert obs1.result == obs2.result, "Same seed should produce same data"

    def test_different_seed_different_data(self):
        env1 = IncidentEnvironment()
        env2 = IncidentEnvironment()
        env1.reset(seed=42, task_id="easy_db_timeout")
        env2.reset(seed=99, task_id="easy_db_timeout")
        r1 = env1.step(IncidentAction(command='get_metrics("api-gateway", "error_rate")'))
        r2 = env2.step(IncidentAction(command='get_metrics("api-gateway", "error_rate")'))
        assert r1.result != r2.result, "Different seeds should produce different metrics"

    def test_no_seed_uses_original_data(self):
        env = IncidentEnvironment()
        env.reset(task_id="easy_db_timeout")
        r = env.step(IncidentAction(command='get_metrics("api-gateway", "error_rate")'))
        assert "12.3%" in r.result, "No seed should use original unperturbed data"
