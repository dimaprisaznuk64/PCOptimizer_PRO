from __future__ import annotations

import logging
from collections.abc import Iterable
from time import time

from .base import Backend, SensorUnavailable
from .hwinfo import HwinfoReader
from .lhm_backend import LhmReader
from .nvml_backend import NvmlBackend
from .psutil_backend import PsutilBackend
from .thermal_backend import ThermalBackend
from .types import Snapshot

log = logging.getLogger("pcoptimizer.sensors.manager")

AUTO_BACKENDS = (PsutilBackend, NvmlBackend, ThermalBackend)


class SensorManager:
    def __init__(self, backends: Iterable[Backend] = (), unavailable: dict[str, str] | None = None) -> None:
        self._backends = list(backends)
        self._unavailable = dict(unavailable or {})

    @classmethod
    def with_defaults(cls) -> SensorManager:
        backends: list[Backend] = []
        unavailable: dict[str, str] = {}
        for factory in AUTO_BACKENDS:
            try:
                if factory is ThermalBackend:
                    backends.append(factory(LhmReader(), hwinfo_reader=HwinfoReader()))
                else:
                    backends.append(factory())
            except SensorUnavailable as e:
                # Thermal (ACPI) sensors are optional on many boards; their
                # unavailability is expected and surfaced as missing data, not
                # as a warning.
                if factory.name != "thermal":
                    unavailable[factory.name] = str(e)
        return cls(backends, unavailable)

    @classmethod
    def mock(cls) -> SensorManager:
        from .mock_backend import MockBackend

        return cls([MockBackend()])

    @property
    def backend_names(self) -> tuple[str, ...]:
        return tuple(b.name for b in self._backends)

    def snapshot(self) -> Snapshot:
        data: dict[str, object] = {}
        errors = dict(self._unavailable)
        for backend in self._backends:
            try:
                part = backend.collect()
            except Exception as e:
                log.debug("sensor backend %s failed", backend.name, exc_info=True)
                if backend.name != "thermal":
                    errors[backend.name] = str(e) or type(e).__name__
                continue
            for key, value in part.items():
                if value is None or key in data:
                    continue
                data[key] = value
        return Snapshot(ts=time(), errors=errors, **data)  # type: ignore[arg-type]

    def close(self) -> None:
        for backend in self._backends:
            try:
                backend.close()
            except Exception:
                log.debug("sensor backend %s close failed", backend.name, exc_info=True)
