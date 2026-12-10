"""Read-only Windows compatibility checks (architecture.md, section 9.6)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from khmerfonts.errors import ConfigError, EnvironmentError
from khmerfonts.fontengine.process.common import file_sha256
from khmerfonts.model import (
    CompatibilityFinding,
    CompatibilityReport,
    EnvironmentInfo,
    InventoryReport,
    SystemStatusReport,
)
from khmerfonts.psbridge import CommandRunner, invoke_powershell
from khmerfonts.system.inventory import (
    find_family_collisions,
    parse_inventory_data,
)

MINIMUM_PER_USER_WINDOWS_BUILD = 17763


def parse_environment_data(raw: dict[str, Any]) -> EnvironmentInfo:
    """Convert raw PowerShell Get-Environment JSON data into EnvironmentInfo."""
    return EnvironmentInfo(
        os_name=str(raw.get("osName", "")),
        os_version=str(raw.get("osVersion", "")),
        build_number=int(raw.get("buildNumber", 0)),
        display_version=str(raw.get("displayVersion", "")),
        powershell_version=str(raw.get("powershellVersion", "")),
        execution_policy=str(raw.get("executionPolicy", "Unknown")),
        is_elevated=bool(raw.get("isElevated", False)),
        local_appdata=str(raw.get("localAppData", "")),
        user_fonts_dir=str(raw.get("userFontsDir", "")),
        user_fonts_dir_exists=bool(raw.get("userFontsDirExists", False)),
    )


def get_environment(*, runner: CommandRunner | None = None) -> EnvironmentInfo:
    """Query the Windows and PowerShell runtime environment via the bridge."""
    data = invoke_powershell("Get-Environment", {}, runner=runner)
    return parse_environment_data(data)


def _parse_ps_version(version_str: str) -> tuple[int, int]:
    parts = version_str.split(".")
    try:
        major = int(parts[0]) if len(parts) > 0 else 0
        minor = int(parts[1]) if len(parts) > 1 else 0
        return major, minor
    except ValueError:
        return 0, 0


def evaluate_compatibility(
    env: EnvironmentInfo,
    inventory: InventoryReport,
    *,
    family_name: str | None = None,
    font_path: str | Path | None = None,
    expected_sha256: str | None = None,
    build_report_path: str | Path | None = None,
) -> CompatibilityReport:
    """Evaluate architecture section 9.6 compatibility rules in Python."""
    findings: list[CompatibilityFinding] = []

    if env.build_number < MINIMUM_PER_USER_WINDOWS_BUILD:
        findings.append(
            CompatibilityFinding(
                blocking=True,
                code="COMPAT_UNSUPPORTED_WINDOWS_BUILD",
                message=(
                    f"Windows build {env.build_number} is below minimum required build "
                    f"{MINIMUM_PER_USER_WINDOWS_BUILD} for per-user fonts"
                ),
                detail=str(env.build_number),
            )
        )

    major, minor = _parse_ps_version(env.powershell_version)
    if (major, minor) < (5, 1):
        findings.append(
            CompatibilityFinding(
                blocking=True,
                code="COMPAT_UNSUPPORTED_POWERSHELL",
                message=(
                    f"PowerShell {env.powershell_version or '<unknown>'} is below "
                    "minimum required version 5.1"
                ),
                detail=env.powershell_version,
            )
        )

    if not env.local_appdata.strip():
        findings.append(
            CompatibilityFinding(
                blocking=True,
                code="COMPAT_MISSING_LOCALAPPDATA",
                message="User profile LOCALAPPDATA folder is unavailable",
            )
        )

    if family_name:
        collisions = find_family_collisions(inventory, family_name)
        for rec in collisions:
            if rec.scope == "machine":
                findings.append(
                    CompatibilityFinding(
                        blocking=True,
                        code="COMPAT_FAMILY_IN_HKLM",
                        message=(
                            f"Family '{family_name}' is already registered for all users in HKLM"
                        ),
                        detail=rec.registry_name,
                    )
                )
            else:
                findings.append(
                    CompatibilityFinding(
                        blocking=False,
                        code="COMPAT_FAMILY_IN_HKCU",
                        message=(
                            f"Family '{family_name}' is already registered per-user in HKCU"
                        ),
                        detail=rec.registry_name,
                    )
                )

    if build_report_path is not None:
        _verify_build_report_hashes(Path(build_report_path), findings)
    elif font_path is not None and expected_sha256 is not None:
        _verify_single_file_hash(Path(font_path), expected_sha256, findings)

    has_blocking = any(f.blocking for f in findings)
    return CompatibilityReport(
        compatible=not has_blocking,
        environment=env,
        findings=tuple(findings),
    )


def _verify_single_file_hash(
    font_path: Path,
    expected_sha256: str,
    findings: list[CompatibilityFinding],
) -> None:
    if not font_path.is_file():
        findings.append(
            CompatibilityFinding(
                blocking=True,
                code="COMPAT_FONT_FILE_MISSING",
                message=f"Font file does not exist: {font_path}",
                detail=str(font_path),
            )
        )
        return
    actual = file_sha256(font_path)
    if actual.lower() != expected_sha256.lower():
        findings.append(
            CompatibilityFinding(
                blocking=True,
                code="COMPAT_HASH_MISMATCH",
                message=f"Font file hash differs from expected SHA-256: {font_path}",
                detail=f"expected={expected_sha256}, actual={actual}",
            )
        )


def _verify_build_report_hashes(
    report_path: Path,
    findings: list[CompatibilityFinding],
) -> None:
    if not report_path.is_file():
        raise ConfigError(
            f"Build report not found: {report_path}",
            code="COMPAT_BUILD_REPORT_MISSING",
            detail=str(report_path),
        )
    try:
        payload = json.loads(report_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(
            f"Invalid build report '{report_path}': {exc}",
            code="COMPAT_BUILD_REPORT_INVALID",
            detail=str(report_path),
        ) from exc

    for art in payload.get("artifacts") or ():
        if isinstance(art, dict) and art.get("output_path") and art.get("output_sha256"):
            _verify_single_file_hash(
                Path(str(art["output_path"])),
                str(art["output_sha256"]),
                findings,
            )


def check_compatibility(
    *,
    family_name: str | None = None,
    font_path: str | Path | None = None,
    expected_sha256: str | None = None,
    build_report_path: str | Path | None = None,
    read_metadata: bool = True,
    raise_on_blocking_env: bool = False,
    runner: CommandRunner | None = None,
) -> CompatibilityReport:
    """Run PowerShell Test-Compatibility and Python compatibility checks."""
    params: dict[str, Any] = {}
    if family_name:
        params["familyName"] = family_name

    raw = invoke_powershell("Test-Compatibility", params, runner=runner)
    env = parse_environment_data(raw.get("environment") or {})
    inventory = parse_inventory_data(
        raw.get("inventory") or {}, read_metadata=read_metadata
    )
    report = evaluate_compatibility(
        env,
        inventory,
        family_name=family_name,
        font_path=font_path,
        expected_sha256=expected_sha256,
        build_report_path=build_report_path,
    )
    if raise_on_blocking_env and not report.compatible:
        blocking_msgs = "; ".join(f.message for f in report.findings if f.blocking)
        raise EnvironmentError(
            f"Environment compatibility check failed: {blocking_msgs}",
            code="COMPAT_BLOCKED",
        )
    return report


def get_system_status(
    *,
    family_name: str | None = None,
    read_metadata: bool = True,
    runner: CommandRunner | None = None,
) -> SystemStatusReport:
    """Gather environment, inventory, and compatibility status via one bridge call."""
    params: dict[str, Any] = {}
    if family_name:
        params["familyName"] = family_name

    raw = invoke_powershell("Test-Compatibility", params, runner=runner)
    env = parse_environment_data(raw.get("environment") or {})
    inventory = parse_inventory_data(
        raw.get("inventory") or {}, read_metadata=read_metadata
    )
    compat = evaluate_compatibility(env, inventory, family_name=family_name)
    return SystemStatusReport(
        environment=env,
        inventory=inventory,
        compatibility=compat,
    )
