"""QML-facing controller (``radar``): session control, status, commands, site."""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from PyQt6.QtCore import (
    QT_TRANSLATE_NOOP, QCoreApplication, QObject, QTimer, QUrl, pyqtProperty, pyqtSignal,
    pyqtSlot,
)

from radar_protocol import NUM_DOPPLER_BINS, NUM_RANGE_BINS
from v7.models import (
    FILTERPY_AVAILABLE, FTDI_AVAILABLE, SCIPY_AVAILABLE, SKLEARN_AVAILABLE, USB_AVAILABLE,
    GPSData, ProcessingConfig, RadarSettings, WaveformConfig,
)
from v7.processing import RadarProcessor

from . import i18n
from . import registers as regs
from .agc import AgcMonitor
from .beam import BeamTool
from .display import FrameDisplay, LiveImageProvider
from .models import LogModel, TrackModel
from .mount import MountLink, Setpoint
from .ppi import PPIReturn
from .session import DEFAULT_REPLAY, INTERFACES, MODES, RadarSession, SessionError
from .tiles import SERVERS, TileStore

if TYPE_CHECKING:
    from collections.abc import Callable

    from radar_protocol import RadarFrame, StatusResponse

    from .prefs import Prefs

log = logging.getLogger("v8.console")

SELF_TESTS = ("T0 BRAM", "T1 CIC", "T2 FFT", "T3 ARITH", "T4 ADC")
# operator-facing names of the source modes and colour maps (keys stay English)
MODE_LABELS = {
    "LIVE": QT_TRANSLATE_NOOP("RadarConsole", "LIVE"),
    "MOCK": QT_TRANSLATE_NOOP("RadarConsole", "MOCK"),
    "REPLAY": QT_TRANSLATE_NOOP("RadarConsole", "REPLAY"),
    "SIM": QT_TRANSLATE_NOOP("RadarConsole", "SIM"),
}
COLORMAP_LABELS = {
    "thermal": QT_TRANSLATE_NOOP("RadarConsole", "thermal"),
    "ember": QT_TRANSLATE_NOOP("RadarConsole", "ember"),
    "green": QT_TRANSLATE_NOOP("RadarConsole", "green"),
    "gray": QT_TRANSLATE_NOOP("RadarConsole", "gray"),
    "spectral": QT_TRANSLATE_NOOP("RadarConsole", "spectral"),
}


def _t(text: str) -> str:
    """Translate a string marked with QT_TRANSLATE_NOOP("RadarConsole", ...)."""
    return QCoreApplication.translate("RadarConsole", text)


_DSP_KEYS = ("dspClustering", "dspEps", "dspMinSamples", "dspTracking")
_SITE_KEYS = ("siteLat", "siteLon", "siteAlt", "siteHeading")


