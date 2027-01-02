"""Allowlisted output for Loguru and standard logging, including Uvicorn and workers."""
import logging
import sys

from loguru import logger

CODES = frozenset({
    "worker", "scheduler_failed", "notification_failed", "storage_operation", "delivery_event",
    "file_inspection_failed", "request", "internal_error", "dependency_unavailable", "storage_unavailable",
    "redis_startup_failed", "ai_unavailable", "ai_invalid_response", "graph_unavailable",
})
FIELDS = {"request_id", "route", "status", "duration_ms", "pool_size", "checked_out", "overflow"}


def sanitize(record):
    # Never serialize arbitrary messages, exceptions, extras or provider request objects.
    if record["message"] not in CODES:
        record["message"] = "application_event"
    record["template"] = record["message"]
    record["exception"] = None
    if record["message"] == "worker":
        metrics = {"depth", "oldest_seconds", "retries", "terminal", "duration_ms",
                   "pool_wait_ms", "heartbeat", "contended", "lost", "failed", "legacy", "stale", "reconciled"}
        extra = record["extra"]
        queue = extra.get("queue")
        record["extra"] = {k: v for k, v in extra.items()
                           if k in metrics and type(v) in (float, int)}
        if queue in ("sla", "inbox", "outbox", "notifications", "bulk", "reports", "database"):
            record["extra"]["queue"] = queue
        return
    record["extra"] = {k: v for k, v in record["extra"].items()
                       if record["message"] == "request" and k in FIELDS}


class InterceptHandler(logging.Handler):
    def emit(self, record):
        code = record.msg if isinstance(record.msg, str) and record.msg in CODES else "dependency_event"
        logger.log(record.levelno, code)


def setup_logging():
    logging.root.handlers = [InterceptHandler()]
    logging.root.setLevel(logging.WARNING)
    for name in list(logging.root.manager.loggerDict):
        target = logging.getLogger(name)
        target.handlers = []
        target.propagate = True
    logger.configure(patcher=sanitize, handlers=[dict(
        sink=sys.stdout, serialize=True, level="INFO", diagnose=False, backtrace=False,
    )])
