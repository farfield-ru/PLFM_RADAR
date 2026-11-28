"""Colour lookup tables and numpy -> QImage conversion for the console.

Kept free of matplotlib so the demo needs only PyQt6 + numpy.  Every LUT is
an ``(256, 4)`` uint8 RGBA table built by linear interpolation between a few
hand-picked stops tuned for the sci-fi/industrial palette in ``theme.py``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import numpy as np

if TYPE_CHECKING:
    from PyQt6.QtGui import QImage

LUT_SIZE = 256


def make_lut(stops: list[tuple[float, str, float]]) -> np.ndarray:
    """Build an RGBA LUT from ``(position, '#rrggbb', alpha)`` stops (positions 0..1)."""
    pos = np.array([s[0] for s in stops], dtype=np.float64)
    rgb = np.array(
        [[int(s[1][i:i + 2], 16) for i in (1, 3, 5)] for s in stops], dtype=np.float64
    )
    alpha = np.array([s[2] * 255.0 for s in stops], dtype=np.float64)
    x = np.linspace(0.0, 1.0, LUT_SIZE)
    lut = np.empty((LUT_SIZE, 4), dtype=np.uint8)
    for ch in range(3):
        lut[:, ch] = np.round(np.interp(x, pos, rgb[:, ch]))
    lut[:, 3] = np.round(np.interp(x, pos, alpha))
    return lut


# Range-Doppler / waterfall: black -> deep teal -> cyan -> amber -> white-hot
THERMAL = make_lut([
    (0.00, "#02070a", 1.0),
    (0.25, "#062f3c", 1.0),
    (0.50, "#0f8fa8", 1.0),
    (0.72, "#38e8ff", 1.0),
    (0.88, "#ffb340", 1.0),
    (1.00, "#fff6e0", 1.0),
])

# Classic P7-style phosphor for the PPI scope (alpha ramps so the grid shows through)
PHOSPHOR = make_lut([
    (0.00, "#001208", 0.0),
    (0.10, "#00331a", 0.55),
    (0.40, "#00a85a", 0.85),
    (0.75, "#4dff9a", 1.0),
    (1.00, "#e8fff0", 1.0),
])

# Antenna pattern heatmap (dB): navy -> violet -> magenta -> amber
SPECTRAL = make_lut([
    (0.00, "#03040c", 1.0),
    (0.35, "#1b1550", 1.0),
    (0.60, "#6a2a9a", 1.0),
    (0.80, "#e0457b", 1.0),
    (0.92, "#ffb340", 1.0),
    (1.00, "#fff6e0", 1.0),
])


# Classic radar-green intensity (opaque) and neutral grey for print/projector use
GREEN = make_lut([
    (0.00, "#010603", 1.0),
    (0.30, "#00331a", 1.0),
    (0.65, "#00a85a", 1.0),
    (0.88, "#4dff9a", 1.0),
    (1.00, "#e8fff0", 1.0),
])
GRAY = make_lut([(0.0, "#000000", 1.0), (1.0, "#ffffff", 1.0)])
# Black-body style: black -> crimson -> orange -> pale yellow
EMBER = make_lut([
    (0.00, "#050203", 1.0),
    (0.30, "#4a0a1a", 1.0),
    (0.60, "#c2361f", 1.0),
    (0.82, "#ffb340", 1.0),
    (1.00, "#fff6d0", 1.0),
])

# Selectable maps for the range-Doppler / waterfall views
LUTS: dict[str, np.ndarray] = {
    "thermal": THERMAL, "ember": EMBER, "green": GREEN, "gray": GRAY, "spectral": SPECTRAL,
}


def apply_lut(norm: np.ndarray, lut: np.ndarray) -> np.ndarray:
    """Map a float array in [0, 1] to an RGBA uint8 array via *lut*."""
    idx = np.clip(np.nan_to_num(norm) * (LUT_SIZE - 1), 0, LUT_SIZE - 1).astype(np.uint8)
    return lut[idx]


def rgba_to_qimage(rgba: np.ndarray) -> QImage:
    """Wrap an ``(h, w, 4)`` uint8 array as a QImage that owns its own pixel copy."""
    from PyQt6.QtGui import QImage  # local: keeps the LUT helpers importable without Qt
    rgba = np.ascontiguousarray(rgba, dtype=np.uint8)
    h, w = rgba.shape[:2]
    img = QImage(rgba.data, w, h, 4 * w, QImage.Format.Format_RGBA8888)
    return img.copy()  # detach from the numpy buffer


def normalize_db(values: np.ndarray, floor_pct: float = 20.0,
                 ceiling: float | None = None,
                 max_span_db: float | None = None) -> tuple[np.ndarray, float, float]:
    """Convert linear magnitudes to dB and scale to [0, 1].

    Returns ``(norm, lo_db, hi_db)``.  The floor is a percentile of the data so
    the noise floor maps to black regardless of absolute scaling; *ceiling*
    lets callers pass an EMA-smoothed peak to stop the colour scale flickering.
    *max_span_db* raises the floor so at most that many dB are displayed
    (useful for noise-free synthetic frames whose floor is 0 dB).
    """
    db = 20.0 * np.log10(np.abs(values).astype(np.float64) + 1.0)
    lo = float(np.percentile(db, floor_pct)) if db.size else 0.0
    hi = float(ceiling) if ceiling is not None else (float(db.max()) if db.size else 1.0)
    if max_span_db is not None:
        lo = max(lo, hi - max_span_db)
    span = max(hi - lo, 1e-6)
    return np.clip((db - lo) / span, 0.0, 1.0), lo, hi
