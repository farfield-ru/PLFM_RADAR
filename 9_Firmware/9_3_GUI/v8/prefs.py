"""Persistent operator preferences, exposed to QML as a bindable property map."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QSettings, QStandardPaths, pyqtSignal
from PyQt6.QtQml import QQmlPropertyMap

log = logging.getLogger("v8.prefs")


def _default_record_dir() -> str:
    docs = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    return str(Path(docs or Path.home()) / "AERIS-10" / "recordings")


# key -> default (the default's type is the stored type)
DEFAULTS: dict[str, Any] = {
    # connection
    "mode": "SIM",
    "iface": "FT2232H",
    "replayPath": "",
    "replayInterval": 100,
    "replayLoop": True,
    "autoStart": False,
    # site (same default as v7.dashboard.RadarDashboard)
    "siteLat": 41.9028,
    "siteLon": 12.4964,
    "siteAlt": 0.0,
    "siteHeading": 0.0,
    # recording
    "recordDir": "",
    # display
    "rdColormap": "thermal",
    "wfColormap": "thermal",
    "rdSpanDb": 45.0,
    "rdAutoScale": True,
    "rdShowDetections": True,
    "ppiScan": "auto",           # auto | fixed | rotate
    "ppiPeriod": 4.0,            # s per revolution for the assumed rotation
    "ppiPersistence": 3.2,
    "ppiTrails": True,
    "ppiLabels": True,
    "ppiZoom": 1.0,
    "trackCoast": 3.0,
    "crtEffects": True,
    "uiScale": 1.0,
    # map
    "basemap": "osm",            # osm | esri | none
    "mapZoom": 15.0,
    "mapDim": 0.55,
    "coverageKm": 1.536,
    # host DSP (v7.models.ProcessingConfig)
    "dspClustering": True,
    "dspEps": 100.0,
    "dspMinSamples": 2,
    "dspTracking": True,
    # antenna mount (v8.mount)
    "mountEnabled": False,
    "mountHost": "",             # "" = auto-discover from HELLO beacons
    "mountMotor": True,          # driver ENABLE while linked
    # shell
    "lastView": 0,
    "language": "ru",            # ru | en | auto (system language)
}


def _coerce(raw: Any, default: Any) -> Any:
    """QSettings INI backends return strings; convert back to the default's type."""
    if raw is None:
        return default
    try:
        if isinstance(default, bool):
            return raw if isinstance(raw, bool) else str(raw).lower() in ("1", "true", "yes")
        if isinstance(default, int):
            return int(float(raw))
        if isinstance(default, float):
            return float(raw)
        return str(raw)
    except (TypeError, ValueError):
        return default


class Prefs(QObject):
    """Typed, persisted preferences.

    ``qml_map`` is a ``QQmlPropertyMap`` exposed to QML as ``prefs`` so views
    bind to ``prefs.<key>`` and assign to it; every write is persisted
    immediately and announced through :attr:`changed`.
    """

    changed = pyqtSignal(str)   # key

    def __init__(self, settings: QSettings | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._settings = settings or QSettings()
        self.qml_map = QQmlPropertyMap(self)
        for key, default in DEFAULTS.items():
            self.qml_map.insert(key, _coerce(self._settings.value(f"prefs/{key}"), default))
        if not self.qml_map.value("recordDir"):
            self.qml_map.insert("recordDir", _default_record_dir())
        self.qml_map.valueChanged.connect(self._on_qml_change)

    def _on_qml_change(self, key: str, value: Any) -> None:
        coerced = _coerce(value, DEFAULTS.get(key, value))
        if coerced != value or type(coerced) is not type(value):
            self.qml_map.insert(key, coerced)
        self._settings.setValue(f"prefs/{key}", coerced)
        self.changed.emit(key)

    def get(self, key: str) -> Any:
        """Value with the default's type (QML numbers may arrive as int or float)."""
        value = self.qml_map.value(key)
        return _coerce(value, DEFAULTS[key]) if key in DEFAULTS else value

    def set(self, key: str, value: Any) -> None:
        coerced = _coerce(value, DEFAULTS.get(key, value))
        if self.qml_map.value(key) == coerced:
            return
        self.qml_map.insert(key, coerced)
        self._settings.setValue(f"prefs/{key}", coerced)
        self.changed.emit(key)

    def reset(self) -> None:
        for key, default in DEFAULTS.items():
            self.set(key, default)
        self.set("recordDir", _default_record_dir())

    def sync(self) -> None:
        self._settings.sync()
