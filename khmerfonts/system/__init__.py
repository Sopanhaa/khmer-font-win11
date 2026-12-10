"""Read-only Windows system inventory and compatibility checks."""

from __future__ import annotations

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

__all__ = [
    "MINIMUM_PER_USER_WINDOWS_BUILD",
    "all_registered_family_names",
    "check_compatibility",
    "find_family_collisions",
    "get_environment",
    "get_inventory",
    "get_system_status",
    "strip_registry_suffix",
]
