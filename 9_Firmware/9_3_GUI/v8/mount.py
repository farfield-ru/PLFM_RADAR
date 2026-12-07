"""Antenna mount link: streams the console's beam azimuth to the ESP32 mount over UDP.

The mount (``9_Firmware/9_4_Mount``) is a stepper rotator on WiFi. It broadcasts
``AER1 HELLO`` beacons, so it is found without configuration, and answers every
command with ``AER1 TLM`` telemetry. The console sends ``AER1 SET`` at
:data:`SEND_HZ`: either track an angle moving at a speed, or hold. Each SET carries
the console time it was computed at, so the mount can tell how late a packet is
(WiFi sometimes holds packets back and delivers them in bursts) and extrapolate it
to the present. If SETs stop, the mount brakes to a stop by itself.

Angles here are *mechanical*: 0 deg is the mount zero, which the operator aligns
with the site heading (``ZERO``). Beam azimuth = site heading + mount angle.
"""

from __future__ import annotations

import logging
import math
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtNetwork import QAbstractSocket, QHostAddress, QUdpSocket

if TYPE_CHECKING:
    from collections.abc import Callable

    from .prefs import Prefs

log = logging.getLogger("v8.mount")

MAGIC = "AER1"
CMD_PORT = 47100        # mount listens here
CONSOLE_PORT = 47101    # console listens here (beacons + telemetry)
SEND_HZ = 20
LINK_TIMEOUT_S = 1.5    # no telemetry for this long -> "lost"
BEACON_TIMEOUT_S = 5.0  # forget a discovered mount after this long without beacons


@dataclass(frozen=True)
class Setpoint:
    track: bool          # False: decelerate and hold
    angle: float = 0.0   # mechanical degrees
    speed: float = 0.0   # degrees per second


def wrap180(deg: float) -> float:
    return (deg + 180.0) % 360.0 - 180.0


def console_ms(t: float | None = None) -> int:
    """Console clock for SET timestamps: monotonic milliseconds, wrapping at 2**32.

    ``perf_counter`` rather than ``monotonic``: on Windows before Python 3.13 the latter
    ticks every 15.6 ms, which would jitter the timestamps and the PPI sweep.
    """
    return int((time.perf_counter() if t is None else t) * 1000.0) & 0xFFFFFFFF


def format_set(seq: int, sp: Setpoint, motor: bool, time_ms: int) -> bytes:
    mode = "T" if sp.track else "H"
    angle = sp.angle % 360.0 if sp.track else 0.0
    speed = sp.speed if sp.track else 0.0
    return (f"{MAGIC} SET {seq} {mode} {angle:.3f} {speed:.3f} {int(motor)} "
            f"{time_ms & 0xFFFFFFFF}").encode()


def parse(datagram: bytes) -> dict | None:
    """Decode a HELLO or TLM datagram; ``None`` for anything else."""
    try:
        f = datagram.decode("ascii").split()
        if len(f) < 2 or f[0] != MAGIC:
            return None
        if f[1] == "HELLO" and len(f) >= 5:
            return {"kind": "HELLO", "name": f[2], "fw": f[3], "stepsPerRev": int(f[4])}
        if f[1] == "TLM" and len(f) >= 10:
            return {"kind": "TLM", "seq": int(f[2]), "angle": float(f[3]), "speed": float(f[4]),
                    "target": float(f[5]), "state": f[6], "motor": f[7] == "1",
                    "rssi": int(f[8]), "steps": int(f[9])}
    except (UnicodeDecodeError, ValueError):
        return None
    return None


