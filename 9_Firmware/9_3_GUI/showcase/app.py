"""Application entry point: Qt Quick engine, GPU backend selection, CLI."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtGui import QGuiApplication, QSurfaceFormat
from PyQt6.QtQml import QQmlApplicationEngine
from PyQt6.QtQuick import QQuickWindow, QSGRendererInterface

from .backend import LiveImageProvider, ShowcaseBackend
from .sources import FrameHub
from .theme import build_theme

log = logging.getLogger("showcase")

QML_DIR = Path(__file__).resolve().parent / "qml"
SCENE_COUNT = 8

_GRAPHICS_APIS = {
    "opengl": QSGRendererInterface.GraphicsApi.OpenGL,
    "vulkan": QSGRendererInterface.GraphicsApi.Vulkan,
    "d3d11": QSGRendererInterface.GraphicsApi.Direct3D11,
    "metal": QSGRendererInterface.GraphicsApi.Metal,
    "software": QSGRendererInterface.GraphicsApi.Software,
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="GUI_Showcase",
        description="AERIS-10 visualization showcase (Qt Quick, GPU-rendered)")
    p.add_argument("--source", choices=[s.lower() for s in FrameHub.SOURCES], default="demo",
                   help="initial frame source (switch live with M / D / R)")
    p.add_argument("--replay", type=Path, default=None,
                   help="replay path: co-sim dir, raw IQ .npy or HDF5 .h5 "
                        "(default: 9_2_FPGA/tb/cosim/real_data/hex)")
    p.add_argument("--fullscreen", action="store_true", help="start full screen")
    p.add_argument("--tour", type=float, default=0.0, metavar="SECONDS",
                   help="auto-advance scenes every SECONDS (toggle with Space)")
    p.add_argument("--scene", type=int, default=1, metavar="N", help="initial scene 1-8")
    p.add_argument("--no-intro", action="store_true", help="skip the boot animation")
    p.add_argument("--api", choices=["auto", *_GRAPHICS_APIS], default="auto",
                   help="scene-graph backend (auto = D3D11 on Windows, OpenGL/Vulkan on Linux)")
    p.add_argument("--msaa", type=int, default=4, help="MSAA samples for vector edges (0 = off)")
    p.add_argument("--stills", type=Path, default=None, metavar="DIR",
                   help="render each scene to DIR/scene_N.png (for slide decks) and exit")
    return p.parse_args(argv)


def _configure_graphics(args: argparse.Namespace) -> None:
    if args.api != "auto":
        QQuickWindow.setGraphicsApi(_GRAPHICS_APIS[args.api])
    fmt = QSurfaceFormat.defaultFormat()
    if args.msaa > 0 and args.api != "software":
        fmt.setSamples(args.msaa)
    fmt.setSwapInterval(1)  # vsync: smooth sweep animation, no tearing
    QSurfaceFormat.setDefaultFormat(fmt)


def _schedule_stills(engine: QQmlApplicationEngine, out_dir: Path, app: QGuiApplication) -> None:
    """Visit every scene, let data accumulate, grab the window, then quit."""
    out_dir.mkdir(parents=True, exist_ok=True)
    win = engine.rootObjects()[0]
    state = {"scene": 0}

    def shoot() -> None:
        idx = state["scene"]
        img = win.grabWindow()
        path = out_dir / f"scene_{idx + 1}.png"
        img.save(str(path))
        log.info("Saved %s", path)
        state["scene"] += 1
        if state["scene"] >= SCENE_COUNT:
            app.quit()
            return
        win.setProperty("sceneIndex", state["scene"])
        QTimer.singleShot(1800, shoot)

    win.setProperty("sceneIndex", 0)
    QTimer.singleShot(5000, shoot)  # warm-up: waterfall, AGC history, PPI persistence


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
                        datefmt="%H:%M:%S",
                        force=True)  # v7.models logs at import, which pre-configures the root
    _configure_graphics(args)

    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName("AERIS-10 Showcase")
    app.setOrganizationName("AERIS-10")

    provider = LiveImageProvider()
    backend = ShowcaseBackend(provider, replay_path=args.replay,
                              initial_source=args.source.upper())

    engine = QQmlApplicationEngine()
    engine.addImageProvider("live", provider)
    ctx = engine.rootContext()
    ctx.setContextProperty("theme", build_theme())
    ctx.setContextProperty("radar", backend)
    ctx.setContextProperty("tourSeconds", float(args.tour))
    ctx.setContextProperty("startFullscreen", bool(args.fullscreen))
    ctx.setContextProperty("skipIntro", bool(args.no_intro or args.stills))
    engine.load(QUrl.fromLocalFile(str(QML_DIR / "Main.qml")))
    if not engine.rootObjects():
        log.error("Failed to load QML scene")
        return 1

    root = engine.rootObjects()[0]
    root.setProperty("sceneIndex", max(0, min(SCENE_COUNT - 1, args.scene - 1)))
    root.sceneGraphInitialized.connect(
        lambda: log.info("Scene graph backend: %s", root.rendererInterface().graphicsApi().name))

    backend.start()
    app.aboutToQuit.connect(backend.shutdown)
    if args.stills is not None:
        _schedule_stills(engine, args.stills, app)
    return app.exec()
