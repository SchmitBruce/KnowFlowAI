import logging
from logging.config import dictConfig
from typing import Any

REQUEST_ID_UNSET = "-"

# Request-scoped fields attached by RequestContextMiddleware. The defaults keep
# the formatters usable for records emitted outside a request, such as startup
# or background indexing logs.
CONTEXT_FIELD_DEFAULTS: dict[str, str] = {
    "request_id": REQUEST_ID_UNSET,
    "method": REQUEST_ID_UNSET,
    "path": REQUEST_ID_UNSET,
    "status_code": REQUEST_ID_UNSET,
    "duration_ms": REQUEST_ID_UNSET,
}

DEFAULT_FORMAT = "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"
REQUEST_FORMAT = (
    "%(asctime)s %(levelname)s %(name)s [%(request_id)s] "
    "%(method)s %(path)s %(status_code)s %(duration_ms)sms %(message)s"
)


class RequestContextFilter(logging.Filter):
    """Guarantee every record carries the request-scoped fields."""

    def filter(self, record: logging.LogRecord) -> bool:
        for field, default in CONTEXT_FIELD_DEFAULTS.items():
            if not hasattr(record, field):
                setattr(record, field, default)
        return True


def build_logging_config(level: str) -> dict[str, Any]:
    context_filter = f"{RequestContextFilter.__module__}.{RequestContextFilter.__qualname__}"
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {
            "request_context": {"()": context_filter},
        },
        "formatters": {
            "default": {"format": DEFAULT_FORMAT},
            "request": {"format": REQUEST_FORMAT},
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "formatter": "default",
                "filters": ["request_context"],
            },
            "request_console": {
                "class": "logging.StreamHandler",
                "formatter": "request",
                "filters": ["request_context"],
            },
        },
        "root": {"handlers": ["console"], "level": level},
        "loggers": {
            "uvicorn": {"handlers": ["console"], "level": level, "propagate": False},
            "uvicorn.error": {"handlers": ["console"], "level": level, "propagate": False},
            # RequestContextMiddleware already emits method, path, status and
            # latency with a request id, so uvicorn's access log is redundant.
            "uvicorn.access": {"handlers": [], "level": level, "propagate": False},
            # Access-style records carry method, path, status code and latency.
            "app.core.middleware": {
                "handlers": ["request_console"],
                "level": level,
                "propagate": False,
            },
        },
    }


def configure_logging(level: str) -> None:
    dictConfig(build_logging_config(level))
