from __future__ import annotations

import json
import logging
import os
import socket
import sys
from collections.abc import Iterable
from typing import Any

import structlog

# Optional: support both official better-exceptions and the maintained fork.
try:  # pragma: no cover - import dance only
    import better_exceptions as _better_exceptions  # pyright: ignore[reportMissingImports]
except Exception:  # noqa: BLE001  # pragma: no cover
    try:
        import better_exceptions_xl0 as _better_exceptions  # pyright: ignore[reportMissingImports]
    except Exception:  # noqa: BLE001
        _better_exceptions = None  # type: ignore[assignment]

try:  # pragma: no cover
    from colorama import just_fix_windows_console as _fix_colors
except Exception:  # noqa: BLE001  # pragma: no cover
    _fix_colors = None  # type: ignore[assignment]

__all__ = ["get_logger", "install"]

_installed = False


class TaggedConsoleRenderer:
    """
    Custom console renderer that uses color coding for log levels instead of a column,
    removes timestamps, and adds an optional tag column.

    Color scheme:
    - DEBUG: dark gray (dim)
    - INFO: gray (normal)
    - WARNING: yellow
    - ERROR: red
    - CRITICAL/FATAL: yellow on red (bold)
    """

    # ANSI color codes
    RESET = "\x1b[0m"
    BOLD = "\x1b[1m"
    DIM = "\x1b[2m"

    # Foreground colors
    DARK_GRAY = "\x1b[90m"
    GRAY = "\x1b[37m"
    YELLOW = "\x1b[33m"
    RED = "\x1b[31m"

    # Background colors
    BG_RED = "\x1b[41m"

    # Tag colors (for identifying different components)
    TAG_CYAN = "\x1b[36m"
    TAG_MAGENTA = "\x1b[35m"
    TAG_GREEN = "\x1b[32m"
    TAG_BLUE = "\x1b[34m"

    # Key/value colors for extra fields
    # Use bright cyan for keys so they stand out next to magenta values.
    KV_KEY_COLOR = "\x1b[96m"  # bright cyan
    KV_VALUE_COLOR = "\x1b[35m"  # magenta/purple

    def __init__(self, colors: bool = True, pad_tag: int = 12):
        self.colors = colors
        self.pad_tag = pad_tag

    def _get_color_for_level(self, level: str) -> str:
        """Return ANSI color code based on log level."""
        if not self.colors:
            return ""

        level_upper = level.upper()
        if level_upper == "DEBUG":
            return self.DIM + self.DARK_GRAY
        elif level_upper == "INFO":
            return self.GRAY
        elif level_upper in ("WARNING", "WARN"):
            return self.YELLOW
        elif level_upper == "ERROR":
            return self.RED
        else:  # CRITICAL, FATAL, or anything higher
            return self.BOLD + self.YELLOW + self.BG_RED

    def _get_color_for_tag(self, tag: str) -> str:
        """Return ANSI color code based on tag name."""
        if not self.colors:
            return ""

        # Map common tags to colors
        tag_lower = tag.lower()
        if tag_lower in ("mqtt", "ha"):
            return self.TAG_CYAN
        elif tag_lower in ("nfc", "reader"):
            return self.TAG_GREEN
        elif tag_lower in ("pn532", "device"):
            return self.TAG_MAGENTA
        else:
            return self.TAG_BLUE

    def __call__(
        self,
        logger: Any,
        name: str,
        event_dict: structlog.types.EventDict,
    ) -> str:
        """Render the log entry."""
        # Flatten structlog-style "extra={...}" payloads so that callers can
        # do logger.info("msg", extra={"endpoint_id": "screen"}) and see
        # endpoint_id=screen instead of extra={...}.
        extra_dict = event_dict.get("extra")
        if isinstance(extra_dict, dict):
            for k, v in extra_dict.items():
                # Do not overwrite explicit top-level keys.
                event_dict.setdefault(k, v)
        # Now that we've flattened, drop the original container to avoid
        # printing a nested "extra={...}" blob.
        event_dict.pop("extra", None)

        # Extract key fields
        level = event_dict.pop("level", "info")
        tag = event_dict.pop("tag", None)
        event = event_dict.pop("event", "")

        # Remove fields we don't want to display
        event_dict.pop("timestamp", None)
        event_dict.pop("service", None)
        event_dict.pop("pid", None)
        event_dict.pop("host", None)
        event_dict.pop("env", None)
        # app_id is usually redundant with topic/endpoint, so hide it by default
        event_dict.pop("app_id", None)

        # Get color for this level
        color = self._get_color_for_level(level)
        reset = self.RESET if self.colors else ""

        # Build the output
        parts = []

        # Add tag column (always reserve space for alignment)
        if tag:
            tag_color = self._get_color_for_tag(tag)
            reset_tag = self.RESET if self.colors else ""
            colored_tag = f"{tag_color}{tag}{reset_tag}"
            # Pad considering the tag might have color codes
            padded_tag = (
                tag.ljust(self.pad_tag)
                if not self.colors
                else colored_tag.ljust(self.pad_tag + len(tag_color) + len(reset_tag))
            )
        else:
            padded_tag = " " * self.pad_tag
        parts.append(padded_tag)

        # Add the event message
        parts.append(event)

        # Add any extra key-value pairs (excluding tag/service-like routing keys)
        if event_dict:
            filtered_items = [
                (k, v)
                for k, v in event_dict.items()
                if k not in {"tag", "service", "app_id"}
            ]
            if filtered_items:
                if self.colors:
                    kv_parts = []
                    for k, v in filtered_items:
                        key = f"{self.KV_KEY_COLOR}{k}{self.RESET}"
                        val = f"{self.KV_VALUE_COLOR}{v}{self.RESET}"
                        kv_parts.append(f"{key}={val}")
                    kv_pairs = " ".join(kv_parts)
                else:
                    kv_pairs = " ".join(f"{k}={v}" for k, v in filtered_items)
                parts.append(kv_pairs)

        # Combine and apply color
        message = " ".join(str(p) for p in parts)
        return f"{color}{message}{reset}"


