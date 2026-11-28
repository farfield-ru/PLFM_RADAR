"""QML-facing backend: turns frames and tracks into chart-ready data.

The QML scene graph does all drawing on the GPU (Qt Quick Shapes for vector
traces, textures for heatmaps).  This module only reduces data: dB scaling,
LUT colouring into small textures, polar/geo coordinate conversion, and
history buffers.
"""

from __future__ import annotations

import contextlib
import logging
import math
import threading
import time
from collections import deque
from typing import TYPE_CHECKING

import numpy as np
from PyQt6.QtCore import QObject, QSize, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage
from PyQt6.QtQuick import QQuickImageProvider

from radar_protocol import NUM_DOPPLER_BINS, NUM_RANGE_BINS, WATERFALL_DEPTH, RadarFrame
from v7.agc_sim import AGCConfig, AGCState, process_agc_frame
from v7.models import (
    FILTERPY_AVAILABLE, FTDI_AVAILABLE, SCIPY_AVAILABLE, SKLEARN_AVAILABLE,
    USB_AVAILABLE, RadarSettings, RadarTarget, WaveformConfig,
)

from . import antenna
from .colormaps import (
    PHOSPHOR, SPECTRAL, THERMAL, apply_lut, normalize_db, rgba_to_qimage,
)
from .ppi import PPIRenderer, PPIReturn, polar_to_unit_xy
from .sources import FrameHub, TrackHub
from .theme import velocity_color

if TYPE_CHECKING:
    from pathlib import Path

log = logging.getLogger("showcase.backend")

AGC_HISTORY = 256          # same ring-buffer length as the V7 AGC Monitor tab
TRAIL_LENGTH = 30          # same as v7/map_widget.py maxTrailLength
MAP_VIEW_SCALE = 1.18      # map half-width = coverage radius * scale
ANTENNA_DB_FLOOR = -40.0
RD_SPAN_DB = 45.0          # displayed dynamic range of RD map / waterfall


# ======================================================================
# Image provider: Python-rendered textures, uploaded to the GPU by Qt Quick
# ======================================================================
class LiveImageProvider(QQuickImageProvider):
    """Serves the latest QImage per channel at ``image://live/<channel>/<rev>``."""

    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self._images: dict[str, QImage] = {}
        self._lock = threading.Lock()

    def publish(self, channel: str, image: QImage) -> None:
        with self._lock:
            self._images[channel] = image

    def requestImage(self, image_id: str, requested_size: QSize):
        channel = image_id.split("/", 1)[0]
        with self._lock:
            img = self._images.get(channel)
        if img is None:
            img = QImage(1, 1, QImage.Format.Format_RGBA8888)
            img.fill(0)
        if requested_size.isValid() and not requested_size.isEmpty():
            img = img.scaled(requested_size)
        return img, img.size()


class _EmaPeak:
    """EMA-smoothed peak so colour scales don't flicker (as in V65 _vmax_ema)."""

    def __init__(self, alpha: float = 0.15) -> None:
        self.alpha = alpha
        self.value: float | None = None

    def update(self, x: float) -> float:
        self.value = x if self.value is None else self.alpha * x + (1 - self.alpha) * self.value
        return self.value


class _LogBridge(QObject):
    line = pyqtSignal(str)


class _QtLogHandler(logging.Handler):
    def __init__(self, bridge: _LogBridge) -> None:
        super().__init__()
        self._bridge = bridge
        self.setFormatter(logging.Formatter("%(asctime)s %(levelname).1s %(name)s: %(message)s",
                                            "%H:%M:%S"))

    def emit(self, record: logging.LogRecord) -> None:
        with contextlib.suppress(RuntimeError):  # bridge deleted during shutdown
            self._bridge.line.emit(self.format(record))


def _norm_list(arr: np.ndarray, digits: int = 4) -> list[float]:
    return [round(float(v), digits) for v in arr]


