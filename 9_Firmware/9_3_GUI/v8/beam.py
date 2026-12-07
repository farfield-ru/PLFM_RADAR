"""Interactive antenna-pattern tool (steering angle and Kaiser taper)."""

from __future__ import annotations

import math
import time
from typing import TYPE_CHECKING

import numpy as np
from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

from . import antenna
from .colormaps import SPECTRAL, apply_lut, rgba_to_qimage

if TYPE_CHECKING:
    from .display import LiveImageProvider

DB_FLOOR = -40.0
STEER_LIMIT_DEG = 45.0     # README: +/-45 deg electronic steering


def _norm(db: np.ndarray) -> list[float]:
    return [round(float(v), 4) for v in np.clip((db - DB_FLOOR) / -DB_FLOOR, 0, 1)]


class BeamTool(QObject):
    """Exposed to QML as ``beam``; recomputes on change (debounced)."""

    changed = pyqtSignal()
    paramsChanged = pyqtSignal()

    def __init__(self, provider: LiveImageProvider, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._provider = provider
        self._steer = 0.0
        self._beta = antenna.KAISER_BETA
        self._scan = False
        self._rev = 0
        self._e: list[float] = []
        self._h: list[float] = []
        self._stats: dict = {}
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(30)
        self._debounce.timeout.connect(self._compute)
        self._scan_timer = QTimer(self)
        self._scan_timer.setInterval(120)
        self._scan_timer.timeout.connect(self._tick_scan)
        self._t0 = time.perf_counter()
        self._compute()

    @staticmethod
    def azimuth_beamwidth_deg() -> float:
        """Boresight -3 dB width of the phi = 90 deg cut (16-element axis)."""
        th, db = antenna.cut_db(90.0)
        return antenna.hpbw_deg(th, db)

    def _compute(self) -> None:
        th_e, db_e = antenna.cut_db(0.0, self._steer, beta=self._beta)
        th_h, db_h = antenna.cut_db(90.0, beta=self._beta)
        self._e = _norm(db_e)
        self._h = _norm(db_h)
        hm = antenna.heatmap_db(self._steer, beta=self._beta)
        norm = np.clip((hm - DB_FLOOR) / -DB_FLOOR, 0, 1)
        self._provider.publish("antenna", rgba_to_qimage(apply_lut(norm[::-1, :], SPECTRAL)))
        # scan loss relative to boresight peak (element factor + array factor)
        peak0 = float(antenna.pattern(np.array([0.0]), np.array([0.0]), beta=self._beta)[0])
        th0 = math.radians(self._steer)
        peak = float(antenna.pattern(np.array([th0]), np.array([0.0]), th0, beta=self._beta)[0])
        self._stats = {
            "hpbwE": round(antenna.hpbw_deg(th_e, db_e), 2),
            "hpbwH": round(antenna.hpbw_deg(th_h, db_h), 2),
            "pslE": round(antenna.peak_sidelobe_db(db_e), 1),
            "pslH": round(antenna.peak_sidelobe_db(db_h), 1),
            "scanLossDb": round(20 * math.log10(max(peak, 1e-30) / max(peak0, 1e-30)), 2),
            "rows": antenna.N_ELEMS, "cols": antenna.M_ELEMS,
            "elements": antenna.M_ELEMS * antenna.N_ELEMS,
            "freqGHz": antenna.F0 / 1e9, "floorDb": DB_FLOOR,
        }
        self._rev += 1
        self.changed.emit()

    def _tick_scan(self) -> None:
        t = time.perf_counter() - self._t0
        self._steer = round(30.0 * math.sin(2 * math.pi * t / 14.0), 2)
        self.paramsChanged.emit()
        self._compute()

    # ---- QML ---------------------------------------------------------
    def _get_steer(self) -> float:
        return self._steer

    def _set_steer(self, v: float) -> None:
        v = max(-STEER_LIMIT_DEG, min(STEER_LIMIT_DEG, float(v)))
        if v != self._steer:
            self._steer = v
            self.paramsChanged.emit()
            self._debounce.start()

    steer = pyqtProperty(float, _get_steer, _set_steer, notify=paramsChanged)

    def _get_beta(self) -> float:
        return self._beta

    def _set_beta(self, v: float) -> None:
        v = max(0.0, min(10.0, float(v)))
        if v != self._beta:
            self._beta = v
            self.paramsChanged.emit()
            self._debounce.start()

    beta = pyqtProperty(float, _get_beta, _set_beta, notify=paramsChanged)

    def _get_scan(self) -> bool:
        return self._scan

    def _set_scan(self, v: bool) -> None:
        if v != self._scan:
            self._scan = v
            if v:
                self._scan_timer.start()
            else:
                self._scan_timer.stop()
            self.paramsChanged.emit()

    scanning = pyqtProperty(bool, _get_scan, _set_scan, notify=paramsChanged)

    @pyqtSlot()
    def resetDefaults(self) -> None:
        self.scanning = False
        self.steer = 0.0
        self.beta = antenna.KAISER_BETA

    @pyqtProperty(float, constant=True)
    def steerLimit(self) -> float:
        return STEER_LIMIT_DEG

    @pyqtProperty(float, constant=True)
    def defaultBeta(self) -> float:
        return antenna.KAISER_BETA

    @pyqtProperty(int, notify=changed)
    def rev(self) -> int:
        return self._rev

    @pyqtProperty("QVariantList", notify=changed)
    def patternE(self) -> list:
        return self._e

    @pyqtProperty("QVariantList", notify=changed)
    def patternH(self) -> list:
        return self._h

    @pyqtProperty("QVariantMap", notify=changed)
    def stats(self) -> dict:
        return self._stats

    @pyqtProperty("QVariantList", notify=paramsChanged)
    def taper(self) -> list:
        return [round(float(w), 4) for w in antenna.taper_z(round(self._beta, 3))]
