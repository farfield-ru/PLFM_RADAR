"""AGC monitor: FPGA status-packet metrics, or the bit-accurate model when none arrive.

With hardware attached, ``StatusResponse`` word 4 carries the inner-loop gain,
peak magnitude and saturation count (``rx_gain_control.v``).  Mock, replay and
SIM sources produce no status packets, so the monitor then runs
``v7.agc_sim.process_agc_frame`` (bit-accurate model of the same RTL) on each
frame, configured from the AGC registers in the Control view.  The active
source is always shown to the operator.
"""

from __future__ import annotations

import time
from collections import deque
from typing import TYPE_CHECKING

import numpy as np
from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal

from radar_protocol import Opcode
from v7.agc_sim import AGCConfig, AGCState, encoding_to_signed, process_agc_frame

if TYPE_CHECKING:
    from radar_protocol import RadarFrame, StatusResponse

    from .registers import RegisterModel

AGC_HISTORY = 256          # same ring-buffer length as the V7 AGC Monitor tab
STATUS_HOLD_S = 2.0        # prefer FPGA status if one arrived this recently


class AgcMonitor(QObject):
    """Exposed to QML as ``agc``."""

    changed = pyqtSignal()

    def __init__(self, registers: RegisterModel, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._registers = registers
        self._state = AGCState()
        self._gain: deque[int] = deque(maxlen=AGC_HISTORY)
        self._peak: deque[int] = deque(maxlen=AGC_HISTORY)
        self._sat: deque[int] = deque(maxlen=AGC_HISTORY)
        self._rms: deque[float] = deque(maxlen=AGC_HISTORY)
        self._enabled = False
        self._source = "NONE"
        self._last_status = -1e9
        self._sat_total = 0

    def reset(self) -> None:
        self._state = AGCState()
        for d in (self._gain, self._peak, self._sat, self._rms):
            d.clear()
        self._source = "NONE"
        self._last_status = -1e9
        self._sat_total = 0
        self.changed.emit()

    def _config(self) -> AGCConfig:
        r = self._registers
        return AGCConfig(enabled=bool(r.value(Opcode.AGC_ENABLE)),
                         target=r.value(Opcode.AGC_TARGET), attack=r.value(Opcode.AGC_ATTACK),
                         decay=r.value(Opcode.AGC_DECAY), holdoff=r.value(Opcode.AGC_HOLDOFF))

    def on_status(self, st: StatusResponse) -> None:
        self._last_status = time.perf_counter()
        self._source = "FPGA"
        self._enabled = bool(st.agc_enable)
        self._push(encoding_to_signed(st.agc_current_gain), st.agc_peak_magnitude,
                   st.agc_saturation_count, None)

    def on_frame(self, frame: RadarFrame) -> None:
        if time.perf_counter() - self._last_status < STATUS_HOLD_S:
            return
        cfg = self._config()
        res = process_agc_frame(np.asarray(frame.range_doppler_i, dtype=np.int16),
                                np.asarray(frame.range_doppler_q, dtype=np.int16),
                                cfg, self._state)
        si = res.shifted_i.astype(np.float64)
        sq = res.shifted_q.astype(np.float64)
        rms = float(np.sqrt(np.mean(si * si + sq * sq))) if si.size else 0.0
        self._source = "MODEL"
        self._enabled = cfg.enabled
        self._push(res.gain_signed, res.peak_mag_8bit, res.saturation_count, rms)

    def _push(self, gain: int, peak: int, sat: int, rms: float | None) -> None:
        self._gain.append(int(gain))
        self._peak.append(int(peak))
        self._sat.append(int(sat))
        self._sat_total += int(sat)
        if rms is not None:
            self._rms.append(rms)
        self.changed.emit()

    # ---- QML ---------------------------------------------------------
    @pyqtProperty(str, notify=changed)
    def source(self) -> str:
        return self._source

    @pyqtProperty(int, constant=True)
    def history(self) -> int:
        return AGC_HISTORY

    @pyqtProperty("QVariantList", notify=changed)
    def gain(self) -> list:
        return [(g + 7) / 14.0 for g in self._gain]

    @pyqtProperty("QVariantList", notify=changed)
    def peak(self) -> list:
        return [p / 255.0 for p in self._peak]

    @pyqtProperty(float, notify=changed)
    def satScale(self) -> float:
        return float(max(max(self._sat, default=0) * 1.3, 5.0))

    @pyqtProperty("QVariantList", notify=changed)
    def sat(self) -> list:
        scale = max(max(self._sat, default=0) * 1.3, 5.0)
        return [s / scale for s in self._sat]

    @pyqtProperty(float, notify=changed)
    def rmsScale(self) -> float:
        return float(max(max(self._rms, default=0.0) * 1.2, 1.0))

    @pyqtProperty("QVariantList", notify=changed)
    def rms(self) -> list:
        scale = max(max(self._rms, default=0.0) * 1.2, 1.0)
        return [round(r / scale, 4) for r in self._rms]

    @pyqtProperty("QVariantMap", notify=changed)
    def now(self) -> dict:
        return {
            "gain": self._gain[-1] if self._gain else 0,
            "peak": self._peak[-1] if self._peak else 0,
            "sat": self._sat[-1] if self._sat else 0,
            "rms": round(self._rms[-1], 1) if self._rms else 0.0,
            "satTotal": self._sat_total,
            "enabled": self._enabled,
            "holdoff": self._state.holdoff_counter,
            "samples": len(self._gain),
        }
