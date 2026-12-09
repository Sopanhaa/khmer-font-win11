"""JSON configuration loading and hand-written validation."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Literal, cast

from khmerfonts.errors import ConfigError
from khmerfonts.logging_setup import get_logger
from khmerfonts.model import Config, InstallConfig, InstanceConfig, VerificationConfig

logger = get_logger(__name__)

SUPPORTED_SCHEMA_VERSION = 1
ALLOWED_TOP_KEYS = frozenset(
    {
        "schemaVersion",
        "source",
        "outputDirectory",
        "familyName",
        "instances",
        "keepScripts",
        "verification",
        "install",
    }
)
ALLOWED_INSTANCE_KEYS = frozenset({"name", "axes"})
ALLOWED_VERIFICATION_KEYS = frozenset({"corpus"})
ALLOWED_INSTALL_KEYS = frozenset({"scope", "strategy"})
ALLOWED_INSTALL_SCOPES = frozenset({"user"})
ALLOWED_INSTALL_STRATEGIES = frozenset({"auto", "shell", "manual"})

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "project.defaults.json"


def load_config(
    profile_path: str | Path | None = None,
    *,
    defaults_path: str | Path | None = None,
    require_profile_fields: bool | None = None,
) -> Config:
    """Load and validate configuration from defaults and an optional user profile."""
    resolved_defaults = Path(defaults_path) if defaults_path is not None else DEFAULT_CONFIG_PATH
    defaults_data = _read_json_object(resolved_defaults, label="defaults configuration")
    _validate_raw_mapping(defaults_data, is_profile=False)

    merged = dict(defaults_data)
    if profile_path is not None:
        resolved_profile = Path(profile_path)
        profile_data = _read_json_object(resolved_profile, label="profile configuration")
        _validate_raw_mapping(profile_data, is_profile=True)
        merged = _merge_mappings(defaults_data, profile_data)

    must_require_profile = (
        profile_path is not None
        if require_profile_fields is None
        else require_profile_fields
    )
    config = _build_and_validate_config(merged, require_profile_fields=must_require_profile)
    logger.debug("Loaded configuration (profile=%s)", profile_path)
    return config


def _read_json_object(path: Path, *, label: str) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(
            f"Missing {label} file: {path}",
            code="CONFIG_NOT_FOUND",
            detail="$",
        )
    if not path.is_file():
        raise ConfigError(
            f"Configuration path is not a file: {path}",
            code="CONFIG_NOT_FILE",
            detail="$",
        )
    try:
        raw_text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ConfigError(
            f"Cannot read {label} file '{path}': {exc}",
            code="CONFIG_READ_ERROR",
            detail="$",
        ) from exc

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ConfigError(
            f"Invalid JSON in {label} '{path}' at line {exc.lineno}, column {exc.colno}: {exc.msg}",
            code="CONFIG_INVALID_JSON",
            detail="$",
        ) from exc

    if not isinstance(parsed, dict):
        raise ConfigError(
            f"Configuration at $ must be a JSON object, got {type(parsed).__name__}",
            code="CONFIG_INVALID_TYPE",
            detail="$",
        )
    return parsed


def _validate_raw_mapping(data: dict[str, Any], *, is_profile: bool) -> None:
    _reject_unknown_keys(data, ALLOWED_TOP_KEYS, "$")

    if is_profile and "schemaVersion" not in data:
        raise ConfigError(
            "Missing required configuration key at $.schemaVersion",
            code="CONFIG_MISSING_KEY",
            detail="$.schemaVersion",
        )

    if "verification" in data:
        verification = _require_dict(data["verification"], "$.verification")
        _reject_unknown_keys(verification, ALLOWED_VERIFICATION_KEYS, "$.verification")

    if "install" in data:
        install = _require_dict(data["install"], "$.install")
        _reject_unknown_keys(install, ALLOWED_INSTALL_KEYS, "$.install")

    if "instances" in data:
        instances = data["instances"]
        if not isinstance(instances, list):
            raise ConfigError(
                f"Expected array at $.instances, got {type(instances).__name__}",
                code="CONFIG_INVALID_TYPE",
                detail="$.instances",
            )
        for index, item in enumerate(instances):
            item_path = f"$.instances[{index}]"
            obj = _require_dict(item, item_path)
            _reject_unknown_keys(obj, ALLOWED_INSTANCE_KEYS, item_path)


def _merge_mappings(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        if key in ("verification", "install") and isinstance(base.get(key), dict) and isinstance(value, dict):
            sub = dict(base[key])
            sub.update(value)
            merged[key] = sub
        else:
            merged[key] = value
    return merged


def _build_and_validate_config(
    data: dict[str, Any],
    *,
    require_profile_fields: bool,
) -> Config:
    _reject_unknown_keys(data, ALLOWED_TOP_KEYS, "$")

    schema_version = _require_int(data, "schemaVersion", "$")
    if schema_version != SUPPORTED_SCHEMA_VERSION:
        raise ConfigError(
            f"Unsupported schemaVersion at $.schemaVersion: expected {SUPPORTED_SCHEMA_VERSION}, got {schema_version}",
            code="CONFIG_UNSUPPORTED_VERSION",
            detail="$.schemaVersion",
        )

    source: str | None
    if require_profile_fields or "source" in data:
        source = _require_non_empty_str(data, "source", "$")
    else:
        source = None

    family_name: str | None
    if require_profile_fields or "familyName" in data:
        family_name = _require_non_empty_str(data, "familyName", "$")
    else:
        family_name = None

    output_directory = _require_non_empty_str(data, "outputDirectory", "$")
    instances = _validate_instances(data)
    keep_scripts = _validate_keep_scripts(data)
    verification = _validate_verification(data)
    install = _validate_install(data)

    return Config(
        schema_version=schema_version,
        source=source,
        output_directory=output_directory,
        family_name=family_name,
        instances=instances,
        keep_scripts=keep_scripts,
        verification=verification,
        install=install,
    )


def _validate_instances(data: dict[str, Any]) -> tuple[InstanceConfig, ...]:
    if "instances" not in data:
        raise ConfigError(
            "Missing required configuration key at $.instances",
            code="CONFIG_MISSING_KEY",
            detail="$.instances",
        )
    raw = data["instances"]
    if not isinstance(raw, list):
        raise ConfigError(
            f"Expected array at $.instances, got {type(raw).__name__}",
            code="CONFIG_INVALID_TYPE",
            detail="$.instances",
        )
    result: list[InstanceConfig] = []
    for index, item in enumerate(raw):
        item_path = f"$.instances[{index}]"
        obj = _require_dict(item, item_path)
        _reject_unknown_keys(obj, ALLOWED_INSTANCE_KEYS, item_path)
        name = _require_non_empty_str(obj, "name", item_path)
        if "axes" not in obj:
            raise ConfigError(
                f"Missing required configuration key at {item_path}.axes",
                code="CONFIG_MISSING_KEY",
                detail=f"{item_path}.axes",
            )
        axes_raw = _require_dict(obj["axes"], f"{item_path}.axes")
        if not axes_raw:
            raise ConfigError(
                f"Expected non-empty axis mapping at {item_path}.axes",
                code="CONFIG_INVALID_VALUE",
                detail=f"{item_path}.axes",
            )
        axes: dict[str, float] = {}
        for tag, val in axes_raw.items():
            axis_path = f"{item_path}.axes.{tag}"
            if not tag.strip():
                raise ConfigError(
                    f"Axis tag must be non-empty at {axis_path}",
                    code="CONFIG_INVALID_VALUE",
                    detail=axis_path,
                )
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ConfigError(
                    f"Expected number at {axis_path}, got {type(val).__name__}",
                    code="CONFIG_INVALID_TYPE",
                    detail=axis_path,
                )
            num = float(val)
            if not math.isfinite(num):
                raise ConfigError(
                    f"Axis value must be finite at {axis_path}",
                    code="CONFIG_INVALID_VALUE",
                    detail=axis_path,
                )
            axes[tag] = num
        result.append(InstanceConfig(name=name, axes=axes))
    return tuple(result)


def _validate_keep_scripts(data: dict[str, Any]) -> tuple[str, ...]:
    if "keepScripts" not in data:
        raise ConfigError(
            "Missing required configuration key at $.keepScripts",
            code="CONFIG_MISSING_KEY",
            detail="$.keepScripts",
        )
    raw = data["keepScripts"]
    if not isinstance(raw, list) or not raw:
        raise ConfigError(
            "Expected non-empty array of strings at $.keepScripts",
            code="CONFIG_INVALID_TYPE",
            detail="$.keepScripts",
        )
    scripts: list[str] = []
    for index, item in enumerate(raw):
        item_path = f"$.keepScripts[{index}]"
        if not isinstance(item, str) or not item.strip():
            raise ConfigError(
                f"Expected non-empty string at {item_path}",
                code="CONFIG_INVALID_TYPE",
                detail=item_path,
            )
        scripts.append(item.strip())
    return tuple(scripts)


def _validate_verification(data: dict[str, Any]) -> VerificationConfig:
    if "verification" not in data:
        raise ConfigError(
            "Missing required configuration key at $.verification",
            code="CONFIG_MISSING_KEY",
            detail="$.verification",
        )
    obj = _require_dict(data["verification"], "$.verification")
    _reject_unknown_keys(obj, ALLOWED_VERIFICATION_KEYS, "$.verification")
    corpus = _require_non_empty_str(obj, "corpus", "$.verification")
    return VerificationConfig(corpus=corpus)


def _validate_install(data: dict[str, Any]) -> InstallConfig:
    if "install" not in data:
        raise ConfigError(
            "Missing required configuration key at $.install",
            code="CONFIG_MISSING_KEY",
            detail="$.install",
        )
    obj = _require_dict(data["install"], "$.install")
    _reject_unknown_keys(obj, ALLOWED_INSTALL_KEYS, "$.install")
    scope = _require_non_empty_str(obj, "scope", "$.install")
    if scope not in ALLOWED_INSTALL_SCOPES:
        allowed = ", ".join(sorted(ALLOWED_INSTALL_SCOPES))
        raise ConfigError(
            f"Invalid install scope at $.install.scope: {scope!r} (allowed: {allowed})",
            code="CONFIG_INVALID_VALUE",
            detail="$.install.scope",
        )
    strategy = _require_non_empty_str(obj, "strategy", "$.install")
    if strategy not in ALLOWED_INSTALL_STRATEGIES:
        allowed = ", ".join(sorted(ALLOWED_INSTALL_STRATEGIES))
        raise ConfigError(
            f"Invalid install strategy at $.install.strategy: {strategy!r} (allowed: {allowed})",
            code="CONFIG_INVALID_VALUE",
            detail="$.install.strategy",
        )
    return InstallConfig(
        scope=cast(Literal["user"], scope),
        strategy=cast(Literal["auto", "shell", "manual"], strategy),
    )


def _reject_unknown_keys(
    mapping: dict[str, Any],
    allowed: frozenset[str],
    json_path: str,
) -> None:
    unknown = sorted(set(mapping.keys()) - allowed)
    if unknown:
        first = unknown[0]
        bad_path = f"{json_path}.{first}"
        raise ConfigError(
            f"Unknown configuration key at {bad_path}",
            code="CONFIG_UNKNOWN_KEY",
            detail=bad_path,
        )


def _require_dict(value: Any, json_path: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(
            f"Expected object at {json_path}, got {type(value).__name__}",
            code="CONFIG_INVALID_TYPE",
            detail=json_path,
        )
    return value


def _require_int(mapping: dict[str, Any], key: str, parent_path: str) -> int:
    json_path = f"{parent_path}.{key}"
    if key not in mapping:
        raise ConfigError(
            f"Missing required configuration key at {json_path}",
            code="CONFIG_MISSING_KEY",
            detail=json_path,
        )
    value = mapping[key]
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(
            f"Expected integer at {json_path}, got {type(value).__name__}",
            code="CONFIG_INVALID_TYPE",
            detail=json_path,
        )
    return value


def _require_non_empty_str(mapping: dict[str, Any], key: str, parent_path: str) -> str:
    json_path = f"{parent_path}.{key}"
    if key not in mapping:
        raise ConfigError(
            f"Missing required configuration key at {json_path}",
            code="CONFIG_MISSING_KEY",
            detail=json_path,
        )
    value = mapping[key]
    if not isinstance(value, str):
        raise ConfigError(
            f"Expected string at {json_path}, got {type(value).__name__}",
            code="CONFIG_INVALID_TYPE",
            detail=json_path,
        )
    stripped = value.strip()
    if not stripped:
        raise ConfigError(
            f"Expected non-empty string at {json_path}",
            code="CONFIG_INVALID_VALUE",
            detail=json_path,
        )
    return stripped
