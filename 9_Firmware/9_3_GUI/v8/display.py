"""Frame-derived display data: textures (range-Doppler, waterfall, PPI) and traces.

The QML scene graph draws everything on the GPU (Qt Quick Shapes for vector
traces, textures for heatmaps).  This module only reduces data: dB scaling,
LUT colouring into small textures, cuts through the range-Doppler map and
history buffers.
"""

from __future__ import annotations

import math
import threading
import time
from collections import deque
from typing import TYPE_CHECKING

import numpy as np
from PyQt6.QtCore import QObject, QSize, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage
from PyQt6.QtQuick import QQuickImageProvider

from radar_protocol import NUM_DOPPLER_BINS, NUM_RANGE_BINS, WATERFALL_DEPTH

from .colormaps import LUTS, apply_lut, normalize_db, rgba_to_qimage
from .ppi import PPIRenderer, PPIReturn

if TYPE_CHECKING:
    from collections.abc import Callable

    from radar_protocol import RadarFrame

    from .prefs import Prefs


class LiveImageProvider(QQuickImageProvider):
    """Serves the latest QImage per channel at ``image://live/<channel>/<rev>``."""

    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._images: dict[str, QImage] = {}
        self._lock = threading.Lock()

    def publish(self, channel: str, image: QImage) -> None:
        with self._lock:
            self._images[channel] = image

    def image(self, channel: str) -> QImage | None:
        with self._lock:
            return self._images.get(channel)

    def requestImage(self, image_id: str, requested_size: QSize):
        channel = image_id.split("/", 1)[0]
        img = self.image(channel)
        if img is None:
            img = QImage(1, 1, QImage.Format.Format_RGBA8888)
            img.fill(0)
        if requested_size.isValid() and not requested_size.isEmpty():
            img = img.scaled(requested_size)
        return img, img.size()


class _EmaPeak:
    """EMA-smoothed peak so colour scales don't flicker (as V65's _vmax_ema)."""

    def __init__(self, alpha: float = 0.15) -> None:
        self.alpha = alpha
        self.value: float | None = None

    def update(self, x: float) -> float:
        self.value = x if self.value is None else self.alpha * x + (1 - self.alpha) * self.value
        return self.value

    def reset(self) -> None:
        self.value = None


def _rounded(arr: np.ndarray, digits: int = 4) -> list[float]:
    return [round(float(v), digits) for v in arr]


