"""FPGA host-register table and the editable register model behind the Control view.

Opcodes come from ``radar_protocol.Opcode``; widths, reset defaults and value
ranges follow the ``case (usb_cmd_opcode)`` block and reset branch of
``9_2_FPGA/radar_system_top.v`` (the single source of truth).  Readback fields
name the ``StatusResponse`` attribute that echoes the register, and ``sw_attr``
the matching ``v7.software_fpga.SoftwareFPGA`` attribute used during replay.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from PyQt6.QtCore import (
    QT_TRANSLATE_NOOP, QAbstractListModel, QByteArray, QCoreApplication, QModelIndex, Qt,
    pyqtProperty, pyqtSignal, pyqtSlot,
)

from radar_protocol import Opcode

if TYPE_CHECKING:
    from collections.abc import Callable

log = logging.getLogger("v8.registers")

FPGA_CLOCK_HZ = 100e6   # chirp-timing registers count clk_100m cycles
CTX = "Registers"       # translation context (labels are marked with QT_TRANSLATE_NOOP)


_ON = QT_TRANSLATE_NOOP("Registers", "ON")
_OFF = QT_TRANSLATE_NOOP("Registers", "OFF")
_NONE = QT_TRANSLATE_NOOP("Registers", "NONE")
_US = QT_TRANSLATE_NOOP("Registers", "{0:.2f} µs")
_ALPHA = QT_TRANSLATE_NOOP("Registers", "alpha {0:.3f}")
_ATTEN = QT_TRANSLATE_NOOP("Registers", "ATTEN {0}")
_GAIN = QT_TRANSLATE_NOOP("Registers", "GAIN {0}")
_CLAMP16 = QT_TRANSLATE_NOOP("Registers", "value clamped to 16 bits")
_RANGE = QT_TRANSLATE_NOOP("Registers", "{name}: {value} out of range {lo}-{hi}")
_BAD_PRESET = QT_TRANSLATE_NOOP("Registers", "not an AERIS-10 register preset (format={0!r})")
_UNKNOWN = QT_TRANSLATE_NOOP("Registers", "unknown register {0}")
_CLAMPED = QT_TRANSLATE_NOOP("Registers", "{0} clamped to {1}")
_NOT_LOADED = QT_TRANSLATE_NOOP("Registers", "Preset not loaded: {0}")


def tr(text: str) -> str:
    """Translate a register-table string at display time (the table is built before
    the translator is installed, so its strings are only marked, not translated)."""
    return QCoreApplication.translate(CTX, text) if text else text


@dataclass(frozen=True)
class RegisterSpec:
    """One host-writable FPGA register."""

    opcode: int
    label: str
    group: str
    bits: int
    default: int
    minimum: int = 0
    maximum: int | None = None
    kind: str = "int"                     # int | bool | enum | mask | cycles
    options: tuple[tuple[int, str], ...] = ()
    hint: str = ""
    readback: str = ""                    # StatusResponse attribute
    sw_attr: str = ""                     # SoftwareFPGA attribute

    @property
    def max_value(self) -> int:
        return (1 << self.bits) - 1 if self.maximum is None else self.maximum

    @property
    def name(self) -> str:
        return Opcode(self.opcode).name

    def clamp(self, value: int) -> int:
        return max(self.minimum, min(int(value), self.max_value))

    def describe(self, value: int) -> str:
        """Human-readable rendering of *value* (enum label, mask bits, time), translated."""
        if self.kind == "bool":
            return tr(_ON) if value else tr(_OFF)
        if self.kind == "enum":
            label = dict(self.options).get(value)
            return tr(label) if label else f"{value}?"
        if self.kind == "mask":
            on = [tr(lbl) for bit, lbl in self.options if value & (1 << bit)]
            return "+".join(on) if on else tr(_NONE)
        if self.kind == "cycles":
            return tr(_US).format(value / FPGA_CLOCK_HZ * 1e6)
        if self.opcode == Opcode.CFAR_ALPHA:
            return tr(_ALPHA).format(value / 16)
        if self.opcode == Opcode.GAIN_SHIFT:
            if value & 0x8:
                return tr(_ATTEN).format(value & 0x7)
            return tr(_GAIN).format(value & 0x7)
        return str(value)


_OP = Opcode
REGISTERS: tuple[RegisterSpec, ...] = (
    # ---- operation ---------------------------------------------------
    RegisterSpec(
        _OP.RADAR_MODE, QT_TRANSLATE_NOOP("Registers", "Radar mode"),
        QT_TRANSLATE_NOOP("Registers", "OPERATION"), 2, 1, maximum=2, kind="enum",
        options=((0, QT_TRANSLATE_NOOP("Registers", "STM32")),
                 (1, QT_TRANSLATE_NOOP("Registers", "AUTO-SCAN")),
                 (2, QT_TRANSLATE_NOOP("Registers", "SINGLE CHIRP"))),
        hint=QT_TRANSLATE_NOOP("Registers",
                               "00 STM32-driven, 01 free-running, 10 one chirp per trigger"),
        readback="radar_mode"),
    RegisterSpec(
        _OP.STREAM_CONTROL, QT_TRANSLATE_NOOP("Registers", "Stream enable"),
        QT_TRANSLATE_NOOP("Registers", "OPERATION"), 3, 0b111, kind="mask",
        options=((0, QT_TRANSLATE_NOOP("Registers", "RANGE")),
                 (1, QT_TRANSLATE_NOOP("Registers", "DOPPLER")),
                 (2, QT_TRANSLATE_NOOP("Registers", "CFAR"))),
        hint=QT_TRANSLATE_NOOP("Registers",
                               "USB stream mask: bit0 range, bit1 Doppler, bit2 CFAR"),
        readback="stream_ctrl"),
    RegisterSpec(
        _OP.RANGE_MODE, QT_TRANSLATE_NOOP("Registers", "Range mode"),
        QT_TRANSLATE_NOOP("Registers", "OPERATION"), 2, 0, maximum=2, kind="enum",
        options=((0, QT_TRANSLATE_NOOP("Registers", "AUTO")),
                 (1, QT_TRANSLATE_NOOP("Registers", "SHORT")),
                 (2, QT_TRANSLATE_NOOP("Registers", "LONG"))),
        readback="range_mode"),
    # ---- waveform timing -----------------------------------------------
    RegisterSpec(_OP.LONG_CHIRP, QT_TRANSLATE_NOOP("Registers", "Long chirp"),
                 QT_TRANSLATE_NOOP("Registers", "WAVEFORM"), 16, 3000, kind="cycles",
                 readback="long_chirp"),
    RegisterSpec(_OP.LONG_LISTEN, QT_TRANSLATE_NOOP("Registers", "Long listen"),
                 QT_TRANSLATE_NOOP("Registers", "WAVEFORM"), 16, 13700, kind="cycles",
                 readback="long_listen"),
    RegisterSpec(_OP.GUARD, QT_TRANSLATE_NOOP("Registers", "Guard"),
                 QT_TRANSLATE_NOOP("Registers", "WAVEFORM"), 16, 17540, kind="cycles",
                 readback="guard"),
    RegisterSpec(_OP.SHORT_CHIRP, QT_TRANSLATE_NOOP("Registers", "Short chirp"),
                 QT_TRANSLATE_NOOP("Registers", "WAVEFORM"), 16, 50, kind="cycles",
                 readback="short_chirp"),
    RegisterSpec(_OP.SHORT_LISTEN, QT_TRANSLATE_NOOP("Registers", "Short listen"),
                 QT_TRANSLATE_NOOP("Registers", "WAVEFORM"), 16, 17450, kind="cycles",
                 readback="short_listen"),
    RegisterSpec(
        _OP.CHIRPS_PER_ELEV, QT_TRANSLATE_NOOP("Registers", "Chirps / elevation"),
        QT_TRANSLATE_NOOP("Registers", "WAVEFORM"), 6, 32, minimum=1, maximum=32,
        hint=QT_TRANSLATE_NOOP("Registers",
                               "FPGA clamps to the 32-chirp Doppler frame; ≠32 flags a mismatch"),
        readback="chirps_per_elev"),
    # ---- signal processing ---------------------------------------------
    RegisterSpec(
        _OP.DETECT_THRESHOLD, QT_TRANSLATE_NOOP("Registers", "Detect threshold"),
        QT_TRANSLATE_NOOP("Registers", "PROCESSING"), 16, 10000,
        hint=QT_TRANSLATE_NOOP("Registers", "Simple-threshold detector level (CFAR off)"),
        readback="cfar_threshold", sw_attr="detect_threshold"),
    RegisterSpec(
        _OP.GAIN_SHIFT, QT_TRANSLATE_NOOP("Registers", "Digital gain"),
        QT_TRANSLATE_NOOP("Registers", "PROCESSING"), 4, 0,
        hint=QT_TRANSLATE_NOOP("Registers", "[3] direction (1 = attenuate), [2:0] shift"),
        sw_attr="gain_shift"),
    RegisterSpec(_OP.MTI_ENABLE, QT_TRANSLATE_NOOP("Registers", "MTI canceller"),
                 QT_TRANSLATE_NOOP("Registers", "PROCESSING"), 1, 0, kind="bool",
                 sw_attr="mti_enable"),
    RegisterSpec(
        _OP.DC_NOTCH_WIDTH, QT_TRANSLATE_NOOP("Registers", "DC notch width"),
        QT_TRANSLATE_NOOP("Registers", "PROCESSING"), 3, 0,
        hint=QT_TRANSLATE_NOOP("Registers", "Zero-Doppler bins notched each side"),
        sw_attr="dc_notch_width"),
    # ---- CFAR ----------------------------------------------------------
    RegisterSpec(
        _OP.CFAR_ENABLE, QT_TRANSLATE_NOOP("Registers", "CFAR enable"),
        QT_TRANSLATE_NOOP("Registers", "CFAR"), 1, 0, kind="bool",
        hint=QT_TRANSLATE_NOOP("Registers", "Off = simple threshold detector"),
        sw_attr="cfar_enable"),
    RegisterSpec(
        _OP.CFAR_MODE, QT_TRANSLATE_NOOP("Registers", "CFAR mode"),
        QT_TRANSLATE_NOOP("Registers", "CFAR"), 2, 0, maximum=2, kind="enum",
        options=((0, QT_TRANSLATE_NOOP("Registers", "CA")),
                 (1, QT_TRANSLATE_NOOP("Registers", "GO")),
                 (2, QT_TRANSLATE_NOOP("Registers", "SO"))),
        sw_attr="cfar_mode"),
    RegisterSpec(_OP.CFAR_GUARD, QT_TRANSLATE_NOOP("Registers", "Guard cells"),
                 QT_TRANSLATE_NOOP("Registers", "CFAR"), 4, 2, sw_attr="cfar_guard"),
    RegisterSpec(_OP.CFAR_TRAIN, QT_TRANSLATE_NOOP("Registers", "Training cells"),
                 QT_TRANSLATE_NOOP("Registers", "CFAR"), 5, 8, minimum=1, sw_attr="cfar_train"),
    RegisterSpec(_OP.CFAR_ALPHA, QT_TRANSLATE_NOOP("Registers", "Alpha (Q4.4)"),
                 QT_TRANSLATE_NOOP("Registers", "CFAR"), 8, 0x30,
                 hint=QT_TRANSLATE_NOOP("Registers", "0x30 = 3.0"), sw_attr="cfar_alpha"),
    # ---- AGC -----------------------------------------------------------
    RegisterSpec(_OP.AGC_ENABLE, QT_TRANSLATE_NOOP("Registers", "AGC enable"),
                 QT_TRANSLATE_NOOP("Registers", "AGC"), 1, 0, kind="bool",
                 readback="agc_enable", sw_attr="agc_enable"),
    RegisterSpec(_OP.AGC_TARGET, QT_TRANSLATE_NOOP("Registers", "Peak target"),
                 QT_TRANSLATE_NOOP("Registers", "AGC"), 8, 200, sw_attr="agc_target"),
    RegisterSpec(_OP.AGC_ATTACK, QT_TRANSLATE_NOOP("Registers", "Attack step"),
                 QT_TRANSLATE_NOOP("Registers", "AGC"), 4, 1, sw_attr="agc_attack"),
    RegisterSpec(_OP.AGC_DECAY, QT_TRANSLATE_NOOP("Registers", "Decay step"),
                 QT_TRANSLATE_NOOP("Registers", "AGC"), 4, 1, sw_attr="agc_decay"),
    RegisterSpec(_OP.AGC_HOLDOFF, QT_TRANSLATE_NOOP("Registers", "Holdoff frames"),
                 QT_TRANSLATE_NOOP("Registers", "AGC"), 4, 4, sw_attr="agc_holdoff"),
)

BY_OPCODE: dict[int, RegisterSpec] = {r.opcode: r for r in REGISTERS}

# One-shot commands (no stored value)
ACTIONS: dict[str, tuple[int, int]] = {
    "trigger": (_OP.TRIGGER_PULSE, 1),
    "selfTest": (_OP.SELF_TEST_TRIGGER, 1),
    "selfTestRead": (_OP.SELF_TEST_STATUS, 0),
    "status": (_OP.STATUS_REQUEST, 0),
}

PRESET_FORMAT = "aeris10-registers/1"


def validate(opcode: int, value: int) -> tuple[int, str]:
    """Clamp *value* for *opcode*; return ``(value, warning)`` (warning empty if in range)."""
    spec = BY_OPCODE.get(opcode)
    if spec is None:
        if not 0 <= value <= 0xFFFF:
            return max(0, min(value, 0xFFFF)), tr(_CLAMP16)
        return value, ""
    clamped = spec.clamp(value)
    if clamped != value:
        return clamped, tr(_RANGE).format(
            name=spec.name, value=value, lo=spec.minimum, hi=spec.max_value)
    return clamped, ""


# ======================================================================
class RegisterModel(QAbstractListModel):
    """Editable register table: pending value, last applied value, readback.

    *sender* is ``callable(opcode, value) -> bool``; it returns ``True`` when
    the command left the host (or was applied to the software FPGA).
    """

    changed = pyqtSignal()
    applied = pyqtSignal(int, int)          # opcode, value

    _FIELDS = ("opcode", "opHex", "name", "label", "group", "bits", "minimum", "maximum",
               "defaultValue", "kind", "options", "hint", "value", "appliedValue",
               "readback", "dirty", "mismatch", "detail", "readbackDetail")

    def __init__(self, sender: Callable[[int, int], bool], parent=None) -> None:
        super().__init__(parent)
        self._sender = sender
        self._specs = list(REGISTERS)
        self._value = {r.opcode: r.default for r in self._specs}
        self._applied: dict[int, int] = {}
        self._readback: dict[int, int] = {}
        self._roles = {Qt.ItemDataRole.UserRole + i + 1: f.encode()
                      for i, f in enumerate(self._FIELDS)}
        self._rev = 0
        self.changed.connect(self._bump)

    def _bump(self) -> None:
        self._rev += 1

    # ---- Qt model ----------------------------------------------------
    def rowCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._specs)

    def roleNames(self) -> dict[int, QByteArray]:
        return {k: QByteArray(v) for k, v in self._roles.items()}

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or role not in self._roles:
            return None
        return self._field(self._specs[index.row()], self._roles[role].decode())

    def baseline(self, opcode: int) -> int:
        """Best knowledge of the device value: last sent, else readback, else reset default."""
        if opcode in self._applied:
            return self._applied[opcode]
        if opcode in self._readback:
            return self._readback[opcode]
        return BY_OPCODE[opcode].default

    def is_dirty(self, opcode: int) -> bool:
        return self._value[opcode] != self.baseline(opcode)

    def _field(self, s: RegisterSpec, f: str) -> Any:
        val = self._value[s.opcode]
        app = self._applied.get(s.opcode, -1)
        rb = self._readback.get(s.opcode, -1)
        return {
            "opcode": s.opcode, "opHex": f"0x{s.opcode:02X}", "name": s.name,
            "label": tr(s.label), "group": s.group, "bits": s.bits, "minimum": s.minimum,
            "maximum": s.max_value, "defaultValue": s.default, "kind": s.kind,
            "options": [{"value": v, "label": tr(lbl)} for v, lbl in s.options],
            "hint": tr(s.hint), "value": val, "appliedValue": app, "readback": rb,
            "dirty": self.is_dirty(s.opcode), "mismatch": rb >= 0 and app >= 0 and rb != app,
            "detail": s.describe(val), "readbackDetail": s.describe(rb) if rb >= 0 else "",
        }.get(f)

    def _emit_row(self, opcode: int) -> None:
        for row, s in enumerate(self._specs):
            if s.opcode == opcode:
                idx = self.index(row, 0)
                self.dataChanged.emit(idx, idx, [])
        self.changed.emit()

    # ---- state ---------------------------------------------------------
    def value(self, opcode: int) -> int:
        return self._value[opcode]

    def set_readback(self, values: dict[int, int]) -> None:
        """Update readback values (from a StatusResponse or the SoftwareFPGA)."""
        for op, v in values.items():
            first = op not in self._readback
            if self._readback.get(op) != v:
                self._readback[op] = int(v)
                # first readback of an untouched register: adopt the device value
                if first and op not in self._applied and self._value[op] == BY_OPCODE[op].default:
                    self._value[op] = int(v)
                self._emit_row(op)

    def readback_from_status(self, status: object) -> None:
        self.set_readback({s.opcode: int(getattr(status, s.readback))
                           for s in self._specs if s.readback and hasattr(status, s.readback)})

    def readback_from_software(self, fpga: object) -> None:
        self.set_readback({s.opcode: int(getattr(fpga, s.sw_attr))
                           for s in self._specs if s.sw_attr and hasattr(fpga, s.sw_attr)})

    def clear_session_state(self) -> None:
        """Forget applied/readback values (new connection = unknown device state)."""
        self.beginResetModel()
        self._applied.clear()
        self._readback.clear()
        self.endResetModel()
        self.changed.emit()

    def mark_applied(self, opcode: int, value: int) -> None:
        self._applied[opcode] = value
        self._emit_row(opcode)

    # ---- QML API -------------------------------------------------------
    @pyqtProperty(int, notify=changed)
    def rev(self) -> int:
        """Bumps on every change; QML bindings on ``get()`` depend on it."""
        return self._rev

    @pyqtProperty(int, notify=changed)
    def dirtyCount(self) -> int:
        return sum(1 for s in self._specs if self.is_dirty(s.opcode))

    @pyqtProperty("QVariantList", constant=True)
    def groups(self) -> list:
        seen: list[str] = []
        for s in self._specs:
            if s.group not in seen:
                seen.append(s.group)
        return seen

    @pyqtSlot(str, result=str)
    def groupTitle(self, group: str) -> str:
        return tr(group)

    def retranslate(self) -> None:
        """Language changed: every row's display strings are stale."""
        self.dataChanged.emit(self.index(0, 0), self.index(len(self._specs) - 1, 0), [])
        self.changed.emit()

    @pyqtSlot(int, result="QVariantMap")
    def get(self, opcode: int) -> dict:
        s = BY_OPCODE.get(opcode)
        return {} if s is None else {f: self._field(s, f) for f in self._FIELDS}

    @pyqtSlot(int, int)
    def setValue(self, opcode: int, value: int) -> None:
        s = BY_OPCODE.get(opcode)
        if s is None:
            return
        v = s.clamp(value)
        if v != self._value[opcode]:
            self._value[opcode] = v
            self._emit_row(opcode)

    @pyqtSlot(int, result=bool)
    def apply(self, opcode: int) -> bool:
        s = BY_OPCODE.get(opcode)
        if s is None:
            return False
        v = self._value[opcode]
        if not self._sender(opcode, v):
            return False
        self.mark_applied(opcode, v)
        self.applied.emit(opcode, v)
        return True

    @pyqtSlot(int, int, result=bool)
    def setAndApply(self, opcode: int, value: int) -> bool:
        self.setValue(opcode, value)
        return self.apply(opcode)

    @pyqtSlot(result=int)
    def applyDirty(self) -> int:
        n = 0
        for s in self._specs:
            if self.is_dirty(s.opcode):
                if not self.apply(s.opcode):
                    break
                n += 1
        return n

    @pyqtSlot(result=int)
    def applyAll(self) -> int:
        n = 0
        for s in self._specs:
            if not self.apply(s.opcode):
                break
            n += 1
        return n

    @pyqtSlot()
    def revertToDefaults(self) -> None:
        for s in self._specs:
            self._value[s.opcode] = s.default
        self.dataChanged.emit(self.index(0, 0), self.index(len(self._specs) - 1, 0), [])
        self.changed.emit()

    @pyqtSlot()
    def revertToApplied(self) -> None:
        """Pending values back to the best-known device values."""
        for s in self._specs:
            self._value[s.opcode] = self.baseline(s.opcode)
        self.dataChanged.emit(self.index(0, 0), self.index(len(self._specs) - 1, 0), [])
        self.changed.emit()

    # ---- presets ---------------------------------------------------------
    def preset_dict(self) -> dict:
        return {"format": PRESET_FORMAT,
                "registers": {s.name: self._value[s.opcode] for s in self._specs}}

    def load_preset_dict(self, data: dict) -> list[str]:
        """Load register values from a preset; returns warnings (unknown keys, clamps)."""
        if data.get("format") != PRESET_FORMAT:
            msg = tr(_BAD_PRESET).format(data.get("format"))
            raise ValueError(msg)
        regs = data.get("registers", {})
        by_name = {s.name: s for s in self._specs}
        warnings: list[str] = []
        for name, raw in regs.items():
            s = by_name.get(name)
            if s is None:
                warnings.append(tr(_UNKNOWN).format(name))
                continue
            v = s.clamp(int(raw))
            if v != int(raw):
                warnings.append(tr(_CLAMPED).format(name, v))
            self._value[s.opcode] = v
        self.dataChanged.emit(self.index(0, 0), self.index(len(self._specs) - 1, 0), [])
        self.changed.emit()
        return warnings

    @pyqtSlot(str, result=str)
    def savePreset(self, path: str) -> str:
        """Write a JSON preset; returns an error message or ''."""
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.preset_dict(), fh, indent=2)
        except OSError as exc:
            return str(exc)
        log.info("Register preset saved: %s", path)
        return ""

    @pyqtSlot(str, result=str)
    def loadPreset(self, path: str) -> str:
        """Read a JSON preset into the pending values; returns an error/warning message."""
        try:
            with open(path, encoding="utf-8") as fh:
                warnings = self.load_preset_dict(json.load(fh))
        except (OSError, ValueError, TypeError) as exc:
            return tr(_NOT_LOADED).format(exc)
        log.info("Register preset loaded: %s", path)
        return "; ".join(warnings)
