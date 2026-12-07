"""Qt item models for QML: targets/tracks and the application log."""

from __future__ import annotations

import contextlib
import logging
import time
from collections import deque
from typing import Any

from PyQt6.QtCore import (
    QT_TRANSLATE_NOOP, QAbstractListModel, QByteArray, QCoreApplication, QModelIndex, QObject, Qt,
    QTimer, pyqtProperty, pyqtSignal, pyqtSlot,
)

from .theme import velocity_color

TRAIL_LENGTH = 30              # same as v7/map_widget.py maxTrailLength
DETECTION_KEY_BASE = 1_000_000  # keys for untracked detections (track_id == -1)
CLASSES = ("aircraft", "drone", "bird", "unknown")
CLASS_LABELS = {
    "aircraft": QT_TRANSLATE_NOOP("TrackModel", "aircraft"),
    "drone": QT_TRANSLATE_NOOP("TrackModel", "drone"),
    "bird": QT_TRANSLATE_NOOP("TrackModel", "bird"),
    "unknown": QT_TRANSLATE_NOOP("TrackModel", "unknown"),
}


def class_label(cls: str) -> str:
    return QCoreApplication.translate("TrackModel", CLASS_LABELS.get(cls, cls))


def _role_table(fields: tuple[str, ...]) -> dict[int, bytes]:
    return {Qt.ItemDataRole.UserRole + i + 1: f.encode() for i, f in enumerate(fields)}


