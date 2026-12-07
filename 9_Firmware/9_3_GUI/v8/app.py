"""Application entry point: Qt Quick engine, GPU backend selection, CLI."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PyQt6.QtCore import QCoreApplication, QSettings, QStandardPaths, QTimer, QUrl
from PyQt6.QtGui import QGuiApplication, QSurfaceFormat
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow, QSGRendererInterface

from .controller import RadarConsole
from .i18n import LANGUAGES, Translations
from .display import LiveImageProvider
from .prefs import Prefs
from .session import MODES
from .theme import build_theme
from .tiles import TileImageProvider, TileStore

log = logging.getLogger("v8")

QML_DIR = Path(__file__).resolve().parent / "qml"
VIEW_COUNT = 10

_GRAPHICS_APIS = {
    "opengl": QSGRendererInterface.GraphicsApi.OpenGL,
    "vulkan": QSGRendererInterface.GraphicsApi.Vulkan,
    "d3d11": QSGRendererInterface.GraphicsApi.Direct3D11,
    "metal": QSGRendererInterface.GraphicsApi.Metal,
    "software": QSGRendererInterface.GraphicsApi.Software,
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="GUI_V8_Quick",
        description="AERIS-10 radar console (Qt Quick, GPU-rendered)")
    p.add_argument("--mode", type=str.upper, choices=MODES, default=None,
                   help="start this source immediately (default: wait for START)")
    p.add_argument("--replay", type=Path, default=None,
                   help="replay path: co-sim dir, raw IQ .npy or HDF5 .h5")
    p.add_argument("--view", type=int, default=0, metavar="N",
                   help=f"initial view 1-{VIEW_COUNT} (default: last used)")
    p.add_argument("--fullscreen", action="store_true", help="start full screen")
    p.add_argument("--api", choices=["auto", *_GRAPHICS_APIS], default="auto",
                   help="scene-graph backend (auto = D3D11 on Windows, OpenGL/Vulkan on Linux)")
    p.add_argument("--msaa", type=int, default=0,
                   help="MSAA samples (default 0: shapes use the anti-aliased curve renderer)")
    p.add_argument("--lang", choices=["auto", *LANGUAGES], default=None,
                   help="UI language (default: the saved choice, initially Russian)")
    p.add_argument("--reset-prefs", action="store_true", help="restore default preferences")
    p.add_argument("--settings", type=Path, default=None, metavar="INI",
                   help="use this INI file for preferences instead of the user profile")
    p.add_argument("--snapshots", type=Path, default=None, metavar="DIR",
                   help="render every view to DIR/view_N.png and exit (docs / CI)")
    return p.parse_args(argv)


def _configure_graphics(args: argparse.Namespace) -> None:
    if args.api != "auto":
        QQuickWindow.setGraphicsApi(_GRAPHICS_APIS[args.api])
    fmt = QSurfaceFormat.defaultFormat()
    if args.msaa > 0 and args.api != "software":
        fmt.setSamples(args.msaa)
    fmt.setSwapInterval(1)   # vsync: smooth sweep animation, no tearing
    QSurfaceFormat.setDefaultFormat(fmt)


def _schedule_snapshots(win, out_dir: Path, app: QGuiApplication) -> None:
    """Visit every view, let data accumulate, grab the window, then quit."""
    out_dir.mkdir(parents=True, exist_ok=True)
    state = {"view": 0}

    def shoot() -> None:
        idx = state["view"]
        path = out_dir / f"view_{idx + 1}.png"
        win.grabWindow().save(str(path))
        log.info("Saved %s", path)
        state["view"] += 1
        if state["view"] >= VIEW_COUNT:
            app.quit()
            return
        win.setProperty("viewIndex", state["view"])
        QTimer.singleShot(1500, shoot)

    win.setProperty("viewIndex", 0)
    QTimer.singleShot(5000, shoot)   # warm-up: waterfall, AGC history, PPI persistence


def _log_file() -> Path | None:
    """Windowed builds (pythonw, the packaged .exe) have no stderr: log to a file instead."""
    if sys.stderr is not None:
        return None
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    path = Path(base or Path.home()) / "console.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    # names first: QSettings and QStandardPaths locations derive from them
    QCoreApplication.setApplicationName("Radar Console")
    QCoreApplication.setOrganizationName("AERIS-10")
    log_file = _log_file()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                        datefmt="%H:%M:%S",
                        filename=log_file, filemode="w", encoding="utf-8",
                        force=True)   # v7.models logs at import, which pre-configures the root
    _configure_graphics(args)

    app = QGuiApplication(sys.argv[:1])
    app.setApplicationDisplayName("AERIS-10 Radar Console")

    settings = (QSettings(str(args.settings), QSettings.Format.IniFormat)
                if args.settings else QSettings())
    prefs = Prefs(settings)
    if args.reset_prefs:
        prefs.reset()
    if args.mode:
        prefs.set("mode", args.mode)
    if args.replay is not None:
        prefs.set("replayPath", str(args.replay.resolve()))
    if args.lang:
        prefs.set("language", args.lang)
    translations = Translations(app)
    log.info("UI language: %s", translations.apply(str(prefs.get("language"))))

    provider = LiveImageProvider()
    tile_store = TileStore()
    console = RadarConsole(prefs, provider, tile_store, translations)

    engine = QQmlApplicationEngine()
    engine.addImageProvider("live", provider)
    engine.addImageProvider("tiles", TileImageProvider(tile_store))
    ctx = engine.rootContext()
    for name, obj in (("theme", build_theme()), ("radar", console), ("prefs", prefs.qml_map),
                      ("video", console.display), ("registers", console.registers),
                      ("tracks", console.tracks), ("agc", console.agc),
                      ("beam", console.beam), ("logModel", console.log_model),
                      ("mount", console.mount),
                      ("tileStore", tile_store)):
        ctx.setContextProperty(name, obj)
    ctx.setContextProperty("startFullscreen", bool(args.fullscreen))
    console.set_retranslate(engine.retranslate)
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    if not engine.rootObjects():
        log.error("Failed to load QML")
        return 1

    win = engine.rootObjects()[0]
    if args.view:
        win.setProperty("viewIndex", max(0, min(VIEW_COUNT - 1, args.view - 1)))
    win.sceneGraphInitialized.connect(
        lambda w=win: log.info("Scene graph backend: %s", w.rendererInterface().graphicsApi().name))
    app.aboutToQuit.connect(console.shutdown)
    app.aboutToQuit.connect(tile_store.shutdown)

    if args.mode or args.snapshots or prefs.get("autoStart"):
        QTimer.singleShot(0, console.start)
    if args.snapshots is not None:
        _schedule_snapshots(win, args.snapshots, app)
    code = app.exec()
    console.set_retranslate(None)   # drop the bound method's reference to the engine
    del win
    del engine   # destroy the QML scene before the backend objects it binds to
    return code
