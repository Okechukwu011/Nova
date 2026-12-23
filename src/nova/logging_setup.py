"""Logging configuration for Nova."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler

from nova.paths import logs_dir


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("nova")
    if logger.handlers:
        return logger
    logger.setLevel(level)
    formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    stream = logging.StreamHandler()
    stream.setFormatter(formatter)
    logger.addHandler(stream)
    try:
        file_handler = RotatingFileHandler(
            logs_dir() / "nova.log",
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except OSError:
        logger.warning("Could not open log file; continuing with console logging only")
    logger.propagate = False
    return logger