# ======================================================================
class TrackModel(QAbstractListModel):
    """Current targets with stable rows (so QML delegates animate between updates).

    Every ``update()`` is a full snapshot, as emitted by the v7 workers and the
    target simulator.  Rows are keyed by ``track_id``; untracked detections get
    a per-snapshot key.  Trails (geo + polar) persist per key for the coast time.
    """

    changed = pyqtSignal()
    selectionChanged = pyqtSignal()

    FIELDS = ("key", "label", "tracked", "range", "velocity", "azimuth", "elevation", "snr",
              "cls", "clsLabel", "color", "lat", "lon", "trail")

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._roles = _role_table(self.FIELDS)
        self._rows: list[dict[str, Any]] = []
        self._trails: dict[int, deque] = {}
        self._last_seen: dict[int, float] = {}
        self._selected = -1
        self.coast_s = 3.0
        self._prune = QTimer(self)
        self._prune.setInterval(500)
        self._prune.timeout.connect(self._prune_stale)
        self._prune.start()

    # ---- Qt model ----------------------------------------------------
    def rowCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._rows)

    def roleNames(self) -> dict[int, QByteArray]:
        return {k: QByteArray(v) for k, v in self._roles.items()}

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or role not in self._roles:
            return None
        return self._rows[index.row()].get(self._roles[role].decode())

    # ---- updates -------------------------------------------------------
    @staticmethod
    def _key(t: Any) -> int:
        return int(t.track_id) if t.track_id >= 0 else DETECTION_KEY_BASE + int(t.id)

    def _row(self, t: Any, key: int) -> dict[str, Any]:
        tracked = t.track_id >= 0
        trail = self._trails.setdefault(key, deque(maxlen=TRAIL_LENGTH))
        trail.append({"lat": t.latitude, "lon": t.longitude,
                      "r": round(float(t.range), 1), "az": round(float(t.azimuth), 2)})
        return {
            "key": key,
            "label": f"T{t.track_id:02d}" if tracked else f"D{int(t.id):02d}",
            "tracked": tracked,
            "range": round(float(t.range), 1), "velocity": round(float(t.velocity), 2),
            "azimuth": round(float(t.azimuth), 2), "elevation": round(float(t.elevation), 2),
            "snr": round(float(t.snr), 1), "cls": t.classification,
            "clsLabel": class_label(t.classification),
            "color": velocity_color(float(t.velocity)),
            "lat": float(t.latitude), "lon": float(t.longitude),
            "trail": list(trail) if tracked else [],
        }

    def update(self, targets: list) -> None:
        now = time.perf_counter()
        incoming: dict[int, Any] = {}
        for t in targets:
            incoming.setdefault(self._key(t), t)
        # untracked detections never carry over between snapshots
        for key in [k for k in self._trails if k >= DETECTION_KEY_BASE]:
            if key not in incoming:
                self._trails.pop(key, None)
        # remove vanished rows (back to front keeps indices valid)
        for i in range(len(self._rows) - 1, -1, -1):
            if self._rows[i]["key"] not in incoming:
                self.beginRemoveRows(QModelIndex(), i, i)
                del self._rows[i]
                self.endRemoveRows()
        existing = {r["key"]: i for i, r in enumerate(self._rows)}
        for key, t in incoming.items():
            self._last_seen[key] = now
            row = self._row(t, key)
            if key in existing:
                i = existing[key]
                self._rows[i] = row
                idx = self.index(i, 0)
                self.dataChanged.emit(idx, idx, [])
            else:
                n = len(self._rows)
                self.beginInsertRows(QModelIndex(), n, n)
                self._rows.append(row)
                self.endInsertRows()
        self._finish_update()

    def clear(self) -> None:
        if self._rows:
            self.beginResetModel()
            self._rows.clear()
            self.endResetModel()
        self._trails.clear()
        self._last_seen.clear()
        self._finish_update()

    def _prune_stale(self) -> None:
        now = time.perf_counter()
        stale = [i for i, r in enumerate(self._rows)
                 if now - self._last_seen.get(r["key"], now) > self.coast_s]
        if not stale:
            return
        for i in reversed(stale):
            key = self._rows[i]["key"]
            self.beginRemoveRows(QModelIndex(), i, i)
            del self._rows[i]
            self.endRemoveRows()
            self._trails.pop(key, None)
            self._last_seen.pop(key, None)
        self._finish_update()

    def _finish_update(self) -> None:
        keys = {r["key"] for r in self._rows}
        if self._selected not in keys and self._selected != -1:
            self._selected = -1
            self.selectionChanged.emit()
        self.changed.emit()
        self.selectionChanged.emit()

    # ---- QML API -------------------------------------------------------
    @pyqtProperty(int, notify=changed)
    def count(self) -> int:
        return len(self._rows)

    @pyqtProperty("QVariantList", notify=changed)
    def rows(self) -> list:
        return [{k: v for k, v in r.items() if k != "trail"} for r in self._rows]

    @pyqtProperty("QVariantList", notify=changed)
    def classCounts(self) -> list:
        counts = dict.fromkeys(CLASSES, 0)
        for r in self._rows:
            counts[r["cls"]] = counts.get(r["cls"], 0) + 1
        return [{"name": n, "label": class_label(n), "count": c} for n, c in counts.items()]

    @pyqtProperty(int, notify=selectionChanged)
    def selectedKey(self) -> int:
        return self._selected

    @pyqtProperty("QVariantMap", notify=selectionChanged)
    def selected(self) -> dict:
        for r in self._rows:
            if r["key"] == self._selected:
                return {k: v for k, v in r.items() if k != "trail"}
        return {}

    @pyqtSlot(int)
    def select(self, key: int) -> None:
        if key != self._selected:
            self._selected = key
            self.selectionChanged.emit()

    @pyqtSlot(int)
    def selectRelative(self, step: int) -> None:
        """Cycle the selection through targets ordered by range (keyboard navigation)."""
        if not self._rows:
            return
        ordered = sorted(self._rows, key=lambda r: r["range"])
        keys = [r["key"] for r in ordered]
        i = keys.index(self._selected) if self._selected in keys else -1
        self.select(keys[(i + step) % len(keys)])


