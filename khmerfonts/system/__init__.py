"""Read-only Windows system inventory and compatibility checks."""

from __future__ import annotations

from khmerfonts.system.backup import create_backup
from khmerfonts.system.compatibility import (
    MINIMUM_PER_USER_WINDOWS_BUILD,
    check_compatibility,
    get_environment,
    get_system_status,
)
from khmerfonts.system.inventory import (
    all_registered_family_names,
    find_family_collisions,
    get_inventory,
    strip_registry_suffix,
)
from khmerfonts.system.operations import (
    install_from_build_report,
    remove_installed_font,
)
from khmerfonts.system.restore import (
    load_and_verify_backup_manifest,
    restore_backup,
)

__all__ = [
    "MINIMUM_PER_USER_WINDOWS_BUILD",
    "all_registered_family_names",
    "check_compatibility",
    "create_backup",
    "find_family_collisions",
    "get_environment",
    "get_inventory",
    "get_system_status",
    "install_from_build_report",
    "load_and_verify_backup_manifest",
    "remove_installed_font",
    "restore_backup",
    "strip_registry_suffix",
]
