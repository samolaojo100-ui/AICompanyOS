"""
Logging setup.

- Each department writes to its own log file: logs/<department>.log
- The CEO Router writes to logs/router.log
- All ERROR-level records additionally propagate to logs/errors.log
"""

from __future__ import annotations

import logging
from pathlib import Path

_configured_loggers: set[str] = set()


def _make_file_handler(path: Path, level: int) -> logging.Handler:
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(path, encoding="utf-8")
    handler.setLevel(level)
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    return handler


def get_logger(name: str, logs_dir: str | Path = "logs", level: int = logging.INFO) -> logging.Logger:
    """Return a logger named `name` writing to logs/<name>.log, with all
    ERROR+ records also duplicated into logs/errors.log."""
    logger = logging.getLogger(name)

    if name in _configured_loggers:
        return logger

    logger.setLevel(level)
    logger.propagate = False

    logs_path = Path(logs_dir)
    logger.addHandler(_make_file_handler(logs_path / f"{name}.log", level))

    error_handler = _make_file_handler(logs_path / "errors.log", logging.ERROR)
    logger.addHandler(error_handler)

    _configured_loggers.add(name)
    return logger
