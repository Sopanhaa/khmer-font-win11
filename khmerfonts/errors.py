"""Application exception hierarchy for khmerfonts."""

from __future__ import annotations


class KhmerFontsError(Exception):
    """Base exception for all khmerfonts errors."""

    default_code: str = "KHMER_FONTS_ERROR"
    exit_code: int = 1

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        detail: str | None = None,
    ) -> None:
        self.code = code or self.default_code
        self.message = message
        self.detail = detail
        full = f"[{self.code}] {message}"
        if detail:
            full = f"{full}: {detail}"
        super().__init__(full)


class ConfigError(KhmerFontsError):
    """Raised when configuration loading or validation fails."""

    default_code = "CONFIG_ERROR"
    exit_code = 1


class FontLoadError(KhmerFontsError):
    """Raised when a font file cannot be opened, parsed, or decoded."""

    default_code = "FONT_LOAD_ERROR"
    exit_code = 1


class ValidationError(KhmerFontsError):
    """Raised when font structural, coverage, or layout validation fails."""

    default_code = "VALIDATION_ERROR"
    exit_code = 2


class BuildError(KhmerFontsError):
    """Raised when font processing or export fails."""

    default_code = "BUILD_ERROR"
    exit_code = 3


class ShapingVerificationError(KhmerFontsError):
    """Raised when HarfBuzz shaping verification detects a mismatch."""

    default_code = "SHAPING_VERIFICATION_ERROR"
    exit_code = 4


class EnvironmentError(KhmerFontsError):
    """Raised when the Windows or PowerShell environment is unsupported."""

    default_code = "ENVIRONMENT_ERROR"
    exit_code = 5


class SystemOperationError(KhmerFontsError):
    """Raised when a system operation fails and is rolled back."""

    default_code = "SYSTEM_OPERATION_ERROR"
    exit_code = 6


class RollbackRequiredError(KhmerFontsError):
    """Raised when a system operation leaves state needing attention."""

    default_code = "ROLLBACK_REQUIRED_ERROR"
    exit_code = 7