class MountLink(QObject):
    """UDP client for the mount; ``setpoint()`` supplies what to command now."""

    changed = pyqtSignal()

    def __init__(self, prefs: Prefs, setpoint: Callable[[], Setpoint],
                 parent: QObject | None = None, cmd_port: int = CMD_PORT,
                 listen_port: int = CONSOLE_PORT) -> None:
        super().__init__(parent)
        self._prefs = prefs
        self._setpoint = setpoint
        self._cmd_port = cmd_port
        self._seq = 0
        self._sent: dict[int, float] = {}                       # seq -> send time
        self._discovered: tuple[str, float] | None = None       # (host, last beacon time)
        self._hello: dict = {}
        self._tlm: dict = {}
        self._tlm_time = 0.0
        self._rtt = 0.0
        self._error = 0.0
        self._was_enabled = False

        self._sock = QUdpSocket(self)
        mode = (QAbstractSocket.BindFlag.ShareAddress
                | QAbstractSocket.BindFlag.ReuseAddressHint)
        if not self._sock.bind(QHostAddress(QHostAddress.SpecialAddress.AnyIPv4), listen_port,
                               mode):
            log.warning("Mount link: cannot listen on UDP %d: %s", listen_port,
                        self._sock.errorString())
        self._sock.readyRead.connect(self._read)

        self._timer = QTimer(self)
        self._timer.setInterval(round(1000 / SEND_HZ))
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        prefs.changed.connect(self._on_pref)

    def shutdown(self) -> None:
        if self.enabled and self.host:
            self._send(format_set(self._next_seq(), Setpoint(False), self.motorEnabled,
                                  console_ms()))
        self._timer.stop()
        self._sock.close()

    # ------------------------------------------------------------------
    def _on_pref(self, key: str) -> None:
        if key.startswith("mount"):
            self.changed.emit()

    def _next_seq(self) -> int:
        self._seq += 1
        return self._seq

    def _send(self, payload: bytes) -> None:
        host = self.host
        if host:
            self._sock.writeDatagram(payload, QHostAddress(host), self._cmd_port)

    def _tick(self) -> None:
        now = time.perf_counter()
        if self._discovered and now - self._discovered[1] > BEACON_TIMEOUT_S \
                and now - self._tlm_time > BEACON_TIMEOUT_S:
            self._discovered = None
            self.changed.emit()
        enabled = self.enabled
        if not enabled:
            if self._was_enabled:      # stop now instead of waiting for the mount's watchdog
                self._send(format_set(self._next_seq(), Setpoint(False), self.motorEnabled,
                                      console_ms()))
                self._was_enabled = False
                self.changed.emit()
            return
        self._was_enabled = True
        if not self.host:
            return
        sp = self._setpoint()
        seq = self._next_seq()
        self._sent[seq] = now
        if len(self._sent) > 4 * SEND_HZ:
            for old in sorted(self._sent)[:SEND_HZ]:
                del self._sent[old]
        self._send(format_set(seq, sp, self.motorEnabled, console_ms(now)))
        if self._tlm_time and now - self._tlm_time > LINK_TIMEOUT_S:
            self.changed.emit()        # link went stale

    def _read(self) -> None:
        while self._sock.hasPendingDatagrams():
            dg = self._sock.receiveDatagram()
            msg = parse(bytes(dg.data()))
            if msg is None:
                continue
            sender = dg.senderAddress()
            host = sender.toString().removeprefix("::ffff:")
            now = time.perf_counter()
            if msg["kind"] == "HELLO":
                first = self._discovered is None or self._discovered[0] != host
                self._discovered = (host, now)
                self._hello = msg
                if first:
                    log.info("Mount %s found at %s (fw %s, %d steps/rev)", msg["name"], host,
                             msg["fw"], msg["stepsPerRev"])
                    self.changed.emit()
                continue
            sent = self._sent.pop(msg["seq"], None)
            if sent is not None:
                rtt = now - sent
                self._rtt = rtt if not self._rtt else 0.8 * self._rtt + 0.2 * rtt
            # the mount's target is the beam extrapolated to the moment of the reply
            tracking = msg["state"] == "TRACK"
            self._error = wrap180(msg["target"] - msg["angle"]) if tracking else 0.0
            self._tlm = msg
            self._tlm_time = now
            self.changed.emit()

    # ------------------------------------------------------------------
    # QML API
    # ------------------------------------------------------------------
    @pyqtProperty(bool, notify=changed)
    def enabled(self) -> bool:
        return bool(self._prefs.get("mountEnabled"))

    @pyqtProperty(bool, notify=changed)
    def motorEnabled(self) -> bool:
        return bool(self._prefs.get("mountMotor"))

    @pyqtProperty(str, notify=changed)
    def host(self) -> str:
        manual = str(self._prefs.get("mountHost")).strip()
        if manual:
            return manual
        return self._discovered[0] if self._discovered else ""

    @pyqtProperty(str, notify=changed)
    def discoveredHost(self) -> str:
        return self._discovered[0] if self._discovered else ""

    @pyqtProperty(str, notify=changed)
    def name(self) -> str:
        return str(self._hello.get("name", ""))

    @pyqtProperty(str, notify=changed)
    def firmware(self) -> str:
        return str(self._hello.get("fw", ""))

    @pyqtProperty(int, notify=changed)
    def stepsPerRev(self) -> int:
        return int(self._hello.get("stepsPerRev", 0))

    @pyqtProperty(str, notify=changed)
    def state(self) -> str:
        """off | searching | connecting | linked | lost"""
        if not self.enabled:
            return "off"
        if not self.host:
            return "searching"
        if not self._tlm_time:
            return "connecting"
        return "linked" if time.perf_counter() - self._tlm_time <= LINK_TIMEOUT_S else "lost"

    @pyqtProperty(bool, notify=changed)
    def linked(self) -> bool:
        return self.state == "linked"

    @pyqtProperty(str, notify=changed)
    def mountState(self) -> str:
        """The mount's own state: IDLE | TRACK | HOLD | LOST."""
        return str(self._tlm.get("state", ""))

    @pyqtProperty(float, notify=changed)
    def angle(self) -> float:
        return float(self._tlm.get("angle", math.nan))

    @pyqtSlot(result=float)
    def angleNow(self) -> float:
        """Mount angle extrapolated to now (the PPI polls this per frame, like the beam)."""
        if not self._tlm or not self.linked:
            return math.nan
        # the reported angle was sampled about half a round trip before it arrived
        dt = time.perf_counter() - self._tlm_time + self._rtt / 2.0
        return (self._tlm["angle"] + self._tlm["speed"] * dt) % 360.0

    @pyqtProperty(float, notify=changed)
    def speed(self) -> float:
        return float(self._tlm.get("speed", 0.0))

    @pyqtProperty(bool, notify=changed)
    def motorOn(self) -> bool:
        return bool(self._tlm.get("motor", False))

    @pyqtProperty(int, notify=changed)
    def rssi(self) -> int:
        return int(self._tlm.get("rssi", 0))

    @pyqtProperty(float, notify=changed)
    def rttMs(self) -> float:
        return self._rtt * 1000.0

    @pyqtProperty(float, notify=changed)
    def error(self) -> float:
        """Beam minus actual mount angle (deg) while tracking, as the mount sees it."""
        return self._error

    @pyqtSlot(float)
    def jog(self, delta_deg: float) -> None:
        if self.enabled and self.host:
            self._send(f"{MAGIC} JOG {self._next_seq()} {delta_deg:.3f}".encode())

    @pyqtSlot()
    def zero(self) -> None:
        if self.enabled and self.host:
            self._send(f"{MAGIC} ZERO {self._next_seq()}".encode())
