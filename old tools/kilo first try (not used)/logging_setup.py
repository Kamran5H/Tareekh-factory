"""Structured logging configuration for the factory.
Provides consistent logging across all modules with file rotation, JSON output, and context.
"""
import json
import logging
import logging.handlers
import os
import sys
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

from settings import get_settings

# Context variables for structured logging
episode_context: ContextVar[str | None] = ContextVar("episode_context", default=None)
scene_context: ContextVar[int | None] = ContextVar("scene_context", default=None)
operation_context: ContextVar[str | None] = ContextVar("operation_context", default=None)


class JSONFormatter(logging.Formatter):
    """Format log records as JSON for structured logging."""

    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Add context variables
        ep = episode_context.get()
        sc = scene_context.get()
        op = operation_context.get()
        if ep:
            log_data["episode"] = ep
        if sc is not None:
            log_data["scene"] = sc
        if op:
            log_data["operation"] = op

        # Add extra fields
        for key, value in record.__dict__.items():
            if key not in {
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "lineno", "funcName", "created",
                "msecs", "relativeCreated", "thread", "threadName",
                "processName", "process", "exc_info", "exc_text", "stack_info",
                "getMessage", "message"
            }:
                log_data[key] = value

        # Add exception info
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_data, ensure_ascii=False)


class ColoredFormatter(logging.Formatter):
    """Colorized console formatter."""

    COLORS = {
        "DEBUG": "\033[36m",      # Cyan
        "INFO": "\033[32m",       # Green
        "WARNING": "\033[33m",    # Yellow
        "ERROR": "\033[31m",      # Red
        "CRITICAL": "\033[35m",   # Magenta
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        reset = self.RESET

        # Add context prefix
        prefix_parts = []
        ep = episode_context.get()
        sc = scene_context.get()
        op = operation_context.get()
        if ep:
            prefix_parts.append(f"[{ep}]")
        if sc is not None:
            prefix_parts.append(f"[S{sc:02d}]")
        if op:
            prefix_parts.append(f"[{op}]")

        prefix = " ".join(prefix_parts) + " " if prefix_parts else ""

        msg = f"{color}{prefix}{record.levelname:8s}{reset} {record.getMessage()}"
        return msg


def setup_logging(
    level: str = "INFO",
    log_dir: Path | None = None,
    json_logs: bool = False,
    console: bool = True,
) -> logging.Logger:
    """Configure logging for the factory.

    Args:
        level: Log level (DEBUG, INFO, WARNING, ERROR)
        log_dir: Directory for log files (default: work_dir/logs)
        json_logs: Write JSON logs to file
        console: Enable colored console output

    Returns:
        Root logger
    """
    settings = get_settings()

    if log_dir is None:
        log_dir = settings.work_dir / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)

    # Root logger
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper()))

    # Clear existing handlers
    root.handlers.clear()

    # Console handler
    if console:
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(getattr(logging, level.upper()))
        console_handler.setFormatter(ColoredFormatter())
        root.addHandler(console_handler)

    # File handler (rotating)
    log_file = log_dir / "factory.log"
    file_handler = logging.handlers.RotatingFileHandler(
        log_file, maxBytes=10 * 1024 * 1024, backupCount=5, encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    if json_logs:
        file_handler.setFormatter(JSONFormatter())
    else:
        file_handler.setFormatter(logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        ))
    root.addHandler(file_handler)

    # Error-only file handler
    error_file = log_dir / "errors.log"
    error_handler = logging.handlers.RotatingFileHandler(
        error_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(JSONFormatter())
    root.addHandler(error_handler)

    # Silence noisy third-party loggers
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)
    logging.getLogger("PIL").setLevel(logging.WARNING)
    logging.getLogger("faster_whisper").setLevel(logging.WARNING)
    logging.getLogger("ctranslate2").setLevel(logging.WARNING)

    return root


def get_logger(name: str) -> logging.Logger:
    """Get a logger with the factory naming convention."""
    return logging.getLogger(f"factory.{name}")


class LogContext:
    """Context manager for adding structured context to logs."""

    def __init__(self, episode: str | None = None, scene: int | None = None,
                 operation: str | None = None, **extra):
        self.tokens = []
        self.extra = extra
        if episode:
            self.tokens.append(episode_context.set(episode))
        if scene is not None:
            self.tokens.append(scene_context.set(scene))
        if operation:
            self.tokens.append(operation_context.set(operation))

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        for token in self.tokens:
            try:
                if token.var is episode_context:
                    episode_context.reset(token)
                elif token.var is scene_context:
                    scene_context.reset(token)
                elif token.var is operation_context:
                    operation_context.reset(token)
            except Exception:
                pass


def log_exception(logger: logging.Logger, msg: str, *args, **kwargs):
    """Log an exception with full traceback."""
    logger.exception(msg, *args, **kwargs)


def log_metric(logger: logging.Logger, metric: str, value: float, unit: str = "",
               **tags):
    """Log a structured metric."""
    logger.info("METRIC: %s=%.4f %s", metric, value, unit, extra={
        "metric": metric,
        "value": value,
        "unit": unit,
        "tags": tags,
    })


def log_timing(logger: logging.Logger, operation: str, duration: float, **tags):
    """Log a timing measurement."""
    logger.info("TIMING: %s took %.3fs", operation, duration, extra={
        "operation": operation,
        "duration_sec": duration,
        "tags": tags,
    })


# Decorator for automatic timing
def timed(logger: logging.Logger | None = None, operation: str | None = None):
    """Decorator to automatically log function execution time."""
    import functools
    import time

    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            log = logger or get_logger(fn.__module__)
            op = operation or fn.__name__
            start = time.time()
            try:
                result = fn(*args, **kwargs)
                duration = time.time() - start
                log_timing(log, op, duration, status="success")
                return result
            except Exception as e:
                duration = time.time() - start
                log_timing(log, op, duration, status="error", error=str(e))
                raise
        return wrapper
    return decorator


# Initialize logging on import
_logging_initialized = False


def ensure_logging_initialized():
    """Ensure logging is set up (call once at program start)."""
    global _logging_initialized
    if not _logging_initialized:
        level = os.environ.get("TK_LOG_LEVEL", "INFO")
        json_logs = os.environ.get("TK_JSON_LOGS", "0") == "1"
        setup_logging(level=level, json_logs=json_logs)
        _logging_initialized = True


if __name__ == "__main__":
    # Demo
    ensure_logging_initialized()
    log = get_logger("demo")

    log.info("Starting demo")
    with LogContext(episode="ev001", scene=1, operation="render"):
        log.info("Rendering scene")
        log_metric(log, "frames_rendered", 900, "frames", scene=1)
        log_timing(log, "shot_clip", 2.34, motion=1)

    try:
        raise ValueError("Demo error")
    except Exception:
        log_exception(log, "Something went wrong")

    print("\nJSON log output:")
    with LogContext(episode="ev001", operation="test"):
        log.warning("This will appear in JSON format in the log file")
