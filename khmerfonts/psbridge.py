"""Safe subprocess bridge to the fixed PowerShell entry script (ps/kfs.ps1)."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from khmerfonts.errors import EnvironmentError, SystemOperationError
from khmerfonts.logging_setup import get_logger

logger = get_logger(__name__)

DEFAULT_SCRIPT_PATH = Path(__file__).resolve().parent.parent / "ps" / "kfs.ps1"
DEFAULT_TIMEOUT_SECONDS = 30.0
ALLOWED_PS_OPERATIONS: frozenset[str] = frozenset(
    {
        "Get-Environment",
        "Get-Inventory",
        "Test-Compatibility",
        "Install-Font",
        "Remove-Font",
        "New-Backup",
        "Restore-Backup",
    }
)

CommandRunner = Callable[..., subprocess.CompletedProcess[str]]


def find_powershell_executable() -> str:
    """Locate Windows PowerShell 5.1+ executable or raise EnvironmentError."""
    found = shutil.which("powershell.exe") or shutil.which("powershell")
    if found:
        return found

    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if windir:
        candidate = (
            Path(windir) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
        )
        if candidate.is_file():
            return str(candidate)

    raise EnvironmentError(
        "Windows PowerShell executable (powershell.exe) was not found",
        code="POWERSHELL_NOT_FOUND",
    )


def invoke_powershell(
    operation: str,
    params: Mapping[str, Any] | None = None,
    *,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
    script_path: Path | None = None,
    powershell_exe: str | None = None,
    runner: CommandRunner | None = None,
) -> dict[str, Any]:
    """Invoke a read-only PowerShell operation via JSON request/response files."""
    if operation not in ALLOWED_PS_OPERATIONS:
        raise SystemOperationError(
            f"Operation '{operation}' is not permitted through the PowerShell bridge",
            code="PS_DISALLOWED_OPERATION",
            detail=operation,
        )

    if runner is None and sys.platform != "win32":
        raise EnvironmentError(
            f"Windows management operations require Windows (current platform: {sys.platform})",
            code="UNSUPPORTED_PLATFORM",
            detail=sys.platform,
        )

    resolved_script = script_path if script_path is not None else DEFAULT_SCRIPT_PATH
    if runner is None and not resolved_script.is_file():
        raise SystemOperationError(
            f"PowerShell entry script not found: {resolved_script}",
            code="PS_SCRIPT_MISSING",
            detail=str(resolved_script),
        )

    ps_exe = powershell_exe if powershell_exe is not None else (
        "powershell.exe" if runner is not None else find_powershell_executable()
    )
    exec_fn = runner if runner is not None else subprocess.run

    with tempfile.TemporaryDirectory(prefix="kfs_bridge_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        req_file = tmp_root / "request.json"
        resp_file = tmp_root / "response.json"

        request_payload = {
            "operation": operation,
            "params": dict(params) if params is not None else {},
        }
        req_file.write_text(json.dumps(request_payload, indent=2), encoding="utf-8")

        cmd = [
            ps_exe,
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(resolved_script),
            "-RequestFile",
            str(req_file),
            "-ResponseFile",
            str(resp_file),
        ]

        logger.debug("Invoking PowerShell operation '%s'", operation)
        try:
            proc = exec_fn(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise SystemOperationError(
                f"PowerShell operation '{operation}' timed out after {timeout:g}s",
                code="PS_TIMEOUT",
                detail=operation,
            ) from exc
        except OSError as exc:
            raise SystemOperationError(
                f"Failed to start PowerShell for '{operation}': {exc}",
                code="PS_LAUNCH_ERROR",
                detail=str(exc),
            ) from exc

        if not resp_file.is_file():
            stderr_msg = (proc.stderr or "").strip()
            raise SystemOperationError(
                f"PowerShell operation '{operation}' produced no response file "
                f"(exit code {proc.returncode})"
                + (f": {stderr_msg}" if stderr_msg else ""),
                code="PS_NO_RESPONSE",
                detail=operation,
            )

        try:
            raw_text = resp_file.read_text(encoding="utf-8-sig")
            response = json.loads(raw_text)
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemOperationError(
                f"Malformed JSON response from PowerShell '{operation}': {exc}",
                code="PS_MALFORMED_RESPONSE",
                detail=operation,
            ) from exc

        if not isinstance(response, dict):
            raise SystemOperationError(
                f"PowerShell response for '{operation}' must be a JSON object",
                code="PS_MALFORMED_RESPONSE",
                detail=operation,
            )

        for key in ("status", "operation", "data", "errors"):
            if key not in response:
                raise SystemOperationError(
                    f"PowerShell response for '{operation}' is missing '{key}'",
                    code="PS_MALFORMED_RESPONSE",
                    detail=key,
                )

        if response["status"] not in ("ok", "what_if") or proc.returncode != 0:
            err_items = response.get("errors") or []
            err_msg = "; ".join(
                str(item.get("message", item)) if isinstance(item, dict) else str(item)
                for item in err_items
            )
            raise SystemOperationError(
                f"PowerShell operation '{operation}' failed: {err_msg or f'exit {proc.returncode}'}",
                code="PS_OPERATION_FAILED",
                detail=operation,
            )

        data = response["data"]
        if not isinstance(data, dict):
            raise SystemOperationError(
                f"PowerShell response 'data' for '{operation}' must be an object",
                code="PS_MALFORMED_RESPONSE",
                detail=operation,
            )
        return data