# ======================================================================
class LogModel(QAbstractListModel):
    """Application log (all Python ``logging`` records) with level/text filtering."""

    countsChanged = pyqtSignal()
    filterChanged = pyqtSignal()
    lineAdded = pyqtSignal(str, str)   # level name, message (for toasts)

    FIELDS = ("time", "level", "levelNo", "source", "message")
    MAX_RECORDS = 5000

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._roles = _role_table(self.FIELDS)
        self._all: deque[dict[str, Any]] = deque(maxlen=self.MAX_RECORDS)
        self._view: list[dict[str, Any]] = []
        self._min_level = logging.INFO
        self._text = ""
        self._errors = 0
        self._warnings = 0
        self._handler = _QtLogHandler(self)

    @property
    def handler(self) -> logging.Handler:
        return self._handler

    def rowCount(self, parent=None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._view)

    def roleNames(self) -> dict[int, QByteArray]:
        return {k: QByteArray(v) for k, v in self._roles.items()}

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid() or role not in self._roles:
            return None
        return self._view[index.row()].get(self._roles[role].decode())

    def _passes(self, rec: dict[str, Any]) -> bool:
        if rec["levelNo"] < self._min_level:
            return False
        t = self._text
        return not t or t in rec["message"].lower() or t in rec["source"].lower()

    @pyqtSlot(str, int, str, str)
    def append(self, stamp: str, level_no: int, source: str, message: str) -> None:
        rec = {"time": stamp, "level": logging.getLevelName(level_no), "levelNo": level_no,
               "source": source, "message": message}
        self._all.append(rec)
        if level_no >= logging.ERROR:
            self._errors += 1
        elif level_no >= logging.WARNING:
            self._warnings += 1
        if self._passes(rec):
            if len(self._view) >= self.MAX_RECORDS:
                self.beginRemoveRows(QModelIndex(), 0, 0)
                self._view.pop(0)
                self.endRemoveRows()
            n = len(self._view)
            self.beginInsertRows(QModelIndex(), n, n)
            self._view.append(rec)
            self.endInsertRows()
        self.countsChanged.emit()
        self.lineAdded.emit(rec["level"], message)

    def _refilter(self) -> None:
        self.beginResetModel()
        self._view = [r for r in self._all if self._passes(r)]
        self.endResetModel()
        self.filterChanged.emit()

    def _get_min_level(self) -> int:
        return self._min_level

    def _set_min_level(self, level: int) -> None:
        if level != self._min_level:
            self._min_level = level
            self._refilter()

    minLevel = pyqtProperty(int, _get_min_level, _set_min_level, notify=filterChanged)

    def _get_text(self) -> str:
        return self._text

    def _set_text(self, text: str) -> None:
        text = text.strip().lower()
        if text != self._text:
            self._text = text
            self._refilter()

    textFilter = pyqtProperty(str, _get_text, _set_text, notify=filterChanged)

    @pyqtProperty(int, notify=countsChanged)
    def errorCount(self) -> int:
        return self._errors

    @pyqtProperty(int, notify=countsChanged)
    def warningCount(self) -> int:
        return self._warnings

    @pyqtProperty(int, notify=countsChanged)
    def total(self) -> int:
        return len(self._all)

    @pyqtSlot()
    def clear(self) -> None:
        self.beginResetModel()
        self._all.clear()
        self._view.clear()
        self.endResetModel()
        self._errors = self._warnings = 0
        self.countsChanged.emit()

    @pyqtSlot()
    def acknowledge(self) -> None:
        """Reset the alarm counters shown in the status bar (records are kept)."""
        self._errors = self._warnings = 0
        self.countsChanged.emit()

    def text_lines(self) -> list[str]:
        return [f"{r['time']} {r['level']:<8} {r['source']}: {r['message']}" for r in self._all]

    @pyqtSlot(str, result=str)
    def saveTo(self, path: str) -> str:
        try:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write("\n".join(self.text_lines()) + "\n")
        except OSError as exc:
            return str(exc)
        return ""


class _LogBridge(QObject):
    record = pyqtSignal(str, int, str, str)


class _QtLogHandler(logging.Handler):
    """Thread-safe: records from worker threads are queued to the GUI thread."""

    def __init__(self, model: LogModel) -> None:
        super().__init__(logging.INFO)
        self._bridge = _LogBridge()
        self._bridge.record.connect(model.append)

    def emit(self, record: logging.LogRecord) -> None:
        stamp = time.strftime("%H:%M:%S", time.localtime(record.created))
        stamp += f".{int(record.msecs):03d}"
        with contextlib.suppress(RuntimeError):   # bridge deleted during shutdown
            self._bridge.record.emit(stamp, record.levelno, record.name, record.getMessage())
