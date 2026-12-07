"""Radar session: owns the data connection, workers, recorder and GPS link.

Modes
=====
LIVE    ``FT2232HConnection`` / ``FT601Connection`` on real hardware, parsed by
        ``v7.workers.RadarDataWorker`` (0xAA data + 0xBB status packets).
MOCK    The same path with the connection's built-in packet generator.
REPLAY  ``v7.replay.ReplayEngine`` + ``ReplayWorker``; register writes go to a
        ``v7.software_fpga.SoftwareFPGA`` and the current frame is re-processed.
SIM     Offline demonstration: V65 ``DemoSimulator`` range-Doppler frames and
        ``v7.workers.TargetSimulator`` tracks.  No FPGA; commands are refused.

All public methods run on the GUI thread; worker signals are queued onto it.
"""

from __future__ import annotations

import contextlib
import logging
import queue
import time
from pathlib import Path
from typing import TYPE_CHECKING

from PyQt6.QtCore import QCoreApplication, QObject, QTimer, pyqtSignal

from radar_protocol import (
    HDF5_AVAILABLE, DataRecorder, FT601Connection, FT2232HConnection, RadarFrame,
    RadarProtocol,
)
from v7.processing import USBPacketParser
from v7.workers import GPSDataWorker, RadarDataWorker, ReplayWorker, TargetSimulator

from . import registers

if TYPE_CHECKING:
    from collections.abc import Callable

    from v7.models import GPSData, RadarSettings
    from v7.processing import RadarProcessor

log = logging.getLogger("v8.session")

MODES = ("LIVE", "MOCK", "REPLAY", "SIM")
INTERFACES = ("FT2232H", "FT601")

IDLE, RUNNING = "IDLE", "RUNNING"

GUI_DIR = Path(__file__).resolve().parents[1]
DEFAULT_REPLAY = GUI_DIR.parent / "9_2_FPGA" / "tb" / "cosim" / "real_data" / "hex"


class SessionError(RuntimeError):
    """Start-up failure with an operator-facing message."""


class _TkAfterShim(QObject):
    """``tk.Tk.after`` / ``after_cancel`` on QTimer, so V65's DemoSimulator runs under Qt."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._timers: dict[str, QTimer] = {}
        self._seq = 0

    def after(self, ms: int, func: Callable[[], None]) -> str:
        self._seq += 1
        key = f"after#{self._seq}"
        timer = QTimer(self)
        timer.setSingleShot(True)

        def _fire() -> None:
            self._timers.pop(key, None)
            timer.deleteLater()
            func()

        timer.timeout.connect(_fire)
        self._timers[key] = timer
        timer.start(ms)
        return key

    def after_cancel(self, key: str) -> None:
        timer = self._timers.pop(key, None)
        if timer is not None:
            timer.stop()
            timer.deleteLater()


def _load_demo_simulator():
    """Import V65's DemoSimulator lazily (GUI_V65_Tk imports tkinter)."""
    try:
        from GUI_V65_Tk import DemoSimulator
    except (ImportError, NameError) as exc:   # NameError: tkinter missing -> tk.Tk annotation
        log.warning("V65 DemoSimulator unavailable (%s); SIM uses mock packets", exc)
        return None
    return DemoSimulator