# ======================================================================
class ShowcaseBackend(QObject):
    """Single object exposed to QML as ``radar``."""

    frameChanged = pyqtSignal()
    ppiChanged = pyqtSignal()
    tracksChanged = pyqtSignal()
    agcChanged = pyqtSignal()
    antennaChanged = pyqtSignal()
    statsChanged = pyqtSignal()
    logChanged = pyqtSignal()
    sourceChanged = pyqtSignal()
    activeSceneChanged = pyqtSignal()
    selectionChanged = pyqtSignal()

    def __init__(self, provider: LiveImageProvider, replay_path: Path | None = None,
                 initial_source: str = "DEMO", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._provider = provider
        self._t0 = time.monotonic()

        # ---- physical constants (derived, never hard-coded) -----------
        self._wf = WaveformConfig()
        self._settings = RadarSettings()
        self._range_per_bin = self._wf.range_resolution_m
        self._max_range = self._wf.max_range_m
        self._vel_per_bin = self._wf.velocity_resolution_mps
        self._coverage = self._settings.coverage_radius

        # ---- frame-derived state -------------------------------------
        self._rd_rev = 0
        self._wf_rev = 0
        self._rd_peak = _EmaPeak()
        self._wf_peak = _EmaPeak(0.1)
        self._rd_lo = 0.0
        self._rd_hi = 1.0
        self._waterfall: deque[np.ndarray] = deque(
            [np.zeros(NUM_RANGE_BINS)] * WATERFALL_DEPTH, maxlen=WATERFALL_DEPTH)
        self._range_profile: list[float] = [0.0] * NUM_RANGE_BINS
        self._range_profile_np = np.zeros(NUM_RANGE_BINS)
        self._range_hold = np.zeros(NUM_RANGE_BINS)
        self._doppler: list[float] = [0.0] * NUM_DOPPLER_BINS
        self._detections: list[dict] = []
        self._frame_number = 0
        self._detection_count = 0
        self._peak_rbin = 0
        self._peak_dbin = 0
        self._frame_times: deque[float] = deque(maxlen=40)
        self._frames_total = 0

        # ---- AGC (bit-accurate rx_gain_control model from v7.agc_sim) ---
        self._agc_cfg = AGCConfig(enabled=True)
        self._agc_state = AGCState()
        self._agc_gain: deque[int] = deque(maxlen=AGC_HISTORY)
        self._agc_peak: deque[int] = deque(maxlen=AGC_HISTORY)
        self._agc_sat: deque[int] = deque(maxlen=AGC_HISTORY)
        self._agc_rms: deque[float] = deque(maxlen=AGC_HISTORY)

        # ---- tracks --------------------------------------------------
        self._tracks: list[RadarTarget] = []
        self._track_maps: list[dict] = []
        self._map_trails: dict[int, deque] = {}
        self._ppi_trails: dict[int, deque] = {}
        self._selected_id = -1

        # ---- PPI -----------------------------------------------------
        self._ppi = PPIRenderer(max_range_m=self._max_range)
        self._ppi_rev = 0
        self._sweep = 0.0

        # ---- antenna -------------------------------------------------
        self._steer = 0.0
        self._ant_rev = 0
        self._pattern_e: list[float] = []
        self._pattern_h: list[float] = []
        self._hpbw_e = 0.0
        self._hpbw_h = 0.0
        self._psl_e = 0.0
        self._compute_antenna(force_heatmap=True)
        th_h, db_h = antenna.cut_db(90.0)
        self._pattern_h = self._antenna_norm(db_h)
        self._hpbw_h = antenna.hpbw_deg(th_h, db_h)

        # ---- log -----------------------------------------------------
        self._log_lines: deque[str] = deque(maxlen=200)
        self._log_bridge = _LogBridge(self)
        self._log_bridge.line.connect(self._on_log_line)
        self._log_handler = _QtLogHandler(self._log_bridge)
        logging.getLogger().addHandler(self._log_handler)

        self._active_scene = "ops"

        # ---- data sources --------------------------------------------
        self._frames = FrameHub(replay_path, self)
        self._frames.frameArrived.connect(self._on_frame)
        self._frames.sourceChanged.connect(lambda _n: self.sourceChanged.emit())
        self._tracks_hub = TrackHub(parent=self)
        self._tracks_hub.tracksUpdated.connect(self._on_tracks)

        # ---- timers --------------------------------------------------
        self._ppi_timer = QTimer(self)
        self._ppi_timer.setInterval(33)
        self._ppi_timer.timeout.connect(self._tick_ppi)
        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(500)
        self._stats_timer.timeout.connect(self.statsChanged)
        self._ant_timer = QTimer(self)
        self._ant_timer.setInterval(120)
        self._ant_timer.timeout.connect(self._tick_antenna)

        self._publish_static_images()
        self._initial_source = initial_source

    # ==================================================================
    # lifecycle
    # ==================================================================
    @pyqtSlot()
    def start(self) -> None:
        if not self._frames.switch(self._initial_source):
            for name in FrameHub.SOURCES:
                if self._frames.switch(name):
                    break
        self._tracks_hub.start()
        self._ppi_timer.start()
        self._stats_timer.start()
        self._ant_timer.start()

    @pyqtSlot()
    def shutdown(self) -> None:
        self._ppi_timer.stop()
        self._stats_timer.stop()
        self._ant_timer.stop()
        self._tracks_hub.stop()
        self._frames.stop()
        logging.getLogger().removeHandler(self._log_handler)

    # ==================================================================
    # frame processing
    # ==================================================================
    def _on_frame(self, frame: RadarFrame) -> None:
        now = time.monotonic()
        self._frame_times.append(now)
        self._frames_total += 1
        self._frame_number = int(frame.frame_number)
        self._detection_count = int(frame.detection_count)

        mag = np.asarray(frame.magnitude, dtype=np.float64)
        peak_db = 20.0 * math.log10(float(mag.max()) + 1.0) if mag.size else 1.0
        norm, lo, hi = normalize_db(mag, floor_pct=35.0, ceiling=self._rd_peak.update(peak_db),
                                    max_span_db=RD_SPAN_DB)
        self._rd_lo, self._rd_hi = lo, hi

        # Range-Doppler texture: width = Doppler, height = range, range 0 at the bottom
        self._provider.publish("rd", rgba_to_qimage(apply_lut(norm[::-1, :], THERMAL)))
        self._rd_rev += 1

        # CFAR / threshold detections as vector overlay markers
        det = np.argwhere(np.asarray(frame.detections) > 0)[:256]
        self._detections = [{"r": int(r), "d": int(d)} for r, d in det]

        # Peak cell -> Doppler spectrum cut (V6 demo "Doppler Spectrum")
        rbin, dbin = np.unravel_index(int(np.argmax(mag)), mag.shape)
        self._peak_rbin, self._peak_dbin = int(rbin), int(dbin)
        self._doppler = _norm_list(norm[rbin, :])

        # Range profile (A-scope) + decaying max-hold
        rp = np.asarray(frame.range_profile, dtype=np.float64)
        rp_db = 20.0 * np.log10(np.abs(rp) + 1.0)
        rp_lo = float(np.percentile(rp_db, 10))
        rp_hi = max(float(rp_db.max()), rp_lo + 1e-6)
        rp_norm = np.clip((rp_db - rp_lo) / (rp_hi - rp_lo), 0, 1)
        self._range_profile_np = rp_norm
        self._range_profile = _norm_list(rp_norm)
        self._range_hold = np.maximum(self._range_hold * 0.985, rp_norm)

        # Waterfall (newest row on top), shared dB scale over the whole buffer
        self._waterfall.appendleft(rp)
        wf = np.array(self._waterfall)
        wf_peak = self._wf_peak.update(20.0 * math.log10(float(wf.max()) + 1.0))
        wf_norm, _, _ = normalize_db(wf, floor_pct=25.0, ceiling=wf_peak, max_span_db=RD_SPAN_DB)
        self._provider.publish("wf", rgba_to_qimage(apply_lut(wf_norm, THERMAL)))
        self._wf_rev += 1

        self._run_agc(frame)
        self.frameChanged.emit()

    def _run_agc(self, frame: RadarFrame) -> None:
        res = process_agc_frame(np.asarray(frame.range_doppler_i, dtype=np.int16),
                                np.asarray(frame.range_doppler_q, dtype=np.int16),
                                self._agc_cfg, self._agc_state)
        si = res.shifted_i.astype(np.float64)
        sq = res.shifted_q.astype(np.float64)
        rms = float(np.sqrt(np.mean(si * si + sq * sq))) if si.size else 0.0
        self._agc_gain.append(res.gain_signed)
        self._agc_peak.append(res.peak_mag_8bit)
        self._agc_sat.append(res.saturation_count)
        self._agc_rms.append(rms)
        self.agcChanged.emit()

    # ==================================================================
    # tracks
    # ==================================================================
    def _geo_to_map(self, lat: float, lon: float) -> tuple[float, float]:
        pos = self._tracks_hub.radar_position
        r_earth = 6_371_000.0
        dy = math.radians(lat - pos.latitude) * r_earth
        dx = math.radians(lon - pos.longitude) * r_earth * math.cos(math.radians(pos.latitude))
        half = self._coverage * MAP_VIEW_SCALE
        return 0.5 + dx / (2 * half), 0.5 - dy / (2 * half)

    def _on_tracks(self, targets: list) -> None:
        self._tracks = list(targets)
        live_ids = set()
        maps = []
        for t in sorted(self._tracks, key=lambda t: t.range):
            live_ids.add(t.id)
            mx, my = self._geo_to_map(t.latitude, t.longitude)
            px, py = polar_to_unit_xy(t.range, t.azimuth, self._max_range)
            mtrail = self._map_trails.setdefault(t.id, deque(maxlen=TRAIL_LENGTH))
            mtrail.append({"x": round(mx, 5), "y": round(my, 5)})
            ptrail = self._ppi_trails.setdefault(t.id, deque(maxlen=TRAIL_LENGTH))
            ptrail.append({"x": round(px, 5), "y": round(py, 5)})
            maps.append({
                "id": t.id, "range": round(t.range, 1), "velocity": round(t.velocity, 1),
                "azimuth": round(t.azimuth, 1), "elevation": round(t.elevation, 1),
                "snr": round(t.snr, 1), "cls": t.classification,
                "lat": t.latitude, "lon": t.longitude,
                "color": velocity_color(t.velocity),
                "mx": mx, "my": my, "px": px, "py": py,
                "mtrail": list(mtrail), "ptrail": list(ptrail),
            })
        for tid in set(self._map_trails) - live_ids:
            self._map_trails.pop(tid, None)
            self._ppi_trails.pop(tid, None)
        self._track_maps = maps
        if self._selected_id not in live_ids and maps:
            self._selected_id = maps[0]["id"]
        self.tracksChanged.emit()
        self.selectionChanged.emit()

    # ==================================================================
    # PPI
    # ==================================================================
    def _tick_ppi(self) -> None:
        if self._active_scene not in ("ops", "ppi"):
            return
        t = time.monotonic() - self._t0
        rets = [PPIReturn(tr.range, tr.azimuth, tr.snr) for tr in self._tracks]
        rgba = self._ppi.update(t, self._range_profile_np, rets)
        self._provider.publish("ppi", rgba_to_qimage(rgba))
        self._sweep = self._ppi.sweep_angle(t)
        self._ppi_rev += 1
        self.ppiChanged.emit()

    @pyqtSlot(result=float)
    def sweepNow(self) -> float:
        """Beam azimuth on the same clock as the PPI raster (polled per vsync by QML)."""
        return self._ppi.sweep_angle(time.monotonic() - self._t0)

    # ==================================================================
    # antenna
    # ==================================================================
    @staticmethod
    def _antenna_norm(db: np.ndarray) -> list[float]:
        return _norm_list(np.clip((db - ANTENNA_DB_FLOOR) / -ANTENNA_DB_FLOOR, 0, 1))

    def _compute_antenna(self, force_heatmap: bool = False) -> None:
        th, db = antenna.cut_db(0.0, self._steer)
        self._pattern_e = self._antenna_norm(db)
        self._hpbw_e = antenna.hpbw_deg(th, db)
        self._psl_e = antenna.peak_sidelobe_db(db)
        if force_heatmap or self._ant_rev % 3 == 0:
            hm = antenna.heatmap_db(self._steer)
            norm = np.clip((hm - ANTENNA_DB_FLOOR) / -ANTENNA_DB_FLOOR, 0, 1)
            self._provider.publish("antenna", rgba_to_qimage(apply_lut(norm[::-1, :], SPECTRAL)))
        self._ant_rev += 1

    def _tick_antenna(self) -> None:
        if self._active_scene != "antenna":
            return
        t = time.monotonic() - self._t0
        self._steer = 30.0 * math.sin(2 * math.pi * t / 14.0)
        self._compute_antenna()
        self.antennaChanged.emit()

    def _publish_static_images(self) -> None:
        # 1 x 4 scanline tile for the CRT overlay
        tile = np.zeros((4, 1, 4), dtype=np.uint8)
        tile[0, 0] = (0, 0, 0, 90)
        tile[1, 0] = (0, 0, 0, 30)
        self._provider.publish("scanlines", rgba_to_qimage(tile))
        # 1 x 256 colour-bar textures (top = max)
        for name, lut in (("thermal", THERMAL), ("spectral", SPECTRAL), ("phosphor", PHOSPHOR)):
            bar = lut[::-1].reshape(256, 1, 4).copy()
            bar[:, :, 3] = 255
            self._provider.publish(f"cbar_{name}", rgba_to_qimage(bar))

    # ==================================================================
    # log
    # ==================================================================
    def _on_log_line(self, line: str) -> None:
        self._log_lines.append(line)
        self.logChanged.emit()

    # ==================================================================
    # QML slots
    # ==================================================================
    @pyqtSlot(str)
    def setSource(self, name: str) -> None:
        self._frames.switch(name)

    @pyqtSlot(int)
    def selectTrack(self, tid: int) -> None:
        self._selected_id = tid
        self.selectionChanged.emit()

    @pyqtSlot()
    def addTarget(self) -> None:
        self._tracks_hub.add_random_target()

    # ==================================================================
    # QML properties
    # ==================================================================
    def _get_active_scene(self) -> str:
        return self._active_scene

    def _set_active_scene(self, name: str) -> None:
        if name != self._active_scene:
            self._active_scene = name
            self.activeSceneChanged.emit()

    activeScene = pyqtProperty(str, _get_active_scene, _set_active_scene,
                               notify=activeSceneChanged)

    # ---- source ------------------------------------------------------
    @pyqtProperty(str, notify=sourceChanged)
    def sourceName(self) -> str:
        return self._frames.name

    @pyqtProperty(str, notify=sourceChanged)
    def sourceTag(self) -> str:
        return self._frames.tag()

    @pyqtProperty("QVariantList", constant=True)
    def sourceList(self) -> list:
        return list(FrameHub.SOURCES)

    @pyqtProperty(str, constant=True)
    def trackTag(self) -> str:
        return TrackHub.TAG

    # ---- constants ---------------------------------------------------
    @pyqtProperty(int, constant=True)
    def rangeBins(self) -> int:
        return NUM_RANGE_BINS

    @pyqtProperty(int, constant=True)
    def dopplerBins(self) -> int:
        return NUM_DOPPLER_BINS

    @pyqtProperty(float, constant=True)
    def maxRange(self) -> float:
        return self._max_range

    @pyqtProperty(float, constant=True)
    def rangePerBin(self) -> float:
        return self._range_per_bin

    @pyqtProperty(float, constant=True)
    def velPerBin(self) -> float:
        return self._vel_per_bin

    @pyqtProperty(float, constant=True)
    def coverage(self) -> float:
        return self._coverage

    @pyqtProperty(float, constant=True)
    def mapHalfWidth(self) -> float:
        return self._coverage * MAP_VIEW_SCALE

    # ---- frame group ---------------------------------------------------
    @pyqtProperty(int, notify=frameChanged)
    def rdRev(self) -> int:
        return self._rd_rev

    @pyqtProperty(int, notify=frameChanged)
    def wfRev(self) -> int:
        return self._wf_rev

    @pyqtProperty(float, notify=frameChanged)
    def rdLoDb(self) -> float:
        return round(self._rd_lo, 1)

    @pyqtProperty(float, notify=frameChanged)
    def rdHiDb(self) -> float:
        return round(self._rd_hi, 1)

    @pyqtProperty("QVariantList", notify=frameChanged)
    def rangeProfile(self) -> list:
        return self._range_profile

    @pyqtProperty("QVariantList", notify=frameChanged)
    def rangeHold(self) -> list:
        return _norm_list(self._range_hold)

    @pyqtProperty("QVariantList", notify=frameChanged)
    def dopplerSpectrum(self) -> list:
        return self._doppler

    @pyqtProperty("QVariantList", notify=frameChanged)
    def detections(self) -> list:
        return self._detections

    @pyqtProperty(int, notify=frameChanged)
    def frameNumber(self) -> int:
        return self._frame_number

    @pyqtProperty(int, notify=frameChanged)
    def detectionCount(self) -> int:
        return self._detection_count

    @pyqtProperty(int, notify=frameChanged)
    def peakRangeBin(self) -> int:
        return self._peak_rbin

    @pyqtProperty(int, notify=frameChanged)
    def peakDopplerBin(self) -> int:
        return self._peak_dbin

    # ---- stats -------------------------------------------------------
    @pyqtProperty(float, notify=statsChanged)
    def fps(self) -> float:
        ts = self._frame_times
        if len(ts) < 2 or time.monotonic() - ts[-1] > 2.0:
            return 0.0
        return round((len(ts) - 1) / max(ts[-1] - ts[0], 1e-6), 1)

    @pyqtProperty(int, notify=statsChanged)
    def framesTotal(self) -> int:
        return self._frames_total

    @pyqtProperty(float, notify=statsChanged)
    def uptime(self) -> float:
        return round(time.monotonic() - self._t0, 1)

    # ---- PPI ---------------------------------------------------------
    @pyqtProperty(int, notify=ppiChanged)
    def ppiRev(self) -> int:
        return self._ppi_rev

    @pyqtProperty(float, notify=ppiChanged)
    def sweepAngle(self) -> float:
        return self._sweep

    @pyqtProperty(float, constant=True)
    def sweepPeriod(self) -> float:
        return self._ppi.period_s

    # ---- tracks ------------------------------------------------------
    @pyqtProperty("QVariantList", notify=tracksChanged)
    def tracks(self) -> list:
        return self._track_maps

    @pyqtProperty("QVariantList", notify=tracksChanged)
    def classCounts(self) -> list:
        names = ["aircraft", "drone", "bird", "unknown"]
        counts = dict.fromkeys(names, 0)
        for t in self._tracks:
            counts[t.classification] = counts.get(t.classification, 0) + 1
        return [{"name": n, "count": counts[n]} for n in names]

    @pyqtProperty(int, notify=selectionChanged)
    def selectedId(self) -> int:
        return self._selected_id

    @pyqtProperty("QVariantMap", notify=selectionChanged)
    def selected(self) -> dict:
        for m in self._track_maps:
            if m["id"] == self._selected_id:
                return {k: v for k, v in m.items() if k not in ("mtrail", "ptrail")}
        return {}

    @pyqtProperty("QVariantMap", constant=True)
    def radarPosition(self) -> dict:
        p = self._tracks_hub.radar_position
        return {"lat": p.latitude, "lon": p.longitude, "alt": p.altitude}

    @pyqtProperty("QVariantList", constant=True)
    def graticule(self) -> list:
        """Lat/lon grid lines in map unit coordinates (vertical = meridian)."""
        p = self._tracks_hub.radar_position
        half = self._coverage * MAP_VIEW_SCALE
        r_earth = 6_371_000.0
        dlat = math.degrees(half / r_earth)
        dlon = math.degrees(half / (r_earth * math.cos(math.radians(p.latitude))))
        step = 0.005
        out = []
        lat = math.floor((p.latitude - dlat) / step) * step
        while lat <= p.latitude + dlat:
            _, y = self._geo_to_map(lat, p.longitude)
            if 0.0 <= y <= 1.0:
                out.append({"v": False, "pos": y, "label": f"{lat:.3f}°N"})
            lat += step
        lon = math.floor((p.longitude - dlon) / step) * step
        while lon <= p.longitude + dlon:
            x, _ = self._geo_to_map(p.latitude, lon)
            if 0.0 <= x <= 1.0:
                out.append({"v": True, "pos": x, "label": f"{lon:.3f}°E"})
            lon += step
        return out

    # ---- AGC ---------------------------------------------------------
    @pyqtProperty(int, constant=True)
    def agcHistory(self) -> int:
        return AGC_HISTORY

    @pyqtProperty(int, constant=True)
    def agcTarget(self) -> int:
        return self._agc_cfg.target

    @pyqtProperty("QVariantMap", constant=True)
    def agcConfig(self) -> dict:
        c = self._agc_cfg
        return {"target": c.target, "attack": c.attack, "decay": c.decay, "holdoff": c.holdoff}

    @pyqtProperty("QVariantList", notify=agcChanged)
    def agcGain(self) -> list:
        return [(g + 7) / 14.0 for g in self._agc_gain]

    @pyqtProperty("QVariantList", notify=agcChanged)
    def agcPeak(self) -> list:
        return [p / 255.0 for p in self._agc_peak]

    @pyqtProperty(float, notify=agcChanged)
    def agcSatScale(self) -> float:
        return float(max(max(self._agc_sat, default=0) * 1.3, 5.0))

    @pyqtProperty("QVariantList", notify=agcChanged)
    def agcSat(self) -> list:
        scale = max(max(self._agc_sat, default=0) * 1.3, 5.0)
        return [s / scale for s in self._agc_sat]

    @pyqtProperty(float, notify=agcChanged)
    def agcRmsScale(self) -> float:
        return float(max(max(self._agc_rms, default=0.0) * 1.2, 1.0))

    @pyqtProperty("QVariantList", notify=agcChanged)
    def agcRms(self) -> list:
        scale = max(max(self._agc_rms, default=0.0) * 1.2, 1.0)
        return [round(r / scale, 4) for r in self._agc_rms]

    @pyqtProperty("QVariantMap", notify=agcChanged)
    def agcNow(self) -> dict:
        return {
            "gain": self._agc_gain[-1] if self._agc_gain else 0,
            "peak": self._agc_peak[-1] if self._agc_peak else 0,
            "sat": self._agc_sat[-1] if self._agc_sat else 0,
            "rms": round(self._agc_rms[-1], 1) if self._agc_rms else 0.0,
            "satTotal": int(sum(self._agc_sat)),
            "enabled": self._agc_cfg.enabled,
            "holdoff": self._agc_state.holdoff_counter,
        }

    # ---- antenna -----------------------------------------------------
    @pyqtProperty(int, notify=antennaChanged)
    def antennaRev(self) -> int:
        return self._ant_rev

    @pyqtProperty(float, notify=antennaChanged)
    def steerDeg(self) -> float:
        return round(self._steer, 2)

    @pyqtProperty("QVariantList", notify=antennaChanged)
    def patternE(self) -> list:
        return self._pattern_e

    @pyqtProperty("QVariantList", constant=True)
    def patternH(self) -> list:
        return self._pattern_h

    @pyqtProperty("QVariantMap", notify=antennaChanged)
    def antennaStats(self) -> dict:
        return {
            "hpbwE": round(self._hpbw_e, 2), "hpbwH": round(self._hpbw_h, 2),
            "pslE": round(self._psl_e, 1), "elements": antenna.M_ELEMS * antenna.N_ELEMS,
            "rows": antenna.N_ELEMS, "cols": antenna.M_ELEMS,
            "freqGHz": antenna.F0 / 1e9, "beta": antenna.KAISER_BETA,
            "floorDb": ANTENNA_DB_FLOOR,
        }

    # ---- system ------------------------------------------------------
    @pyqtProperty("QVariantList", notify=logChanged)
    def logLines(self) -> list:
        return list(self._log_lines)[-18:]

    @pyqtProperty("QVariantList", constant=True)
    def waveform(self) -> list:
        wf = self._wf
        return [
            {"k": "CARRIER", "v": f"{wf.center_freq_hz / 1e9:.2f} GHz"},
            {"k": "DDC RATE", "v": f"{wf.sample_rate_hz / 1e6:.0f} MSPS"},
            {"k": "CHIRP BW", "v": f"{wf.bandwidth_hz / 1e6:.0f} MHz"},
            {"k": "LONG CHIRP", "v": f"{wf.chirp_duration_s * 1e6:.0f} µs"},
            {"k": "PRI", "v": f"{wf.pri_s * 1e6:.0f} µs"},
            {"k": "RANGE BIN", "v": f"{wf.range_resolution_m:.2f} m"},
            {"k": "MAX RANGE", "v": f"{wf.max_range_m:.0f} m"},
            {"k": "VEL BIN", "v": f"{wf.velocity_resolution_mps:.2f} m/s"},
            {"k": "MAX VEL", "v": f"±{wf.max_velocity_mps:.1f} m/s"},
            {"k": "CUBE", "v": f"{wf.n_range_bins} x {wf.n_doppler_bins}"},
        ]

    @pyqtProperty("QVariantList", constant=True)
    def registers(self) -> list:
        """SoftwareFPGA register mirror (FPGA reset defaults from radar_system_top.v)."""
        try:
            from v7.software_fpga import SoftwareFPGA
        except ImportError:
            return []
        f = SoftwareFPGA()
        rows = [
            (0x03, "DETECT_THRESHOLD", f.detect_threshold), (0x16, "GAIN_SHIFT", f.gain_shift),
            (0x21, "CFAR_GUARD", f.cfar_guard), (0x22, "CFAR_TRAIN", f.cfar_train),
            (0x23, "CFAR_ALPHA", f.cfar_alpha), (0x24, "CFAR_MODE", f.cfar_mode),
            (0x25, "CFAR_ENABLE", int(f.cfar_enable)), (0x26, "MTI_ENABLE", int(f.mti_enable)),
            (0x27, "DC_NOTCH_WIDTH", f.dc_notch_width), (0x28, "AGC_ENABLE", int(f.agc_enable)),
            (0x29, "AGC_TARGET", f.agc_target), (0x2A, "AGC_ATTACK", f.agc_attack),
            (0x2B, "AGC_DECAY", f.agc_decay), (0x2C, "AGC_HOLDOFF", f.agc_holdoff),
        ]
        return [{"op": f"0x{op:02X}", "name": n, "value": int(v)} for op, n, v in rows]

    @pyqtProperty("QVariantList", constant=True)
    def dependencies(self) -> list:
        return [
            {"name": "pyusb", "ok": USB_AVAILABLE}, {"name": "pyftdi", "ok": FTDI_AVAILABLE},
            {"name": "scipy", "ok": SCIPY_AVAILABLE}, {"name": "sklearn", "ok": SKLEARN_AVAILABLE},
            {"name": "filterpy", "ok": FILTERPY_AVAILABLE},
        ]

    @pyqtProperty("QVariantList", constant=True)
    def selfTests(self) -> list:
        # Self-test flags only arrive in hardware status packets (opcode 0x30);
        # none of the mock/demo/replay sources produce them.
        names = ["T0 BRAM", "T1 CIC", "T2 FFT", "T3 ARITH", "T4 ADC"]
        return [{"name": n, "state": "NO HW"} for n in names]
