"""Make ``pyezvizapi`` cope with values it does not know.

The library turns some numbers of the device record into enum members, for
example ``SoundMode(alarmSoundMode)``. A device that reports a number the
library has never seen (a CP5 sends 5) makes ``EzvizCamera.status()`` raise
``ValueError`` and the whole status read fails. Every enum of the library that
has an ``UNKNOWN`` member now maps such numbers to it.
"""

from __future__ import annotations

import logging
from enum import Enum

_LOGGER = logging.getLogger(__name__)

_MARK = "_ezviz_instant_bell_tolerant"


# Old module path -> new module path(s) in pyezvizapi 2.6. Several targets are
# merged into one alias module, in order (later ones add missing names).
_MODULE_ALIASES: dict[str, tuple[str, ...]] = {
    "pyezvizapi.camera": ("pyezvizapi.devices.camera",),
    "pyezvizapi.cas": ("pyezvizapi.cloud.cas",),
    "pyezvizapi.cloud_stream": ("pyezvizapi.streaming.cloud.bootstrap",),
    "pyezvizapi.local_stream": ("pyezvizapi.streaming.local.session",),
    "pyezvizapi.stream": (
        "pyezvizapi.streaming.cloud.protocol",
        "pyezvizapi.streaming.cloud.transport",
        "pyezvizapi.streaming.media.mpegps",
        "pyezvizapi.exceptions",
    ),
}


def ensure_utils_compat() -> None:
    """Make the pre-2.6 import paths of pyezvizapi work on pyezvizapi 2.6+.

    2.6 moved most modules (``pyezvizapi.stream``, ``.camera``, ``.cas``,
    ``.cloud_stream``, ``.local_stream``) and dropped ``compute_motion_from_alarm``
    from ``pyezvizapi.utils``. Each old path that no longer imports is mapped to
    its new home, so the rest of the integration keeps its imports. Safe to
    call many times; does nothing on an old library.
    """
    import importlib
    import sys
    import types

    import pyezvizapi.utils as utils

    if not hasattr(utils, "compute_motion_from_alarm"):
        try:
            from pyezvizapi._shared.alarm_time import compute_motion_from_alarm
        except ImportError:  # unknown layout: report "no motion" rather than fail
            def compute_motion_from_alarm(*_a, **_kw):  # type: ignore[misc]
                return False, 0.0, None
        setattr(utils, "compute_motion_from_alarm", compute_motion_from_alarm)

    for old, targets in _MODULE_ALIASES.items():
        if old in sys.modules:
            continue
        try:
            importlib.import_module(old)
            continue  # the old path still exists
        except ImportError:
            pass
        modules = []
        for target in targets:
            try:
                modules.append(importlib.import_module(target))
            except ImportError as err:
                _LOGGER.debug("pyezvizapi compat: %s not importable: %s", target, err)
        if not modules:
            continue
        if len(modules) == 1:
            sys.modules[old] = modules[0]
        else:
            alias = types.ModuleType(old)
            for mod in modules:
                for key, value in vars(mod).items():
                    if not key.startswith("__"):
                        alias.__dict__.setdefault(key, value)
            sys.modules[old] = alias
        parent, _, child = old.rpartition(".")
        setattr(sys.modules[parent], child, sys.modules[old])


def _unknown(cls: type[Enum], value: object) -> Enum:
    _LOGGER.debug("%s has no member for %r, using UNKNOWN", cls.__name__, value)
    return cls.UNKNOWN  # type: ignore[attr-defined]


def tolerate_unknown_enum_values() -> list[str]:
    """Patch the library's enums once. Return the names changed. Call after importing ``pyezvizapi``."""
    ensure_utils_compat()
    import pyezvizapi.constants as constants

    changed: list[str] = []
    for name, cls in vars(constants).items():
        if not (isinstance(cls, type) and issubclass(cls, Enum)) or cls is Enum:
            continue
        if "UNKNOWN" not in cls.__members__ or getattr(cls, _MARK, False):
            continue
        cls._missing_ = classmethod(_unknown)  # type: ignore[assignment]
        type.__setattr__(cls, _MARK, True)
        changed.append(name)
    return changed