class RadarSession(QObject):
    """State machine around one acquisition source."""

    stateChanged = pyqtSignal()
    frameReady = pyqtSignal(object)        # RadarFrame
    statusReceived = pyqtSignal(object)    # StatusResponse
    targetsUpdated = pyqtSignal(list)      # list[RadarTarget]
    errorOccurred = pyqtSignal(str)
    replayChanged = pyqtSignal()
    recordingChanged = pyqtSignal()
    gpsChanged = pyqtSignal()
    softwareFpgaChanged = pyqtSignal()

    def __init__(self, site: GPSData, settings: RadarSettings, processor: RadarProcessor,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.site = site                   # shared with workers (geo-referencing)
        self.settings = settings
        self.processor = processor
        self._state = IDLE
        self._mode = ""
        self._interface = ""
        self._source_label = ""

        self._connection = None
        self._worker: RadarDataWorker | ReplayWorker | None = None
        self._replay_engine = None
        self.software_fpga = None
        self._demo = None
        self._demo_shim: _TkAfterShim | None = None
        self._demo_frames: queue.Queue = queue.Queue(maxsize=4)
        self._demo_ui: queue.Queue = queue.Queue()
        self._demo_poll = QTimer(self)
        self._demo_poll.setInterval(30)
        self._demo_poll.timeout.connect(self._drain_demo)
        self._target_sim: TargetSimulator | None = None

        self._replay_index = 0
        self._replay_total = 0
        self._replay_playing = False
        self._replay_loop = False
        self._replay_interval = 100

        self._recorder = DataRecorder()
        self._record_path = ""
        self._record_started = 0.0
        self._record_count = 0

        self._stm32 = None
        self._gps_worker: GPSDataWorker | None = None
        self._gps_count = 0
        self._gps_device = ""

        self.started_at = 0.0
        self.frames = 0
        self.errors = 0
        self.status_packets = 0
        self.commands_sent = 0

    # ==================================================================
    # properties
    # ==================================================================
    @property
    def state(self) -> str:
        return self._state

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def interface(self) -> str:
        return self._interface

    @property
    def running(self) -> bool:
        return self._state == RUNNING

    @property
    def source_label(self) -> str:
        return self._source_label

    @property
    def accepts_commands(self) -> bool:
        return self.running and self._mode in ("LIVE", "MOCK", "REPLAY")

    @property
    def replay_index(self) -> int:
        return self._replay_index

    @property
    def replay_total(self) -> int:
        return self._replay_total

    @property
    def replay_playing(self) -> bool:
        return self._replay_playing

    @property
    def replay_loop(self) -> bool:
        return self._replay_loop

    @property
    def replay_interval(self) -> int:
        return self._replay_interval

    @property
    def recording(self) -> bool:
        return self._recorder.recording

    @property
    def record_path(self) -> str:
        return self._record_path

    @property
    def record_frames(self) -> int:
        return self._record_count if self.recording else 0

    @property
    def record_elapsed(self) -> float:
        return time.perf_counter() - self._record_started if self.recording else 0.0

    @property
    def gps_connected(self) -> bool:
        return self._stm32 is not None and self._stm32.is_open

    @property
    def gps_count(self) -> int:
        return self._gps_count

    @property
    def gps_device(self) -> str:
        return self._gps_device

    @staticmethod
    def recording_available() -> bool:
        return HDF5_AVAILABLE

    # ==================================================================
    # start / stop
    # ==================================================================
    def start(self, mode: str, interface: str = "FT2232H", replay_path: str = "",
              replay_interval_ms: int = 100, replay_loop: bool = True) -> None:
        """Start *mode*; raises :class:`SessionError` with an operator message on failure."""
        mode = mode.upper()
        if mode not in MODES:
            msg = QCoreApplication.translate("Session", "Unknown mode {0}").format(mode)
            raise SessionError(msg)
        self.stop()
        self.frames = self.errors = self.status_packets = self.commands_sent = 0
        self._replay_interval = max(10, int(replay_interval_ms))
        self._replay_loop = bool(replay_loop)
        try:
            if mode in ("LIVE", "MOCK"):
                self._start_connection(mock=(mode == "MOCK"), interface=interface.upper())
            elif mode == "REPLAY":
                self._start_replay(replay_path or str(DEFAULT_REPLAY))
            else:
                self._start_sim()
        except SessionError:
            self._teardown()
            raise
        except (OSError, ValueError, RuntimeError, ImportError) as exc:
            self._teardown()
            msg = QCoreApplication.translate(
                "Session", "{mode} start failed: {error}").format(mode=mode, error=exc)
            raise SessionError(msg) from exc
        self._mode = mode
        self._state = RUNNING
        self.started_at = time.perf_counter()
        log.info("Session started: %s (%s)", mode, self._source_label)
        self.stateChanged.emit()

    def stop(self) -> None:
        if self._state == IDLE and self._worker is None and self._demo is None:
            return
        was = self._mode
        self._teardown()
        self._state = IDLE
        self._mode = ""
        self.stateChanged.emit()
        if was:
            log.info("Session stopped (%s)", was)

    def shutdown(self) -> None:
        self.stop_recording()
        self.stop()
        self.close_gps()

    def _teardown(self) -> None:
        self._demo_poll.stop()
        if self._target_sim is not None:
            self._target_sim.stop()
            self._target_sim.deleteLater()
            self._target_sim = None
        if self._demo is not None:
            self._demo.stop()
            self._demo = None
        if self._demo_shim is not None:
            self._demo_shim.deleteLater()
            self._demo_shim = None
        if self._worker is not None:
            for sig in ("frameReady", "targetsUpdated", "errorOccurred", "statusReceived",
                        "playbackStateChanged", "frameIndexChanged"):
                with contextlib.suppress(TypeError, RuntimeError, AttributeError):
                    getattr(self._worker, sig).disconnect()
            self._worker.stop()
            self._worker.wait(3000)
            self._worker = None
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if self._replay_engine is not None:
            self._replay_engine.close()
            self._replay_engine = None
        if self.software_fpga is not None:
            self.software_fpga = None
            self.softwareFpgaChanged.emit()
        self._replay_total = self._replay_index = 0
        self._replay_playing = False
        self._source_label = ""
        self.replayChanged.emit()

    # ---- LIVE / MOCK -------------------------------------------------
    def _start_connection(self, mock: bool, interface: str) -> None:
        cls = FT601Connection if interface == "FT601" else FT2232HConnection
        conn = cls(mock=mock)
        if not conn.open():
            if cls is FT2232HConnection:
                hint = QCoreApplication.translate(
                    "Session", "install pyftdi and check the FT2232H USB link / udev rules")
            else:
                hint = QCoreApplication.translate(
                    "Session", "install FTDI's ftd3xx driver and check the FT601 link")
            msg = QCoreApplication.translate(
                "Session", "Cannot open {iface}: {hint}").format(iface=interface, hint=hint)
            raise SessionError(msg)
        self._connection = conn
        self._interface = interface
        worker = RadarDataWorker(connection=conn, processor=self.processor,
                                 gps_data_ref=self.site, settings=self.settings)
        worker.frameReady.connect(self._on_frame)
        worker.statusReceived.connect(self._on_status)
        worker.targetsUpdated.connect(self.targetsUpdated)
        worker.errorOccurred.connect(self._on_worker_error)
        self._worker = worker
        worker.start()
        self._source_label = f"{interface}{' MOCK' if mock else ''} > RadarDataWorker"

    # ---- REPLAY ------------------------------------------------------
    def _start_replay(self, path: str) -> None:
        from v7.replay import ReplayEngine, ReplayFormat
        try:
            from v7.software_fpga import SoftwareFPGA
        except ImportError as exc:
            msg = QCoreApplication.translate(
                "Session", "Replay needs v7.software_fpga (golden_reference.py): {0}").format(
                exc)
            raise SessionError(msg) from exc
        if not Path(path).exists():
            msg = QCoreApplication.translate("Session", "Replay source not found: {0}").format(path)
            raise SessionError(msg)
        fpga = SoftwareFPGA()
        engine = ReplayEngine(path, fpga)
        if engine.fmt is ReplayFormat.RAW_IQ_NPY:
            fpga.set_cfar_enable(True)  # as V7: avoids thousands of threshold hits on raw IQ
        if engine.total_frames == 0:
            engine.close()
            msg = QCoreApplication.translate("Session", "No frames in {0}").format(path)
            raise SessionError(msg)
        self._replay_engine = engine
        self.software_fpga = fpga
        self.softwareFpgaChanged.emit()
        worker = ReplayWorker(engine, settings=self.settings, gps=self.site,
                              frame_interval_ms=self._replay_interval)
        worker.set_loop(self._replay_loop)
        worker.frameReady.connect(self._on_frame)
        worker.targetsUpdated.connect(self.targetsUpdated)
        worker.errorOccurred.connect(self._on_worker_error)
        worker.playbackStateChanged.connect(self._on_playback_state)
        worker.frameIndexChanged.connect(self._on_frame_index)
        self._worker = worker
        self._replay_total = engine.total_frames
        self._replay_index = 0
        worker.start()
        self._source_label = f"ReplayEngine [{engine.fmt.name}] {Path(path).name}"
        self.replayChanged.emit()

    # ---- SIM ---------------------------------------------------------
    def _start_sim(self) -> None:
        demo_cls = _load_demo_simulator()
        if demo_cls is not None:
            self._demo_shim = _TkAfterShim(self)
            # 100 ms matches DemoTarget.step()'s 0.1 s kinematics (V65 runs it at 500 ms)
            self._demo = demo_cls(self._demo_frames, self._demo_ui, self._demo_shim,
                                  interval_ms=100)
            self._demo.start()
            self._demo_poll.start()
            frames = "GUI_V65_Tk.DemoSimulator"
        else:
            conn = FT2232HConnection(mock=True)
            conn.open()
            self._connection = conn
            worker = RadarDataWorker(connection=conn, processor=None, settings=self.settings)
            worker.frameReady.connect(self._on_frame)
            worker.errorOccurred.connect(self._on_worker_error)
            self._worker = worker
            worker.start()
            frames = "FT2232H MOCK"
        self._target_sim = TargetSimulator(self.site, self)
        self._target_sim.targetsUpdated.connect(self.targetsUpdated)
        self._target_sim.start(500)
        self._source_label = f"{frames} + TargetSimulator"

    def _drain_demo(self) -> None:
        latest: RadarFrame | None = None
        while True:
            try:
                latest = self._demo_frames.get_nowait()
            except queue.Empty:
                break
        while True:   # target dicts feed V65's Tk treeview only
            try:
                self._demo_ui.get_nowait()
            except queue.Empty:
                break
        if latest is not None:
            self._on_frame(latest)

    def add_sim_target(self) -> bool:
        if self._target_sim is None:
            return False
        self._target_sim.add_random_target()
        return True

    def set_site(self, lat: float, lon: float, alt: float, heading: float) -> None:
        self.site.latitude, self.site.longitude = lat, lon
        self.site.altitude, self.site.heading = alt, heading
        if self._target_sim is not None:
            self._target_sim.set_radar_position(self.site)

    # ---- worker callbacks --------------------------------------------
    def _on_frame(self, frame: RadarFrame) -> None:
        self.frames += 1
        if self._recorder.recording:
            self._recorder.record_frame(frame)
            self._record_count += 1
        self.frameReady.emit(frame)

    def _on_status(self, status: object) -> None:
        self.status_packets += 1
        self.statusReceived.emit(status)

    def _on_worker_error(self, msg: str) -> None:
        self.errors += 1
        log.error("Worker error: %s", msg)
        self.errorOccurred.emit(msg)

    def _on_playback_state(self, state: str) -> None:
        self._replay_playing = state == "playing"
        self.replayChanged.emit()

    def _on_frame_index(self, idx: int, total: int) -> None:
        self._replay_index, self._replay_total = idx, total
        self.replayChanged.emit()

    # ==================================================================
    # commands
    # ==================================================================
    def send_command(self, opcode: int, value: int) -> tuple[bool, str]:
        """Send one register write; returns ``(ok, message)``."""
        value, warning = registers.validate(opcode, value)
        if warning:
            log.warning(warning)
        if not self.running:
            return False, QCoreApplication.translate("Session", "Not connected")
        if self._mode == "SIM":
            return False, QCoreApplication.translate("Session", "SIM mode has no FPGA")
        if self._mode == "REPLAY":
            return self._send_software(opcode, value)
        if self._connection is None or not self._connection.is_open:
            return False, QCoreApplication.translate("Session", "Connection closed")
        ok = self._connection.write(RadarProtocol.build_command(opcode, value))
        if not ok:
            log.error("Write failed: 0x%02X = %d", opcode, value)
            return False, QCoreApplication.translate(
                "Session", "USB write failed (0x{0:02X})").format(opcode)
        self.commands_sent += 1
        log.info("CMD 0x%02X = %d", opcode, value)
        return True, warning or f"0x{opcode:02X} = {value}"

    def _send_software(self, opcode: int, value: int) -> tuple[bool, str]:
        fpga = self.software_fpga
        if fpga is None:
            return False, QCoreApplication.translate("Session", "No software FPGA")
        dispatch = {
            0x03: fpga.set_detect_threshold, 0x16: fpga.set_gain_shift,
            0x21: fpga.set_cfar_guard, 0x22: fpga.set_cfar_train,
            0x23: fpga.set_cfar_alpha, 0x24: fpga.set_cfar_mode,
            0x25: lambda v: fpga.set_cfar_enable(bool(v)),
            0x26: lambda v: fpga.set_mti_enable(bool(v)),
            0x27: fpga.set_dc_notch_width,
            0x28: lambda v: fpga.set_agc_enable(bool(v)),
            0x29: lambda v: fpga.set_agc_params(target=v),
            0x2A: lambda v: fpga.set_agc_params(attack=v),
            0x2B: lambda v: fpga.set_agc_params(decay=v),
            0x2C: lambda v: fpga.set_agc_params(holdoff=v),
        }
        handler = dispatch.get(opcode)
        if handler is None:
            return False, QCoreApplication.translate(
                "Session", "0x{0:02X} not modelled by SoftwareFPGA").format(opcode)
        handler(value)
        self.commands_sent += 1
        log.info("SoftwareFPGA 0x%02X = %d", opcode, value)
        self.softwareFpgaChanged.emit()
        if isinstance(self._worker, ReplayWorker) and not self._replay_playing:
            self._worker.seek(self._worker.current_index)   # show the effect immediately
        return True, QCoreApplication.translate(
            "Session", "SW-FPGA 0x{0:02X} = {1}").format(opcode, value)

    # ==================================================================
    # replay transport
    # ==================================================================
    def _replay_worker(self) -> ReplayWorker | None:
        return self._worker if isinstance(self._worker, ReplayWorker) else None

    def replay_play(self) -> None:
        if (w := self._replay_worker()) is not None:
            w.play()

    def replay_pause(self) -> None:
        if (w := self._replay_worker()) is not None:
            w.pause()

    def replay_toggle(self) -> None:
        if self._replay_playing:
            self.replay_pause()
        else:
            self.replay_play()

    def replay_seek(self, index: int) -> None:
        if (w := self._replay_worker()) is not None:
            w.seek(index)
            self._replay_index = w.current_index
            self.replayChanged.emit()

    def replay_step(self, delta: int) -> None:
        if (w := self._replay_worker()) is not None:
            if self._replay_playing:
                w.pause()
            self.replay_seek(w.current_index + delta)

    def replay_set_interval(self, ms: int) -> None:
        self._replay_interval = max(10, int(ms))
        if (w := self._replay_worker()) is not None:
            w.set_frame_interval(self._replay_interval)
        self.replayChanged.emit()

    def replay_set_loop(self, loop: bool) -> None:
        self._replay_loop = bool(loop)
        if (w := self._replay_worker()) is not None:
            w.set_loop(self._replay_loop)
        self.replayChanged.emit()

    # ==================================================================
    # recording
    # ==================================================================
    def start_recording(self, directory: str) -> str:
        """Start HDF5 recording into *directory*; returns the file path."""
        if not HDF5_AVAILABLE:
            msg = QCoreApplication.translate("Session", "Recording needs h5py (pip install h5py)")
            raise SessionError(msg)
        if self.recording:
            return self._record_path
        d = Path(directory).expanduser()
        try:
            d.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            msg = QCoreApplication.translate(
                "Session", "Cannot create recording folder {0}: {1}").format(d, exc)
            raise SessionError(msg) from exc
        path = d / time.strftime("aeris10_%Y%m%d_%H%M%S.h5")
        self._recorder.start(str(path))
        if not self._recorder.recording:
            msg = QCoreApplication.translate("Session", "Cannot open {0} for writing").format(path)
            raise SessionError(msg)
        self._record_path = str(path)
        self._record_started = time.perf_counter()
        self._record_count = 0
        self.recordingChanged.emit()
        return self._record_path

    def stop_recording(self) -> None:
        if self._recorder.recording:
            self._recorder.stop()
            self.recordingChanged.emit()

    # ==================================================================
    # GPS (STM32 USB CDC)
    # ==================================================================
    def list_gps_devices(self) -> list[dict]:
        from v7.hardware import STM32USBInterface
        if self._stm32 is None:
            self._stm32 = STM32USBInterface()
        return self._stm32.list_devices()

    def open_gps(self, device: dict) -> bool:
        from v7.hardware import STM32USBInterface
        self.close_gps()
        if self._stm32 is None:
            self._stm32 = STM32USBInterface()
        if not self._stm32.open_device(device):
            return False
        self._gps_device = device.get("description", "STM32")
        self._gps_worker = GPSDataWorker(stm32=self._stm32, usb_parser=USBPacketParser())
        self._gps_worker.gpsReceived.connect(self._on_gps)
        self._gps_worker.errorOccurred.connect(self._on_worker_error)
        self._gps_worker.start()
        self.gpsChanged.emit()
        return True

    def close_gps(self) -> None:
        if self._gps_worker is not None:
            self._gps_worker.stop()
            self._gps_worker.wait(2000)
            self._gps_worker = None
        if self._stm32 is not None and self._stm32.is_open:
            self._stm32.close()
        self._gps_device = ""
        self.gpsChanged.emit()

    def _on_gps(self, gps: GPSData) -> None:
        self._gps_count += 1
        s = self.site
        s.latitude, s.longitude, s.altitude = gps.latitude, gps.longitude, gps.altitude
        s.pitch, s.heading, s.timestamp = gps.pitch, gps.heading, gps.timestamp
        if self._target_sim is not None:
            self._target_sim.set_radar_position(s)
        self.gpsChanged.emit()
