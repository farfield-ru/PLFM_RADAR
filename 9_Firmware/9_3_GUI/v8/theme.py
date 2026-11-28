"""Sci-fi / industrial palette shared by Python and QML (exposed as ``theme``)."""

from __future__ import annotations

PALETTE: dict[str, str] = {
    "bg": "#05080b",
    "bgPanel": "#0a1116",
    "bgPanelHi": "#0f1a21",
    "grid": "#12303a",
    "gridHi": "#1d5566",
    "line": "#1f6f82",
    "text": "#b8d8e0",
    "textDim": "#5f8590",
    "textBright": "#e8fbff",
    "cyan": "#38e8ff",
    "cyanDim": "#147a8c",
    "amber": "#ffb340",
    "amberDim": "#7a5214",
    "red": "#ff3b4e",
    "green": "#4dff9a",
    "greenDim": "#1f7a4a",
    "violet": "#a67bff",
    "steel": "#8aa1ab",
    "hazard": "#f2c21b",
}

# Target colouring, identical thresholds to v7/map_widget.py getTargetColor()
# (positive velocity = approaching).
_VELOCITY_COLORS: list[tuple[float, str]] = [
    (50.0, "#FF1744"),
    (10.0, "#FF5252"),
    (1.0, "#FF8A65"),
]
_RECEDING_COLORS: list[tuple[float, str]] = [
    (-50.0, "#1565C0"),
    (-10.0, "#2196F3"),
    (-1.0, "#64B5F6"),
]
STATIONARY_COLOR = "#9E9E9E"


def velocity_color(v: float) -> str:
    """Return the map-widget colour for a target velocity (m/s)."""
    for thresh, color in _VELOCITY_COLORS:
        if v > thresh:
            return color
    for thresh, color in _RECEDING_COLORS:
        if v < thresh:
            return color
    return STATIONARY_COLOR


def build_theme() -> dict[str, str]:
    """Palette plus the platform's fixed-width font family (portable Linux/Windows)."""
    from PyQt6.QtGui import QFontDatabase  # needs a QGuiApplication; imported lazily
    theme = dict(PALETTE)
    theme["mono"] = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).family()
    theme["sans"] = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont).family()
    return theme