def _norm01(db: np.ndarray, lo: float, hi: float) -> np.ndarray:
    return np.clip((db - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


class FrameDisplay(QObject):
    """Exposed to QML as ``display``."""

    frameChanged = pyqtSignal()
    ppiChanged = pyqtSignal()
    cursorChanged = pyqtSignal()
    optionsChanged = pyqtSignal()

    def __init__(self, provider: LiveImageProvider, prefs: Prefs,
                 beam_azimuth: Callable[[float], float],
                 ppi_returns: Callable[[], list[PPIReturn] | None],
                 max_range_m: float, beamwidth_deg: float,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._provider = provider
        self._prefs = prefs
        self._beam_azimuth = beam_azimuth
        self._ppi_returns = ppi_returns
        self._t0 = time.perf_counter()

        self._frozen = False
        self._has_frame = False
        self._rd_rev = self._wf_rev = self._ppi_rev = 0
        self._rd_peak = _EmaPeak()
        self._wf_peak = _EmaPeak(0.1)
        self._rd_lo, self._rd_hi = 0.0, 1.0
        self._db = np.zeros((NUM_RANGE_BINS, NUM_DOPPLER_BINS))
        self._det_mask = np.zeros((NUM_RANGE_BINS, NUM_DOPPLER_BINS), dtype=bool)
        self._detections: list[dict] = []
        self._detection_count = 0
        self._frame_number = 0
        self._peak = (0, 0)
        self._pinned: tuple[int, int] | None = None
        self._range_profile = np.zeros(NUM_RANGE_BINS)
        self._range_hold = np.zeros(NUM_RANGE_BINS)
        self._ppi_video = np.zeros(NUM_RANGE_BINS)
        self._rp_lo = self._rp_hi = 0.0
        self._waterfall: deque[np.ndarray] = deque(
            [np.zeros(NUM_RANGE_BINS)] * WATERFALL_DEPTH, maxlen=WATERFALL_DEPTH)
        self._wf_paused = False

        self._ppi = PPIRenderer(max_range_m=max_range_m, beamwidth_deg=beamwidth_deg)
        self._ppi.set_zoom(float(prefs.get("ppiZoom")))
        self._ppi_active = False
        self._ppi_timer = QTimer(self)
        self._ppi_timer.setInterval(33)
        self._ppi_timer.timeout.connect(self._tick_ppi)
        self._ppi_timer.start()

        self._publish_colorbars()
        self._prefs.changed.connect(self._on_pref)

    # ------------------------------------------------------------------
    def _on_pref(self, key: str) -> None:
        if key == "ppiZoom":
            self._ppi.set_zoom(float(self._prefs.get("ppiZoom")))
            return
        if key in ("rdColormap", "rdSpanDb", "rdAutoScale", "wfColormap"):
            self._render_rd()
            self._render_wf()
            self.frameChanged.emit()

    def _publish_colorbars(self) -> None:
        for name, lut in LUTS.items():
            bar = lut[::-1].reshape(256, 1, 4).copy()
            bar[:, :, 3] = 255
            self._provider.publish(f"cbar_{name}", rgba_to_qimage(bar))
        tile = np.zeros((4, 1, 4), dtype=np.uint8)     # CRT scanline tile
        tile[0, 0] = (0, 0, 0, 90)
        tile[1, 0] = (0, 0, 0, 30)
        self._provider.publish("scanlines", rgba_to_qimage(tile))

    def _lut(self, key: str) -> np.ndarray:
        return LUTS.get(str(self._prefs.get(key)), LUTS["thermal"])

    def reset(self) -> None:
        """New session: drop history and colour-scale memory."""
        self._rd_peak.reset()
        self._wf_peak.reset()
        self._range_hold[:] = 0.0
        for row in self._waterfall:
            row[:] = 0.0
        self._ppi.clear()
        self._pinned = None
        self._has_frame = False
        self._detections = []
        self._detection_count = 0
        self._render_rd()
        self._render_wf()
        self.frameChanged.emit()
        self.cursorChanged.emit()

    # ==================================================================
    # frames
    # ==================================================================
    def on_frame(self, frame: RadarFrame) -> None:
        if self._frozen:
            return
        self._has_frame = True
        self._frame_number = int(frame.frame_number)
        self._detection_count = int(frame.detection_count)
        mag = np.asarray(frame.magnitude, dtype=np.float64)
        self._db = 20.0 * np.log10(np.abs(mag) + 1.0)
        self._rd_peak.update(float(self._db.max()) if self._db.size else 1.0)
        self._det_mask = np.asarray(frame.detections) > 0
        det = np.argwhere(self._det_mask)[:512]
        self._detections = [{"r": int(r), "d": int(d)} for r, d in det]
        r, d = np.unravel_index(int(np.argmax(mag)), mag.shape)
        self._peak = (int(r), int(d))

        rp = np.abs(np.asarray(frame.range_profile, dtype=np.float64))
        rp_db = 20.0 * np.log10(rp + 1.0)
        self._rp_lo = float(np.percentile(rp_db, 10))
        self._rp_hi = max(float(rp_db.max()), self._rp_lo + 1e-6)
        self._range_profile = _norm01(rp_db, self._rp_lo, self._rp_hi)
        self._range_hold = np.maximum(self._range_hold * 0.985, self._range_profile)
        # PPI video: strongest Doppler cell per range bin on the R-D colour scale
        hi = self._rd_peak.value if self._rd_peak.value is not None else float(self._db.max())
        lo = max(float(np.percentile(self._db, 50.0)), hi - float(self._prefs.get("rdSpanDb")))
        self._ppi_video = _norm01(self._db.max(axis=1), lo, hi) ** 1.5
        if not self._wf_paused:
            self._waterfall.appendleft(rp)
        self._render_rd()
        self._render_wf()
        self.frameChanged.emit()

    def _render_rd(self) -> None:
        db = self._db
        hi = self._rd_peak.value if self._rd_peak.value is not None else float(db.max())
        span = float(self._prefs.get("rdSpanDb"))
        if self._prefs.get("rdAutoScale"):
            lo = float(np.percentile(db, 35.0)) if db.size else 0.0
            lo = max(lo, hi - span)
        else:
            lo = hi - span
        self._rd_lo, self._rd_hi = lo, hi
        norm = _norm01(db, lo, hi)
        # texture: width = Doppler, height = range, range 0 at the bottom
        self._provider.publish("rd", rgba_to_qimage(apply_lut(norm[::-1, :],
                                                              self._lut("rdColormap"))))
        self._rd_rev += 1

    def _render_wf(self) -> None:
        wf = np.array(self._waterfall)
        peak = self._wf_peak.update(20.0 * math.log10(float(wf.max()) + 1.0))
        norm, _, _ = normalize_db(wf, floor_pct=25.0, ceiling=peak,
                                  max_span_db=float(self._prefs.get("rdSpanDb")))
        self._provider.publish("wf", rgba_to_qimage(apply_lut(norm, self._lut("wfColormap"))))
        self._wf_rev += 1

    # ==================================================================
    # PPI
    # ==================================================================
    def set_ppi_active(self, active: bool) -> None:
        self._ppi_active = active

    def _tick_ppi(self) -> None:
        if not self._ppi_active:
            return
        t = time.perf_counter() - self._t0
        persistence = float(self._prefs.get("ppiPersistence"))
        returns = self._ppi_returns()
        # Frames carry no azimuth: their video is painted along the beam.  SIM targets
        # are unrelated to the SIM frames, so in SIM only the target returns are painted.
        video = self._ppi_video if self._has_frame and returns is None else np.zeros(NUM_RANGE_BINS)
        self._ppi.sweep(t, self._beam_azimuth(t), video, returns or (), persistence)
        self._provider.publish("ppi", rgba_to_qimage(self._ppi.render(t, persistence)))
        self._ppi_rev += 1
        self.ppiChanged.emit()

    def scope_time(self) -> float:
        return time.perf_counter() - self._t0

    @pyqtSlot()
    def clearPpi(self) -> None:
        self._ppi.clear()

    # ==================================================================
    # QML API
    # ==================================================================
    def _cell(self) -> tuple[int, int]:
        return self._pinned if self._pinned is not None else self._peak

    @pyqtSlot(int, int, result="QVariantMap")
    def cellInfo(self, r: int, d: int) -> dict:
        if not (0 <= r < NUM_RANGE_BINS and 0 <= d < NUM_DOPPLER_BINS):
            return {}
        return {"r": r, "d": d, "db": round(float(self._db[r, d]), 1),
                "det": bool(self._det_mask[r, d])}

    @pyqtSlot(int, int)
    def pin(self, r: int, d: int) -> None:
        self._pinned = (max(0, min(r, NUM_RANGE_BINS - 1)), max(0, min(d, NUM_DOPPLER_BINS - 1)))
        self.cursorChanged.emit()
        self.frameChanged.emit()

    @pyqtSlot()
    def unpin(self) -> None:
        self._pinned = None
        self.cursorChanged.emit()
        self.frameChanged.emit()

    @pyqtSlot()
    def resetHold(self) -> None:
        self._range_hold[:] = self._range_profile
        self.frameChanged.emit()

    def _get_frozen(self) -> bool:
        return self._frozen

    def _set_frozen(self, v: bool) -> None:
        if v != self._frozen:
            self._frozen = v
            self.optionsChanged.emit()

    frozen = pyqtProperty(bool, _get_frozen, _set_frozen, notify=optionsChanged)

    def _get_wf_paused(self) -> bool:
        return self._wf_paused

    def _set_wf_paused(self, v: bool) -> None:
        if v != self._wf_paused:
            self._wf_paused = v
            self.optionsChanged.emit()

    waterfallPaused = pyqtProperty(bool, _get_wf_paused, _set_wf_paused, notify=optionsChanged)

    @pyqtProperty(bool, notify=frameChanged)
    def hasFrame(self) -> bool:
        return self._has_frame

    @pyqtProperty(int, notify=frameChanged)
    def rdRev(self) -> int:
        return self._rd_rev

    @pyqtProperty(int, notify=frameChanged)
    def wfRev(self) -> int:
        return self._wf_rev

    @pyqtProperty(int, notify=ppiChanged)
    def ppiRev(self) -> int:
        return self._ppi_rev

    @pyqtProperty(float, notify=frameChanged)
    def rdLoDb(self) -> float:
        return round(self._rd_lo, 1)

    @pyqtProperty(float, notify=frameChanged)
    def rdHiDb(self) -> float:
        return round(self._rd_hi, 1)

    @pyqtProperty(float, notify=frameChanged)
    def rpLoDb(self) -> float:
        return round(self._rp_lo, 1)

    @pyqtProperty(float, notify=frameChanged)
    def rpHiDb(self) -> float:
        return round(self._rp_hi, 1)

    @pyqtProperty("QVariantList", notify=frameChanged)
    def rangeProfile(self) -> list:
        return _rounded(self._range_profile)

    @pyqtProperty("QVariantList", notify=frameChanged)
    def rangeHold(self) -> list:
        return _rounded(self._range_hold)

    @pyqtProperty("QVariantList", notify=frameChanged)
    def dopplerCut(self) -> list:
        r, _ = self._cell()
        return _rounded(_norm01(self._db[r, :], self._rd_lo, self._rd_hi))

    @pyqtProperty("QVariantList", notify=frameChanged)
    def rangeCut(self) -> list:
        _, d = self._cell()
        return _rounded(_norm01(self._db[:, d], self._rd_lo, self._rd_hi))

    @pyqtProperty("QVariantList", notify=frameChanged)
    def detections(self) -> list:
        return self._detections

    @pyqtProperty(int, notify=frameChanged)
    def detectionCount(self) -> int:
        return self._detection_count

    @pyqtProperty(int, notify=frameChanged)
    def frameNumber(self) -> int:
        return self._frame_number

    @pyqtProperty(int, notify=frameChanged)
    def peakRangeBin(self) -> int:
        return self._peak[0]

    @pyqtProperty(int, notify=frameChanged)
    def peakDopplerBin(self) -> int:
        return self._peak[1]

    @pyqtProperty(float, notify=frameChanged)
    def peakDb(self) -> float:
        return round(float(self._db[self._peak]), 1)

    @pyqtProperty(bool, notify=cursorChanged)
    def pinned(self) -> bool:
        return self._pinned is not None

    @pyqtProperty(int, notify=frameChanged)
    def cutRangeBin(self) -> int:
        return self._cell()[0]

    @pyqtProperty(int, notify=frameChanged)
    def cutDopplerBin(self) -> int:
        return self._cell()[1]

    @pyqtProperty(float, notify=frameChanged)
    def cutDb(self) -> float:
        return round(float(self._db[self._cell()]), 1)

    @pyqtProperty("QVariantList", constant=True)
    def colormaps(self) -> list:
        return list(LUTS)

    @pyqtProperty(int, constant=True)
    def waterfallDepth(self) -> int:
        return WATERFALL_DEPTH
