"""Adapters that drive the showcase from the project's existing fake data sources.

No new data is synthesised here.  Each source wraps an existing generator:

=========  ==============================================================
MOCK       ``radar_protocol.FT2232HConnection(mock=True)``: the 11-byte
           packet stream, parsed by ``v7.workers.RadarDataWorker``
           (the same path the V7 dashboard uses in Mock mode)
DEMO       ``GUI_V65_Tk.DemoSimulator``: moving Gaussian targets on the
           range-Doppler map (the V65 ``--demo`` mode), run on a Qt timer
           shim in place of Tk ``after()``
REPLAY     ``v7.replay.ReplayEngine`` + ``v7.workers.ReplayWorker``:
           defaults to the committed ADI CN0566 co-sim frame in
           ``9_2_FPGA/tb/cosim/real_data/hex``
TRACKS     ``v7.workers.TargetSimulator``: the geo-referenced tracks behind
           the V7 Map View demo mode
=========  ==============================================================
"""

from __future__ import annotations

import contextlib
import logging
import queue
import sys
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

GUI_DIR = Path(__file__).resolve().parents[1]
if str(GUI_DIR) not in sys.path:
    sys.path.insert(0, str(GUI_DIR))

from radar_protocol import FT2232HConnection, RadarFrame  # noqa: E402
from v7.models import GPSData  # noqa: E402
from v7.workers import RadarDataWorker, ReplayWorker, TargetSimulator  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable

log = logging.getLogger("showcase.sources")

DEFAULT_REPLAY = GUI_DIR.parent / "9_2_FPGA" / "tb" / "cosim" / "real_data" / "hex"

# Same default radar position as v7.dashboard.RadarDashboard
DEFAULT_RADAR_POSITION = GPSData(
    latitude=41.9028, longitude=12.4964, altitude=0.0, pitch=0.0, heading=0.0,
)


class _TkAfterShim(QObject):
    """Minimal ``tk.Tk.after`` / ``after_cancel`` implemented on QTimer.

    Lets the Tk-based ``GUI_V65_Tk.DemoSimulator`` run unmodified inside a Qt
    event loop.
    """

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
    except (ImportError, NameError) as exc:  # NameError: tkinter missing -> tk.Tk annotation
        log.warning("DEMO source unavailable (GUI_V65_Tk import failed: %s)", exc)
        return None
    return DemoSimulator


class FrameHub(QObject):
    """Owns the active RadarFrame source and re-emits its frames on the GUI thread."""

    frameArrived = pyqtSignal(object)   # RadarFrame
    sourceChanged = pyqtSignal(str)

    SOURCES = ("MOCK", "DEMO", "REPLAY")

    TAGS: ClassVar[dict[str, str]] = {
        "MOCK": "FT2232HConnection(mock) > RadarDataWorker",
        "DEMO": "GUI_V65_Tk.DemoSimulator",
        "REPLAY": "ReplayEngine > ReplayWorker",
    }

    def __init__(self, replay_path: Path | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._replay_path = Path(replay_path) if replay_path else DEFAULT_REPLAY
        self._name = ""
        self._worker = None          # RadarDataWorker | ReplayWorker
        self._connection = None
        self._replay_engine = None
        self._demo = None
        self._demo_shim: _TkAfterShim | None = None
        self._demo_frames: queue.Queue = queue.Queue(maxsize=4)
        self._demo_ui: queue.Queue = queue.Queue()
        self._poll = QTimer(self)
        self._poll.setInterval(30)
        self._poll.timeout.connect(self._drain_demo)

    # ------------------------------------------------------------------
    @property
    def name(self) -> str:
        return self._name

    def tag(self) -> str:
        if self._name == "REPLAY":
            return f"{self.TAGS['REPLAY']} [{self._replay_path.name}]"
        return self.TAGS.get(self._name, "")

    def switch(self, name: str) -> bool:
        name = name.upper()
        if name not in self.SOURCES or name == self._name:
            return False
        self.stop()
        try:
            started = {"MOCK": self._start_mock, "DEMO": self._start_demo,
                       "REPLAY": self._start_replay}[name]()
        except (OSError, ValueError, RuntimeError, ImportError) as exc:
            log.error("Failed to start %s source: %s", name, exc)
            started = False
        if not started:
            self.stop()
            return False
        self._name = name
        log.info("Frame source -> %s (%s)", name, self.tag())
        self.sourceChanged.emit(name)
        return True

    def stop(self) -> None:
        self._poll.stop()
        if self._demo is not None:
            self._demo.stop()
            self._demo = None
        if self._demo_shim is not None:
            self._demo_shim.deleteLater()
            self._demo_shim = None
        if self._worker is not None:
            self._worker.frameReady.disconnect(self.frameArrived)
            self._worker.stop()
            self._worker.wait(3000)
            self._worker = None
        if self._connection is not None:
            self._connection.close()
            self._connection = None
        if self._replay_engine is not None:
            self._replay_engine.close()
            self._replay_engine = None
        self._name = ""

    # ------------------------------------------------------------------
    def _start_mock(self) -> bool:
        conn = FT2232HConnection(mock=True)
        if not conn.open():
            return False
        self._connection = conn
        self._worker = RadarDataWorker(connection=conn)
        self._worker.frameReady.connect(self.frameArrived)
        self._worker.start()
        return True

    def _start_demo(self) -> bool:
        demo_cls = _load_demo_simulator()
        if demo_cls is None:
            return False
        self._demo_shim = _TkAfterShim(self)
        # 100 ms matches DemoTarget.step()'s 0.1 s kinematics (V65 runs it at 500 ms)
        self._demo = demo_cls(self._demo_frames, self._demo_ui, self._demo_shim,
                              interval_ms=100)
        self._demo.start()
        self._poll.start()
        return True

    def _start_replay(self) -> bool:
        from v7.replay import ReplayEngine, ReplayFormat
        fpga = None
        with contextlib.suppress(ImportError):
            from v7.software_fpga import SoftwareFPGA
            fpga = SoftwareFPGA()
        engine = ReplayEngine(str(self._replay_path), fpga)
        if engine.fmt is ReplayFormat.RAW_IQ_NPY and fpga is None:
            msg = "raw IQ replay needs v7.software_fpga"
            raise RuntimeError(msg)
        self._replay_engine = engine
        self._worker = ReplayWorker(engine, gps=DEFAULT_RADAR_POSITION, frame_interval_ms=150)
        self._worker.set_loop(True)
        self._worker.frameReady.connect(self.frameArrived)
        self._worker.start()
        return True

    def _drain_demo(self) -> None:
        latest: RadarFrame | None = None
        while True:
            try:
                latest = self._demo_frames.get_nowait()
            except queue.Empty:
                break
        while True:  # target dicts are informational for the Tk treeview only
            try:
                self._demo_ui.get_nowait()
            except queue.Empty:
                break
        if latest is not None:
            self.frameArrived.emit(latest)


class TrackHub(QObject):
    """Wraps v7's TargetSimulator (lat/lon tracks, classification, elevation)."""

    tracksUpdated = pyqtSignal(list)   # list[RadarTarget]

    TAG = "v7.workers.TargetSimulator"

    def __init__(self, radar_position: GPSData = DEFAULT_RADAR_POSITION,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.radar_position = radar_position
        self._sim = TargetSimulator(radar_position, self)
        self._sim.targetsUpdated.connect(self.tracksUpdated)

    def start(self) -> None:
        self._sim.start(500)

    def stop(self) -> None:
        self._sim.stop()

    def add_random_target(self) -> None:
        self._sim.add_random_target()
