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
        assert obs.reward == 0.0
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
        assert obs.reward < 0  # Penalty for empty command

    def test_step_repeated_command_penalty(self, env):
        env.reset(task_id="easy_db_timeout")
        obs1 = env.step(IncidentAction(command='get_alerts()'))
        obs2 = env.step(IncidentAction(command='get_alerts()'))
        assert obs2.reward < obs1.reward, "Repeated command should have lower reward"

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
        assert obs.reward < 0  # Timeout penalty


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