class RadarConsole(QObject):
    """Single entry point for QML; owns every other backend object."""

    stateChanged = pyqtSignal()
    statsChanged = pyqtSignal()
    statusChanged = pyqtSignal()
    replayChanged = pyqtSignal()
    recordingChanged = pyqtSignal()
    gpsChanged = pyqtSignal()
    siteChanged = pyqtSignal()
    notice = pyqtSignal(str, str)          # level ("info" | "ok" | "warn" | "error"), text
    languageChanged = pyqtSignal()

    def __init__(self, prefs: Prefs, provider: LiveImageProvider,
                 tiles: TileStore | None = None, translations: i18n.Translations | None = None,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.prefs = prefs
        self._i18n = translations
        self._retranslate: Callable[[], None] | None = None
        self._tiles = tiles
        self._wf = WaveformConfig()
        self._settings = RadarSettings()
        self._processor = RadarProcessor()
        self._site = GPSData(latitude=prefs.get("siteLat"), longitude=prefs.get("siteLon"),
                             altitude=prefs.get("siteAlt"), pitch=0.0,
                             heading=prefs.get("siteHeading"))

        self.log_model = LogModel(self)
        logging.getLogger().addHandler(self.log_model.handler)

        self.session = RadarSession(self._site, self._settings, self._processor, self)
        self.registers = regs.RegisterModel(self._send_register, self)
        self.tracks = TrackModel(self)
        self.agc = AgcMonitor(self.registers, self)
        self.beam = BeamTool(provider, self)
        self.display = FrameDisplay(provider, prefs, self.beam_azimuth, self._ppi_returns,
                                    self._wf.max_range_m, BeamTool.azimuth_beamwidth_deg(), self)
        self.mount = MountLink(prefs, self._mount_setpoint, self)

        self._last_status: StatusResponse | None = None
        self._last_status_t = 0.0
        self._self_test_valid = False
        self._frame_times: list[float] = []
        self._detections = 0
        self._gps_devices: list[dict] = []
        self._ppi_users = 0

        s = self.session
        s.stateChanged.connect(self._on_state)
        s.frameReady.connect(self._on_frame)
        s.statusReceived.connect(self._on_status)
        s.targetsUpdated.connect(self.tracks.update)
        s.errorOccurred.connect(lambda m: self.notice.emit("error", m))
        s.replayChanged.connect(self.replayChanged)
        s.recordingChanged.connect(self.recordingChanged)
        s.gpsChanged.connect(self._on_gps)
        s.softwareFpgaChanged.connect(self._sync_software_readback)
        self.registers.applied.connect(self._on_register_applied)

        prefs.changed.connect(self._on_pref)
        self._apply_dsp()
        self.tracks.coast_s = float(prefs.get("trackCoast"))

        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(500)
        self._stats_timer.timeout.connect(self.statsChanged)
        self._stats_timer.start()

    # ==================================================================
    # lifecycle
    # ==================================================================
    def shutdown(self) -> None:
        self._stats_timer.stop()
        self.mount.shutdown()
        self.session.shutdown()
        self.prefs.sync()
        logging.getLogger().removeHandler(self.log_model.handler)

    def _on_state(self) -> None:
        if self.session.running:
            self.registers.clear_session_state()
            self.display.reset()
            self.agc.reset()
            self.tracks.clear()
            self._last_status = None
            self._self_test_valid = False
            self._frame_times.clear()
            self._sync_software_readback()
        else:
            self.tracks.clear()
        self.stateChanged.emit()
        self.statusChanged.emit()
        self.statsChanged.emit()

    # ==================================================================
    # data path
    # ==================================================================
    def _on_frame(self, frame: RadarFrame) -> None:
        now = time.monotonic()
        self._frame_times.append(now)
        if len(self._frame_times) > 40:
            del self._frame_times[0]
        self._detections = int(frame.detection_count)
        self.display.on_frame(frame)
        self.agc.on_frame(frame)
        # RadarDataWorker only emits non-empty target lists: an empty frame clears
        if self.session.mode in ("LIVE", "MOCK") and frame.detection_count == 0:
            self.tracks.update([])

    def _on_status(self, st: StatusResponse) -> None:
        self._last_status = st
        self._last_status_t = time.monotonic()
        if st.self_test_busy or st.self_test_flags:
            self._self_test_valid = True
        self.registers.readback_from_status(st)
        self.agc.on_status(st)
        self.statusChanged.emit()

    def _sync_software_readback(self) -> None:
        fpga = self.session.software_fpga
        if fpga is not None:
            self.registers.readback_from_software(fpga)

    def _on_register_applied(self, opcode: int, value: int) -> None:
        if opcode == regs.Opcode.CHIRPS_PER_ELEV and value != 32:
            self.notice.emit("warn", self.tr(
                "Chirps/elevation ≠ 32: FPGA flags a frame-size mismatch"))

    def _send_register(self, opcode: int, value: int) -> bool:
        ok, msg = self.session.send_command(opcode, value)
        self.notice.emit("ok" if ok else "error",
                         msg if ok else self.tr("Not sent: {0}").format(msg))
        return ok

    def _ppi_returns(self) -> list[PPIReturn] | None:
        """SIM targets to paint as video; None = paint the frame video instead."""
        if self.session.mode != "SIM":
            return None
        return [PPIReturn(r["range"], r["azimuth"], r["snr"]) for r in self.tracks.rows]

    # ==================================================================
    # preferences
    # ==================================================================
    def _on_pref(self, key: str) -> None:
        if key in _DSP_KEYS:
            self._apply_dsp()
        elif key in _SITE_KEYS and not self.session.gps_connected:
            p = self.prefs
            self.session.set_site(p.get("siteLat"), p.get("siteLon"), p.get("siteAlt"),
                                  p.get("siteHeading"))
            self.siteChanged.emit()
        elif key == "trackCoast":
            self.tracks.coast_s = float(self.prefs.get("trackCoast"))
        elif key in ("ppiScan", "ppiPeriod"):
            self.display.clearPpi()
            self.stateChanged.emit()

    def _apply_dsp(self) -> None:
        p = self.prefs
        cfg = ProcessingConfig(
            clustering_enabled=bool(p.get("dspClustering")) and SKLEARN_AVAILABLE,
            clustering_eps=float(p.get("dspEps")),
            clustering_min_samples=int(p.get("dspMinSamples")),
            tracking_enabled=bool(p.get("dspTracking")),
        )
        self._processor.set_config(cfg)

    # ==================================================================
    # beam azimuth (the USB stream has none; see v8.ppi)
    # ==================================================================
    def scan_mode(self) -> str:
        mode = str(self.prefs.get("ppiScan"))
        if mode == "auto":
            return "rotate" if self.session.mode == "SIM" else "fixed"
        return mode

    def beam_rate(self) -> float:
        """Beam azimuth rate (deg/s): one turn per period when rotating, else 0."""
        if self.scan_mode() == "rotate":
            return 360.0 / max(float(self.prefs.get("ppiPeriod")), 0.5)
        return 0.0

    def beam_azimuth(self, t: float) -> float:
        return (self._site.heading + self.beam_rate() * t) % 360.0

    def _mount_setpoint(self, lead_s: float) -> Setpoint:
        """What the antenna mount should do now: follow the beam while running, else hold."""
        if not self.session.running:
            return Setpoint(track=False)
        t = self.display.scope_time() + lead_s
        return Setpoint(track=True, angle=(self.beam_azimuth(t) - self._site.heading) % 360.0,
                        speed=self.beam_rate())

    @pyqtSlot(result=float)
    def beamNow(self) -> float:
        """Beam azimuth on the PPI raster's clock (polled per vsync by QML)."""
        return self.beam_azimuth(self.display.scope_time())

    @pyqtProperty(str, notify=stateChanged)
    def scanMode(self) -> str:
        return self.scan_mode()

    # ==================================================================
    # QML slots: session
    # ==================================================================
    @pyqtSlot()
    def start(self) -> None:
        p = self.prefs
        try:
            self.session.start(p.get("mode"), interface=p.get("iface"),
                               replay_path=p.get("replayPath"),
                               replay_interval_ms=int(p.get("replayInterval")),
                               replay_loop=bool(p.get("replayLoop")))
        except SessionError as exc:
            log.error("%s", exc)
            self.notice.emit("error", str(exc))
            return
        self.notice.emit("ok", self.tr("{mode} running: {source}").format(
            mode=self.modeLabel(self.session.mode), source=self.session.source_label))

    @pyqtSlot()
    def stop(self) -> None:
        if self.session.recording:
            self.toggleRecording()
        self.session.stop()

    @pyqtSlot()
    def toggleRun(self) -> None:
        if self.session.running:
            self.stop()
        else:
            self.start()

    @pyqtSlot(str)
    def setMode(self, mode: str) -> None:
        if mode in MODES:
            self.prefs.set("mode", mode)

    @pyqtSlot(str, result=bool)
    def sendAction(self, name: str) -> bool:
        if name not in regs.ACTIONS:
            return False
        opcode, value = regs.ACTIONS[name]
        ok, msg = self.session.send_command(opcode, value)
        if ok and name == "selfTest":
            self._self_test_valid = False
            QTimer.singleShot(300, lambda: self.sendAction("selfTestRead"))
        self.notice.emit("ok" if ok else "error",
                         msg if ok else self.tr("Not sent: {0}").format(msg))
        return ok

    @pyqtSlot(str, str, result=str)
    def sendRaw(self, opcode_hex: str, value_text: str) -> str:
        """Custom command (opcode hex, value decimal or 0x-hex); returns an error or ''."""
        try:
            opcode = int(opcode_hex, 16)
            value = int(value_text, 0)
        except ValueError:
            return self.tr("Opcode must be hex (e.g. 26), value decimal or 0x-hex")
        if not (0 <= opcode <= 0xFF and 0 <= value <= 0xFFFF):
            return self.tr("Opcode 0x00-0xFF, value 0-65535")
        ok, msg = self.session.send_command(opcode, value)
        if ok and opcode in regs.BY_OPCODE:
            self.registers.setValue(opcode, value)
            self.registers.mark_applied(opcode, regs.BY_OPCODE[opcode].clamp(value))
        self.notice.emit("ok" if ok else "error", msg)
        return "" if ok else msg

    @pyqtSlot()
    def addSimTarget(self) -> None:
        if not self.session.add_sim_target():
            self.notice.emit("warn", self.tr("Add target needs SIM mode"))

    # ---- replay ------------------------------------------------------
    @pyqtSlot()
    def replayToggle(self) -> None:
        self.session.replay_toggle()

    @pyqtSlot(int)
    def replaySeek(self, index: int) -> None:
        self.session.replay_seek(index)

    @pyqtSlot(int)
    def replayStep(self, delta: int) -> None:
        self.session.replay_step(delta)

    @pyqtSlot(int)
    def replaySetInterval(self, ms: int) -> None:
        self.prefs.set("replayInterval", int(ms))
        self.session.replay_set_interval(ms)

    @pyqtSlot(bool)
    def replaySetLoop(self, loop: bool) -> None:
        self.prefs.set("replayLoop", bool(loop))
        self.session.replay_set_loop(loop)

    # ---- recording ---------------------------------------------------
    @pyqtSlot()
    def toggleRecording(self) -> None:
        s = self.session
        if s.recording:
            path, n = s.record_path, s.record_frames
            s.stop_recording()
            self.notice.emit("ok", self.tr("Recording saved: {path} ({n} frames)").format(
                path=path, n=n))
            return
        if not s.running:
            self.notice.emit("warn", self.tr("Start a session before recording"))
            return
        try:
            path = s.start_recording(str(self.prefs.get("recordDir")))
        except SessionError as exc:
            self.notice.emit("error", str(exc))
            return
        self.notice.emit("info", self.tr("Recording to {0}").format(path))

    # ---- GPS ---------------------------------------------------------
    @pyqtSlot(result="QVariantList")
    def refreshGpsDevices(self) -> list:
        self._gps_devices = self.session.list_gps_devices()
        return [d["description"] for d in self._gps_devices]

    @pyqtSlot(int)
    def connectGps(self, index: int) -> None:
        if not 0 <= index < len(self._gps_devices):
            self.notice.emit("warn", self.tr("Select an STM32 GPS device first"))
            return
        if self.session.open_gps(self._gps_devices[index]):
            self.notice.emit("ok", self.tr("GPS: {0}").format(self.session.gps_device))
        else:
            self.notice.emit("error", self.tr("Could not open the STM32 GPS device"))

    @pyqtSlot()
    def disconnectGps(self) -> None:
        self.session.close_gps()
        p = self.prefs
        self.session.set_site(p.get("siteLat"), p.get("siteLon"), p.get("siteAlt"),
                              p.get("siteHeading"))
        self.siteChanged.emit()

    def _on_gps(self) -> None:
        self.gpsChanged.emit()
        self.siteChanged.emit()

    # ---- site --------------------------------------------------------
    @pyqtSlot(float, float)
    def setSite(self, lat: float, lon: float) -> None:
        if self.session.gps_connected:
            self.notice.emit("warn", self.tr(
                "Site follows GPS while the STM32 link is connected"))
            return
        self.prefs.set("siteLat", round(lat, 7))
        self.prefs.set("siteLon", round(lon, 7))
        self.notice.emit("info", self.tr("Site set to {0:.6f}, {1:.6f}").format(lat, lon))

    # ---- misc --------------------------------------------------------
    @pyqtSlot("QVariant", result=str)
    def toLocalPath(self, url: object) -> str:
        """FileDialog URL -> local path string."""
        if isinstance(url, QUrl):
            return url.toLocalFile() or url.toString()
        text = str(url)
        return QUrl(text).toLocalFile() if text.startswith("file:") else text

    @pyqtSlot(str, result=QUrl)
    def toUrl(self, path: str) -> QUrl:
        return QUrl.fromLocalFile(path)

    @pyqtSlot()
    def resetPreferences(self) -> None:
        self.prefs.reset()
        self.notice.emit("info", self.tr("Preferences restored to defaults"))

    @pyqtSlot(str, result=str)
    def saveLog(self, path: str) -> str:
        err = self.log_model.saveTo(path)
        self.notice.emit("error" if err else "ok", err or self.tr("Log saved: {0}").format(path))
        return err

    # ---- language ------------------------------------------------------
    def set_retranslate(self, func: Callable[[], None] | None) -> None:
        """QML engine hook (``QQmlEngine.retranslate``) for live language switching."""
        self._retranslate = func

    @pyqtSlot(str)
    def setLanguage(self, code: str) -> None:
        """Switch UI language now (``auto``, ``en``, ``ru``) and remember the choice."""
        self.prefs.set("language", code)
        if self._i18n is None:
            return
        self._i18n.apply(code)
        if self._retranslate is not None:
            self._retranslate()      # re-evaluates every qsTr() binding
        self.registers.retranslate()
        self.languageChanged.emit()
        self.stateChanged.emit()
        self.statusChanged.emit()
        self.siteChanged.emit()

    @pyqtProperty(str, notify=languageChanged)
    def language(self) -> str:
        return self._i18n.language if self._i18n is not None else i18n.SOURCE_LANGUAGE

    @pyqtProperty("QVariantList", constant=True)
    def languages(self) -> list:
        return [{"code": "auto", "name": "Auto"}] + [
            {"code": c, "name": n} for c, n in i18n.LANGUAGES.items()]

    @pyqtSlot(str, result=str)
    def modeLabel(self, mode: str) -> str:
        return _t(MODE_LABELS[mode]) if mode in MODE_LABELS else mode

    @pyqtProperty("QVariantList", notify=languageChanged)
    def colormapLabels(self) -> list:
        return [_t(COLORMAP_LABELS.get(k, k)) for k in self.display.colormaps]

    @pyqtSlot(bool)
    def setPpiActive(self, active: bool) -> None:
        """Reference-counted: each visible PPI scope acquires the raster renderer."""
        self._ppi_users = max(0, self._ppi_users + (1 if active else -1))
        self.display.set_ppi_active(self._ppi_users > 0)

    # ==================================================================
    # QML properties
    # ==================================================================
    @pyqtProperty("QVariantList", constant=True)
    def modes(self) -> list:
        return list(MODES)

    @pyqtProperty("QVariantList", constant=True)
    def interfaces(self) -> list:
        return list(INTERFACES)

    @pyqtProperty(str, notify=stateChanged)
    def state(self) -> str:
        return self.session.state

    @pyqtProperty(bool, notify=stateChanged)
    def running(self) -> bool:
        return self.session.running

    @pyqtProperty(str, notify=stateChanged)
    def mode(self) -> str:
        return self.session.mode

    @pyqtProperty(str, notify=stateChanged)
    def sourceLabel(self) -> str:
        return self.session.source_label

    @pyqtProperty(bool, notify=stateChanged)
    def acceptsCommands(self) -> bool:
        return self.session.accepts_commands

    @pyqtProperty(str, constant=True)
    def defaultReplay(self) -> str:
        return str(DEFAULT_REPLAY)

    # ---- stats -------------------------------------------------------
    @pyqtProperty(float, notify=statsChanged)
    def fps(self) -> float:
        ts = self._frame_times
        if len(ts) < 2 or time.monotonic() - ts[-1] > 2.0:
            return 0.0
        return round((len(ts) - 1) / max(ts[-1] - ts[0], 1e-6), 1)

    @pyqtProperty(int, notify=statsChanged)
    def frames(self) -> int:
        return self.session.frames

    @pyqtProperty(int, notify=statsChanged)
    def detections(self) -> int:
        return self._detections

    @pyqtProperty(int, notify=statsChanged)
    def errors(self) -> int:
        return self.session.errors

    @pyqtProperty(int, notify=statsChanged)
    def statusPackets(self) -> int:
        return self.session.status_packets

    @pyqtProperty(int, notify=statsChanged)
    def commandsSent(self) -> int:
        return self.session.commands_sent

    @pyqtProperty(float, notify=statsChanged)
    def uptime(self) -> float:
        return time.monotonic() - self.session.started_at if self.session.running else 0.0

    @pyqtProperty(float, notify=statsChanged)
    def statusAge(self) -> float:
        return time.monotonic() - self._last_status_t if self._last_status is not None else -1.0

    # ---- replay ------------------------------------------------------
    @pyqtProperty(int, notify=replayChanged)
    def replayIndex(self) -> int:
        return self.session.replay_index

    @pyqtProperty(int, notify=replayChanged)
    def replayTotal(self) -> int:
        return self.session.replay_total

    @pyqtProperty(bool, notify=replayChanged)
    def replayPlaying(self) -> bool:
        return self.session.replay_playing

    @pyqtProperty(bool, notify=replayChanged)
    def replayLoop(self) -> bool:
        return self.session.replay_loop

    @pyqtProperty(int, notify=replayChanged)
    def replayInterval(self) -> int:
        return self.session.replay_interval

    # ---- recording ---------------------------------------------------
    @pyqtProperty(bool, constant=True)
    def recordingAvailable(self) -> bool:
        return RadarSession.recording_available()

    @pyqtProperty(bool, notify=recordingChanged)
    def recording(self) -> bool:
        return self.session.recording

    @pyqtProperty(str, notify=recordingChanged)
    def recordPath(self) -> str:
        return self.session.record_path

    @pyqtProperty(int, notify=statsChanged)
    def recordFrames(self) -> int:
        return self.session.record_frames

    @pyqtProperty(float, notify=statsChanged)
    def recordElapsed(self) -> float:
        return self.session.record_elapsed

    # ---- GPS / site --------------------------------------------------
    @pyqtProperty(bool, notify=gpsChanged)
    def gpsConnected(self) -> bool:
        return self.session.gps_connected

    @pyqtProperty(str, notify=gpsChanged)
    def gpsDevice(self) -> str:
        return self.session.gps_device

    @pyqtProperty(int, notify=gpsChanged)
    def gpsCount(self) -> int:
        return self.session.gps_count

    @pyqtProperty("QVariantMap", notify=siteChanged)
    def site(self) -> dict:
        s = self._site
        return {"lat": s.latitude, "lon": s.longitude, "alt": s.altitude,
                "heading": s.heading, "pitch": s.pitch,
                "source": "GPS" if self.session.gps_connected else "MANUAL"}

    # ---- waveform constants ------------------------------------------
    @pyqtProperty(int, constant=True)
    def rangeBins(self) -> int:
        return NUM_RANGE_BINS

    @pyqtProperty(int, constant=True)
    def dopplerBins(self) -> int:
        return NUM_DOPPLER_BINS

    @pyqtProperty(float, constant=True)
    def maxRange(self) -> float:
        return self._wf.max_range_m

    @pyqtProperty(float, constant=True)
    def rangePerBin(self) -> float:
        return self._wf.range_resolution_m

    @pyqtProperty(float, constant=True)
    def velPerBin(self) -> float:
        return self._wf.velocity_resolution_mps

    @pyqtProperty(float, constant=True)
    def beamwidth(self) -> float:
        return round(BeamTool.azimuth_beamwidth_deg(), 2)

    @pyqtProperty("QVariantList", notify=languageChanged)
    def waveform(self) -> list:
        wf = self._wf
        return [
            {"k": self.tr("Carrier"), "v": self.tr("{0:.2f} GHz").format(
                wf.center_freq_hz / 1e9)},
            {"k": self.tr("DDC rate"), "v": self.tr("{0:.0f} MSPS").format(
                wf.sample_rate_hz / 1e6)},
            {"k": self.tr("Chirp BW"), "v": self.tr("{0:.0f} MHz").format(
                wf.bandwidth_hz / 1e6)},
            {"k": self.tr("Long chirp"), "v": self.tr("{0:.0f} µs").format(
                wf.chirp_duration_s * 1e6)},
            {"k": self.tr("PRI"), "v": self.tr("{0:.0f} µs").format(wf.pri_s * 1e6)},
            {"k": self.tr("Range bin"), "v": self.tr("{0:.2f} m").format(
                wf.range_resolution_m)},
            {"k": self.tr("Max range"), "v": self.tr("{0:.0f} m").format(
                wf.max_range_m)},
            {"k": self.tr("Velocity bin"), "v": self.tr("{0:.2f} m/s").format(
                wf.velocity_resolution_mps)},
            {"k": self.tr("Max velocity"), "v": self.tr("±{0:.1f} m/s").format(
                wf.max_velocity_mps)},
            {"k": self.tr("Frame"), "v": f"{wf.n_range_bins} x {wf.n_doppler_bins}"},
        ]

    # ---- FPGA status -------------------------------------------------
    @pyqtProperty(bool, notify=statusChanged)
    def hasStatus(self) -> bool:
        return self._last_status is not None

    @pyqtProperty("QVariantList", notify=statusChanged)
    def selfTests(self) -> list:
        st = self._last_status
        if st is None or not self._self_test_valid:
            state = self.tr("NO STATUS") if st is None else self.tr("NOT RUN")
            return [{"name": n, "state": state, "level": "idle"} for n in SELF_TESTS]
        if st.self_test_busy:
            running = self.tr("RUNNING")
            return [{"name": n, "state": running, "level": "warn"} for n in SELF_TESTS]
        ok, bad = self.tr("PASS"), self.tr("FAIL")
        return [{"name": n, "state": ok if st.self_test_flags >> i & 1 else bad,
                 "level": "ok" if st.self_test_flags >> i & 1 else "bad"}
                for i, n in enumerate(SELF_TESTS)]

    @pyqtProperty("QVariantMap", notify=statusChanged)
    def selfTestDetail(self) -> dict:
        st = self._last_status
        if st is None:
            return {}
        return {"busy": bool(st.self_test_busy), "flags": f"{st.self_test_flags:05b}",
                "detail": f"0x{st.self_test_detail:02X}"}

    @pyqtProperty("QVariantList", notify=statusChanged)
    def statusFields(self) -> list:
        st = self._last_status
        if st is None:
            return []
        by_op = regs.BY_OPCODE
        return [
            {"k": self.tr("Radar mode"),
             "v": by_op[regs.Opcode.RADAR_MODE].describe(st.radar_mode)},
            {"k": self.tr("Stream"), "v": f"{st.stream_ctrl:03b}"},
            {"k": self.tr("Threshold"), "v": str(st.cfar_threshold)},
            {"k": self.tr("Long chirp/listen"), "v": f"{st.long_chirp} / {st.long_listen}"},
            {"k": self.tr("Guard"), "v": str(st.guard)},
            {"k": self.tr("Short chirp/listen"),
             "v": f"{st.short_chirp} / {st.short_listen}"},
            {"k": self.tr("Chirps/elev"), "v": str(st.chirps_per_elev)},
            {"k": self.tr("Range mode"),
             "v": by_op[regs.Opcode.RANGE_MODE].describe(st.range_mode)},
            {"k": self.tr("AGC"),
             "v": self.tr("AUTO") if st.agc_enable else self.tr("MANUAL")},
        ]

    # ---- environment -------------------------------------------------
    @pyqtProperty("QVariantList", notify=languageChanged)
    def dependencies(self) -> list:
        return [
            {"name": "pyftdi", "ok": FTDI_AVAILABLE, "use": self.tr("FT2232H hardware link")},
            {"name": "pyusb", "ok": USB_AVAILABLE, "use": self.tr("STM32 GPS link")},
            {"name": "h5py", "ok": RadarSession.recording_available(),
             "use": self.tr("HDF5 record/replay")},
            {"name": "scikit-learn", "ok": SKLEARN_AVAILABLE,
             "use": self.tr("DBSCAN clustering")},
            {"name": "filterpy", "ok": FILTERPY_AVAILABLE, "use": self.tr("Kalman tracking")},
            {"name": "scipy", "ok": SCIPY_AVAILABLE, "use": self.tr("host DSP extras")},
        ]

    @pyqtProperty(bool, constant=True)
    def clusteringAvailable(self) -> bool:
        return SKLEARN_AVAILABLE

    @pyqtProperty(bool, constant=True)
    def trackingAvailable(self) -> bool:
        return FILTERPY_AVAILABLE

    @pyqtProperty("QVariantList", constant=True)
    def basemaps(self) -> list:
        out = [{"key": k, "attribution": v[2], "maxZoom": v[1]} for k, v in SERVERS.items()]
        out.append({"key": "none", "attribution": "", "maxZoom": 19})
        return out

    @pyqtProperty(bool, notify=statsChanged)
    def tilesOnline(self) -> bool:
        return self._tiles is None or self._tiles.fetcher.online
