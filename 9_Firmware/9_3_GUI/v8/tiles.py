"""Slippy-map tiles for the QML map.

QML asks for ``image://tiles/<server>/<z>/<x>/<y>#<ready>``.  The provider is
synchronous and runs on the GUI thread: it returns the tile if it is in memory,
otherwise a transparent placeholder, and queues a fetch.  Fetches run on plain
Python threads (never on Qt's image-reader thread, which would deadlock against
the GIL), with an identifying User-Agent as the OpenStreetMap tile usage
policy requires, and are stored in an on-disk cache so the map keeps working
offline in areas that were viewed before.  When a tile arrives ``rev`` bumps
and only that tile's URL changes (``#0`` -> ``#1``), so only it reloads.
"""

from __future__ import annotations

import logging
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PyQt6.QtCore import QObject, QSize, QStandardPaths, pyqtProperty, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage
from PyQt6.QtQuick import QQuickImageProvider

log = logging.getLogger("v8.tiles")

USER_AGENT = "AERIS-10-RadarConsole/8.0 (+https://github.com/NawfalMotii79/PLFM_RADAR)"

# name -> (url template, max zoom, attribution)
SERVERS: dict[str, tuple[str, int, str]] = {
    "osm": ("https://tile.openstreetmap.org/{z}/{x}/{y}.png", 19,
            "© OpenStreetMap contributors"),
    "esri": (("https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/"
              "tile/{z}/{y}/{x}"), 18, "Imagery © Esri, Maxar, Earthstar Geographics"),
}

TILE_SIZE = 256
FAIL_RETRY_S = 60.0
CACHE_MAX_AGE_S = 30 * 24 * 3600
MEMORY_TILES = 1500            # PNG bytes kept in RAM (~20 KB each)


def default_cache_dir() -> Path:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    return Path(base or Path.home() / ".cache" / "aeris10") / "tiles"


def parse_tile_id(tile_id: str) -> tuple[str, int, int, int] | None:
    """``"osm/15/17000/11000#1"`` -> ``("osm", 15, 17000, 11000)``; None if malformed."""
    parts = tile_id.split("#")[0].split("?")[0].split("/")
    if len(parts) != 4 or parts[0] not in SERVERS:
        return None
    try:
        z, x, y = (int(p) for p in parts[1:])
    except ValueError:
        return None
    n = 1 << z
    if not (0 <= z <= SERVERS[parts[0]][1] and 0 <= x < n and 0 <= y < n):
        return None
    return parts[0], z, x, y


class TileFetcher:
    """Disk cache + HTTP fetch; thread-safe."""

    def __init__(self, cache_dir: Path | None = None, timeout_s: float = 8.0) -> None:
        self.cache_dir = cache_dir or default_cache_dir()
        self.timeout_s = timeout_s
        self._failed: dict[str, float] = {}
        self._lock = threading.Lock()
        self.online = True

    def cache_path(self, server: str, z: int, x: int, y: int) -> Path:
        return self.cache_dir / server / str(z) / str(x) / f"{y}.png"

    def fetch(self, server: str, z: int, x: int, y: int) -> bytes | None:
        path = self.cache_path(server, z, x, y)
        if path.is_file() and time.time() - path.stat().st_mtime < CACHE_MAX_AGE_S:
            return path.read_bytes()
        key = f"{server}/{z}/{x}/{y}"
        with self._lock:
            if time.perf_counter() - self._failed.get(key, -1e9) < FAIL_RETRY_S:
                return path.read_bytes() if path.is_file() else None
        url = SERVERS[server][0].format(z=z, x=x, y=y)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                data = resp.read()
        except (urllib.error.URLError, OSError, ValueError) as exc:
            with self._lock:
                self._failed[key] = time.perf_counter()
                if self.online:
                    log.warning("Map tiles unavailable (%s); using cache / offline grid", exc)
                self.online = False
            return path.read_bytes() if path.is_file() else None   # stale beats nothing
        self.online = True
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".part")
            tmp.write_bytes(data)
            tmp.replace(path)
        except OSError as exc:
            log.debug("Tile cache write failed: %s", exc)
        return data


def _blank() -> QImage:
    img = QImage(TILE_SIZE, TILE_SIZE, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    return img


class TileStore(QObject):
    """In-memory tile cache + background fetch queue (exposed to QML as ``tileStore``)."""

    changed = pyqtSignal()
    _arrived = pyqtSignal(str, bytes)   # worker thread -> GUI thread (queued)

    def __init__(self, fetcher: TileFetcher | None = None, workers: int = 4,
                 parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.fetcher = fetcher or TileFetcher()
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="tiles")
        self._mem: OrderedDict[str, bytes] = OrderedDict()
        self._pending: set[str] = set()
        self._missing: dict[str, float] = {}
        self._rev = 0
        self._arrived.connect(self._on_arrived)

    @staticmethod
    def key(server: str, z: int, x: int, y: int) -> str:
        return f"{server}/{z}/{x}/{y}"

    def image(self, tile: tuple[str, int, int, int]) -> QImage | None:
        """Decoded tile if in memory; otherwise queue a fetch and return None."""
        k = self.key(*tile)
        data = self._mem.get(k)
        if data is not None:
            self._mem.move_to_end(k)
            img = QImage()
            return img if img.loadFromData(data) else None
        self.request(tile)
        return None

    def request(self, tile: tuple[str, int, int, int]) -> None:
        k = self.key(*tile)
        if k in self._mem or k in self._pending:
            return
        if time.perf_counter() - self._missing.get(k, -1e9) < FAIL_RETRY_S:
            return
        self._pending.add(k)
        self._pool.submit(self._work, k, tile)

    def _work(self, k: str, tile: tuple[str, int, int, int]) -> None:
        data = self.fetcher.fetch(*tile)
        self._arrived.emit(k, data or b"")

    def _on_arrived(self, k: str, data: bytes) -> None:
        self._pending.discard(k)
        if not data:
            self._missing[k] = time.perf_counter()
        else:
            self._mem[k] = data
            while len(self._mem) > MEMORY_TILES:
                self._mem.popitem(last=False)
        self._rev += 1
        self.changed.emit()

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)

    # ---- QML ---------------------------------------------------------
    @pyqtProperty(int, notify=changed)
    def rev(self) -> int:
        return self._rev

    @pyqtProperty(bool, notify=changed)
    def online(self) -> bool:
        return self.fetcher.online

    @pyqtSlot(str, result=bool)
    def ready(self, tile_id: str) -> bool:
        tile = parse_tile_id(tile_id)
        if tile is None:
            return False
        if self.key(*tile) in self._mem:
            return True
        self.request(tile)
        return False


class TileImageProvider(QQuickImageProvider):
    """Synchronous provider (GUI thread): memory hit or transparent placeholder."""

    def __init__(self, store: TileStore) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.store = store

    def requestImage(self, tile_id: str, _requested_size: QSize):
        tile = parse_tile_id(tile_id)
        img = self.store.image(tile) if tile is not None else None
        if img is None:
            img = _blank()
        return img, img.size()
