"""Tests for task 3.2: JSON configuration loader and validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from khmerfonts.config import DEFAULT_CONFIG_PATH, load_config
from khmerfonts.errors import ConfigError

REPO_ROOT = Path(__file__).resolve().parent.parent
EXAMPLE_PROFILE = REPO_ROOT / "config" / "profile.example.json"


def test_load_defaults_only() -> None:
    cfg = load_config()
    assert cfg.schema_version == 1
    assert cfg.source is None
    assert cfg.family_name is None
    assert cfg.output_directory == "out"
    assert cfg.keep_scripts == ("Khmer", "Latin")
    assert cfg.install.scope == "user"
    assert cfg.install.strategy == "auto"


def test_load_example_profile() -> None:
    assert DEFAULT_CONFIG_PATH.is_file()
    assert EXAMPLE_PROFILE.is_file()
    cfg = load_config(EXAMPLE_PROFILE)
    assert cfg.schema_version == 1
    assert cfg.family_name == "Khmer System Noto"
    assert len(cfg.instances) == 2
    assert cfg.instances[0].name == "Regular"
    assert cfg.instances[0].axes == {"wght": 400.0, "wdth": 100.0}


def test_partial_profile_merges_with_defaults(tmp_path: Path) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "source": "C:/Fonts/Source.ttf",
                "familyName": "My Khmer Font",
                "install": {"strategy": "manual"},
            }
        ),
        encoding="utf-8",
    )
    cfg = load_config(profile)
    assert cfg.source == "C:/Fonts/Source.ttf"
    assert cfg.family_name == "My Khmer Font"
    assert cfg.install.scope == "user"
    assert cfg.install.strategy == "manual"
    assert cfg.verification.corpus == "khmer-basic"


def test_missing_profile_file_raises(tmp_path: Path) -> None:
    with pytest.raises(ConfigError) as exc_info:
        load_config(tmp_path / "missing.json")
    assert exc_info.value.code == "CONFIG_NOT_FOUND"


def test_invalid_json_raises(tmp_path: Path) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_config(bad)
    assert exc_info.value.code == "CONFIG_INVALID_JSON"


@pytest.mark.parametrize(
    ("payload", "expected_path"),
    [
        ({"schemaVersion": 1, "source": "a.ttf", "familyName": "F", "extra": 1}, "$.extra"),
        (
            {
                "schemaVersion": 1,
                "source": "a.ttf",
                "familyName": "F",
                "verification": {"corpus": "khmer-basic", "bogus": True},
            },
            "$.verification.bogus",
        ),
        (
            {
                "schemaVersion": 1,
                "source": "a.ttf",
                "familyName": "F",
                "install": {"scope": "user", "unknown": 1},
            },
            "$.install.unknown",
        ),
        (
            {
                "schemaVersion": 1,
                "source": "a.ttf",
                "familyName": "F",
                "instances": [{"name": "Regular", "axes": {"wght": 400}, "bad": 1}],
            },
            "$.instances[0].bad",
        ),
    ],
)
def test_unknown_keys_rejected_with_json_path(
    tmp_path: Path, payload: dict, expected_path: str
) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_config(profile)
    assert exc_info.value.code == "CONFIG_UNKNOWN_KEY"
    assert expected_path in str(exc_info.value)


@pytest.mark.parametrize(
    ("payload", "expected_path"),
    [
        ({"source": "a.ttf", "familyName": "F"}, "$.schemaVersion"),
        ({"schemaVersion": 1, "familyName": "F"}, "$.source"),
        ({"schemaVersion": 1, "source": "a.ttf"}, "$.familyName"),
    ],
)
def test_missing_required_fields(
    tmp_path: Path, payload: dict, expected_path: str
) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_config(profile)
    assert exc_info.value.code == "CONFIG_MISSING_KEY"
    assert expected_path in str(exc_info.value)


@pytest.mark.parametrize(
    ("payload", "expected_path"),
    [
        ({"schemaVersion": True, "source": "a.ttf", "familyName": "F"}, "$.schemaVersion"),
        ({"schemaVersion": "1", "source": "a.ttf", "familyName": "F"}, "$.schemaVersion"),
        (
            {
                "schemaVersion": 1,
                "source": "a.ttf",
                "familyName": "F",
                "instances": [{"name": "Regular", "axes": {"wght": True}}],
            },
            "$.instances[0].axes.wght",
        ),
        (
            {
                "schemaVersion": 1,
                "source": "a.ttf",
                "familyName": "F",
                "keepScripts": [],
            },
            "$.keepScripts",
        ),
    ],
)
def test_wrong_types_rejected(
    tmp_path: Path, payload: dict, expected_path: str
) -> None:
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigError) as exc_info:
        load_config(profile)
    assert expected_path in str(exc_info.value)


def test_invalid_install_scope_and_strategy(tmp_path: Path) -> None:
    bad_scope = tmp_path / "scope.json"
    bad_scope.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "source": "a.ttf",
                "familyName": "F",
                "install": {"scope": "machine"},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as exc_info:
        load_config(bad_scope)
    assert "$.install.scope" in str(exc_info.value)

    bad_strategy = tmp_path / "strategy.json"
    bad_strategy.write_text(
        json.dumps(
            {
                "schemaVersion": 1,
                "source": "a.ttf",
                "familyName": "F",
                "install": {"strategy": "registry-hack"},
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ConfigError) as exc_info:
        load_config(bad_strategy)
    assert "$.install.strategy" in str(exc_info.value)
