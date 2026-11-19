import logging

from app.core.logging import CONTEXT_FIELD_DEFAULTS, RequestContextFilter, build_logging_config


def _make_record(message: str = "request completed") -> logging.LogRecord:
    return logging.LogRecord("app.core.middleware", logging.INFO, __file__, 1, message, (), None)


def test_logging_config_uses_requested_level() -> None:
    config = build_logging_config("DEBUG")

    assert config["root"]["level"] == "DEBUG"
    assert config["handlers"]["console"]["filters"] == ["request_context"]


def test_request_logger_reports_status_and_duration() -> None:
    config = build_logging_config("INFO")

    assert config["loggers"]["app.core.middleware"]["handlers"] == ["request_console"]

    request_format = config["formatters"]["request"]["format"]
    for field in ("request_id", "method", "path", "status_code", "duration_ms"):
        assert f"%({field})s" in request_format


def test_context_filter_fills_missing_fields() -> None:
    record = _make_record()

    assert RequestContextFilter().filter(record) is True

    for field, default in CONTEXT_FIELD_DEFAULTS.items():
        assert getattr(record, field) == default


def test_context_filter_keeps_provided_values() -> None:
    record = _make_record()
    record.request_id = "abc123"
    record.status_code = 200
    record.duration_ms = 12.5

    RequestContextFilter().filter(record)

    assert record.request_id == "abc123"
    assert record.status_code == 200
    assert record.duration_ms == 12.5
    assert record.method == CONTEXT_FIELD_DEFAULTS["method"]


def test_request_format_renders_record_without_key_error() -> None:
    config = build_logging_config("INFO")
    record = _make_record()
    RequestContextFilter().filter(record)

    formatter = logging.Formatter(config["formatters"]["request"]["format"])

    rendered = formatter.format(record)

    assert "request completed" in rendered
    assert "[-] - - - -ms" in rendered