def _json_renderer_without_meta(
    logger: Any,
    name: str,
    event_dict: structlog.types.EventDict,
) -> str:
    """Render JSON without timestamp, level, or process metadata.

    This keeps JSON logs aligned with the console output: no explicit
    timestamp or log-level fields, and no service/pid/host/env keys.
    """

    for key in ("timestamp", "level", "service", "pid", "host", "env"):
        event_dict.pop(key, None)

    renderer = structlog.processors.JSONRenderer(
        serializer=_json_dumps,
        indent=None,
        ensure_ascii=False,
        sort_keys=False,
    )
    # Our serializer gives text, never bytes
    return str(renderer(logger, name, event_dict))


def _json_dumps(obj: Any, **kwargs) -> str:
    """JSON serializer that accepts keyword arguments for compatibility."""
    # Use orjson if available for speed; fall back to stdlib
    # Ignore indent and other formatting kwargs for orjson
    try:  # pragma: no cover
        import orjson  # pyright: ignore[reportMissingImports]

        return orjson.dumps(obj).decode()
    except Exception:  # noqa: BLE001  # pragma: no cover
        # stdlib json.dumps accepts these kwargs
        return json.dumps(obj, **kwargs)


def install(
    service: str | None = None,
    *,
    level: str | int | None = None,
    json_logs: bool | None = None,
    enable_better_exceptions: bool = True,
    timestamper_fmt: str = "iso",
    timestamper_utc: bool = True,
    processors: Iterable[structlog.types.Processor] | None = None,
) -> structlog.BoundLogger:  # pragma: no cover - tiny wrapper
    """
    Initialize structlog + stdlib logging, color output on TTY, and better-exceptions.

    One-liner usage in your app's entrypoint (before importing most modules):
        import xlinx.fx.logging; xlinx.fx.logging.install("my-service")

    Env overrides:
    - LOG_LEVEL: DEBUG/INFO/WARN/ERROR (default INFO)
    - LOG_FORMAT: json|console (default: json on non-TTY, console on TTY)
    - LOG_JSON: 1/0 (alias for LOG_FORMAT)
    """
    global _installed
    if _installed:
        return get_logger().bind(service=service) if service else get_logger()

    # Enable colored output on Windows terminals (safe no-op elsewhere)
    if _fix_colors is not None:
        try:
            _fix_colors()
        except Exception:  # noqa: BLE001, S110
            pass

    if enable_better_exceptions and _better_exceptions is not None:
        try:
            _better_exceptions.hook()  # type: ignore[attr-defined]
        except Exception:  # noqa: BLE001, S110
            pass

    # Decide log level
    # 0 is a level too: everything
    wanted = level if level or level == 0 else os.getenv("LOG_LEVEL", "INFO")
    if isinstance(wanted, int):
        numeric_level = wanted
    else:
        numeric_level = getattr(logging, wanted.upper(), logging.INFO)

    # Decide renderer
    if json_logs is None:
        fmt_env = os.getenv("LOG_FORMAT") or (
            "json" if os.getenv("LOG_JSON") in {"1", "true", "TRUE"} else None
        )
        if fmt_env:
            json_logs = fmt_env.lower() == "json"
        else:
            json_logs = not sys.stderr.isatty()  # default to JSON in non-interactive

    timestamper = structlog.processors.TimeStamper(
        fmt=timestamper_fmt, utc=timestamper_utc
    )

    # Pre chain shared by stdlib and structlog
    pre_chain: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        timestamper,
        _add_process_info,
    ]

    # Final renderer for stdlib handler
    if json_logs:
        final_renderer = _json_renderer_without_meta
    else:
        final_renderer = TaggedConsoleRenderer(colors=sys.stderr.isatty())

    # Route stdlib logging through structlog
    handler = logging.StreamHandler(stream=sys.stderr)
    handler.setFormatter(
        structlog.stdlib.ProcessorFormatter(
            processor=final_renderer,
            foreign_pre_chain=pre_chain,
        )
    )

    root = logging.getLogger()
    root.setLevel(numeric_level)
    root.handlers.clear()
    root.addHandler(handler)

    structlog.configure(
        processors=[
            *pre_chain,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        cache_logger_on_first_use=True,
    )

    # Bind common context
    logger = structlog.get_logger()
    bound = logger.bind(
        service=service or os.getenv("SERVICE_NAME") or _guess_service_name(),
        pid=os.getpid(),
        host=socket.gethostname(),
        env=os.getenv("ENV") or os.getenv("ENVIRONMENT") or "dev",
    )

    _installed = True
    return bound


def get_logger(tag: str | None = None) -> structlog.BoundLogger:
    """
    Get a logger, optionally with a tag for identification.

    Args:
        tag: Short identifier to prefix log messages (e.g., "HA", "MQTT", "PN532")

    Example:
        logger = get_logger("MQTT")
        logger.info("Connected to broker")
        # Output: [MQTT]   Connected to broker
    """
    # Not .bind(): that would fix the format now, and modules often make their
    # logger before install() has set it.
    return structlog.get_logger(tag=tag) if tag else structlog.get_logger()


# Helpers


def _guess_service_name() -> str:
    import pathlib

    prog = pathlib.Path(sys.argv[0]).stem or "app"
    return prog


def _add_process_info(
    logger: Any, method: str, event_dict: structlog.types.EventDict
) -> structlog.types.EventDict:
    if "event" not in event_dict:
        # Keep parity with structlog docs where message is under "event"
        msg = event_dict.pop("message", None)
        if msg is not None:
            event_dict["event"] = msg
    return event_dict
