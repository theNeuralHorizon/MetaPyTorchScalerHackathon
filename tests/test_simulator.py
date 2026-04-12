"""Tests for the command parser and data-lookup engine."""
import pytest

from incident_env.server.simulator import execute, _parse_command
from incident_env.server.tasks.easy_db_timeout import get_task


@pytest.fixture
def task():
    return get_task()


class TestCommandParsing:
    """Command parser should handle valid and malformed input."""

    def test_valid_command_no_args(self):
        cmd, args = _parse_command('list_services()')
        assert cmd == "list_services"
        assert args == []

    def test_valid_command_one_arg(self):
        cmd, args = _parse_command('check_config("user-service")')
        assert cmd == "check_config"
        assert args == ["user-service"]

    def test_valid_command_two_args(self):
        cmd, args = _parse_command('search_logs("api-gateway", "error 500")')
        assert cmd == "search_logs"
        assert args == ["api-gateway", "error 500"]

    def test_malformed_no_parens(self):
        with pytest.raises(ValueError):
            _parse_command("get_alerts")

    def test_malformed_garbage(self):
        with pytest.raises(ValueError):
            _parse_command("hello world")


class TestCommandExecution:
    """Each command should return a proper CommandResult."""

    def test_list_services(self, task):
        result = execute('list_services()', task)
        assert result.result_type == "services"
        assert "web-frontend" in result.output

    def test_get_alerts(self, task):
        result = execute('get_alerts()', task)
        assert result.result_type == "alerts"
        assert "api-gateway" in result.output

    def test_search_logs_valid(self, task):
        result = execute('search_logs("api-gateway", "500")', task)
        assert result.result_type == "logs"
        assert result.service_touched == "api-gateway"

    def test_search_logs_unknown_service(self, task):
        result = execute('search_logs("nonexistent", "error")', task)
        assert result.result_type == "error"

    def test_get_metrics_valid(self, task):
        result = execute('get_metrics("api-gateway", "error_rate")', task)
        assert result.result_type == "metrics"

    def test_check_config_valid(self, task):
        result = execute('check_config("user-service")', task)
        assert result.result_type == "config"
        assert "5433" in result.output  # The wrong port

    def test_check_dependencies(self, task):
        result = execute('check_dependencies("user-service")', task)
        assert result.result_type == "dependencies"

    def test_trace_request_valid(self, task):
        result = execute('trace_request("req-a1b2c3")', task)
        assert result.result_type == "trace"

    def test_trace_request_invalid(self, task):
        result = execute('trace_request("nonexistent")', task)
        assert result.result_type == "error"

    def test_unknown_command(self, task):
        result = execute('foobar()', task)
        assert result.result_type == "error"
        assert "Unknown command" in result.output

    def test_diagnose_valid(self, task):
        result = execute('diagnose("root", "svc1,svc2", "high", "fix it")', task)
        assert result.is_diagnosis is True
        assert result.diagnosis_payload is not None
        assert result.diagnosis_payload["root_cause"] == "root"

    def test_diagnose_missing_args(self, task):
        result = execute('diagnose("root")', task)
        assert result.result_type == "error"


class TestInterventionCommands:
    """New intervention and access commands."""

    def test_restart_service(self, task):
        result = execute('restart_service("user-service")', task)
        assert result.result_type == "intervention"
        assert "Restarting" in result.output

    def test_rollback_deploy(self, task):
        result = execute('rollback_deploy("api-gateway")', task)
        assert result.result_type == "intervention"

    def test_scale_service(self, task):
        result = execute('scale_service("api-gateway", "3")', task)
        assert result.result_type == "intervention"
        assert "Scaling" in result.output

    def test_request_access(self, task):
        result = execute('request_access("user-service")', task)
        assert result.result_type == "access"

    def test_intervention_unknown_service(self, task):
        result = execute('restart_service("nonexistent")', task)
        assert result.result_type == "error"


class TestOutputTruncation:
    """Output should be truncated at MAX_OUTPUT_LENGTH."""

    def test_short_output_not_truncated(self, task):
        result = execute('list_services()', task)
        assert "truncated" not in result.output

    def test_truncation_constant_exists(self):
        from incident_env.server.simulator import MAX_OUTPUT_LENGTH
        assert MAX_OUTPUT_LENGTH == 8192


class TestKeyEvidence:
    """Key evidence detection should flag smoking-gun outputs."""

    def test_config_reveals_evidence(self, task):
        result = execute('check_config("user-service")', task)
        assert result.is_key_evidence is True, "Config showing port 5433 should be key evidence"

    def test_healthy_service_no_evidence(self, task):
        result = execute('check_config("product-service")', task)
        assert result.is_key_evidence is False, "Healthy service config should not be key evidence"
