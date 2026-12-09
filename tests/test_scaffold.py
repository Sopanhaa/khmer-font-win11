"""Tests for task 3.1: project scaffold, exceptions, and logging."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

import khmerfonts
from khmerfonts.errors import (
    BuildError,
    ConfigError,
    EnvironmentError,
    FontLoadError,
    KhmerFontsError,
    RollbackRequiredError,
    ShapingVerificationError,
    SystemOperationError,
    ValidationError,
)
from khmerfonts.logging_setup import get_logger, setup_logging


def test_package_version_present() -> None:
    assert isinstance(khmerfonts.__version__, str)
    assert khmerfonts.__version__


def test_exception_hierarchy_and_exit_codes() -> None:
    cases = [
        (ConfigError("bad"), 1),
        (FontLoadError("bad"), 1),
        (ValidationError("bad"), 2),
        (BuildError("bad"), 3),
        (ShapingVerificationError("bad"), 4),
        (EnvironmentError("bad"), 5),
        (SystemOperationError("bad"), 6),
        (RollbackRequiredError("bad"), 7),
    ]
    for exc, expected_exit in cases:
        assert isinstance(exc, KhmerFontsError)
        assert exc.exit_code == expected_exit
        assert exc.code
        assert exc.code in str(exc)


def test_logging_setup_console_and_file(tmp_path: Path) -> None:
    log_file = tmp_path / "logs" / "khmerfonts.log"
    logger = setup_logging(level="INFO", log_file=log_file)
    assert logger.level == logging.INFO
    assert len(logger.handlers) == 2

    child = get_logger("test_child")
    child.info("smoke message")

    for handler in list(logger.handlers):
        handler.flush()
        logger.removeHandler(handler)
        handler.close()

    assert log_file.is_file()
    assert "smoke message" in log_file.read_text(encoding="utf-8")


def test_logging_setup_invalid_level() -> None:
    with pytest.raises(ValueError):
        setup_logging(level="NOT_A_LEVEL")
