"""PPI (plan position indicator) raster with phosphor persistence.

The radar video is kept in a polar buffer (azimuth x range).  Each update the
beam's azimuth is supplied by the caller and the azimuth columns it swept since
the previous update (plus its beamwidth) are repainted with the latest range
profile.  Every column fades with the time since it was last painted, and the
buffer is resampled to a square cartesian RGBA image through a precomputed
index map.

The USB stream carries no antenna azimuth, so the console supplies it: either
the fixed boresight (site heading) or an assumed mechanical rotation rate.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .colormaps import PHOSPHOR, apply_lut


@dataclass
class PPIReturn:
    """One point target painted into the video (used for simulated tracks only)."""

    range_m: float
    azimuth_deg: float
    snr_db: float


def _ang_diff(a: np.ndarray | float, b: float) -> np.ndarray | float:
    """Signed smallest difference a - b in degrees, in [-180, 180)."""
    return (np.asarray(a) - b + 180.0) % 360.0 - 180.0


class PPIRenderer:
    """Generate RGBA frames of a PPI scope from range profiles and beam azimuths."""

    def __init__(self, size: int = 512, n_az: int = 720, n_r: int = 256,
                 max_range_m: float = 1536.0, beamwidth_deg: float = 3.0) -> None:
        self.size = size
        self.n_az = n_az
        self.n_r = n_r
        self.max_range_m = max_range_m
        self.beamwidth_deg = beamwidth_deg
        self._video = np.zeros((n_az, n_r), dtype=np.float32)
        self._stamp = np.full(n_az, -np.inf)
        self._last_az: float | None = None
        self.zoom = 1.0
        self._build_index(1.0)
        self._az_centers = (np.arange(n_az) + 0.5) * 360.0 / n_az
        self._r_axis = np.arange(n_r, dtype=np.float64)

    def _build_index(self, zoom: float) -> None:
        """Cartesian -> polar index map; *zoom* > 1 shows the inner 1/zoom of the range."""
        size = self.size
        c = (size - 1) / 2.0
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
        dx = xx - c
        dy = c - yy
        r_pix = np.hypot(dx, dy) / (size / 2.0)
        az = np.degrees(np.arctan2(dx, dy)) % 360.0
        self._mask = r_pix <= 1.0
        self._az_idx = (az / 360.0 * self.n_az).astype(np.int32) % self.n_az
        self._r_idx = np.clip((r_pix / zoom * self.n_r).astype(np.int32), 0, self.n_r - 1)

    def set_zoom(self, zoom: float) -> None:
        zoom = max(1.0, float(zoom))
        if zoom != self.zoom:
            self.zoom = zoom
            self._build_index(zoom)

    # ------------------------------------------------------------------
    def clear(self) -> None:
        self._video[:] = 0.0
        self._stamp[:] = -np.inf
        self._last_az = None

    def swept_columns(self, azimuth_deg: float) -> tuple[np.ndarray, np.ndarray]:
        """Columns to repaint and their beam weights for a move to *azimuth_deg*.

        The arc from the previous azimuth (clockwise, capped at 90 deg so a stall
        does not smear) gets weight 1; the beamwidth skirt around it a Gaussian.
        """
        az = azimuth_deg % 360.0
        prev = self._last_az if self._last_az is not None else az
        span = (az - prev) % 360.0
        if span > 90.0:      # backwards move or long stall: start a fresh arc
            span = 0.0
            prev = az
        self._last_az = az
        sigma = max(self.beamwidth_deg, 1e-3) / 2.355
        skirt = 2.0 * self.beamwidth_deg
        mid = (prev + span / 2.0) % 360.0
        half_col = 180.0 / self.n_az        # a column whose cell contains the arc is "on" it
        dist = np.abs(_ang_diff(self._az_centers, mid)) - span / 2.0 - half_col
        sel = dist <= skirt
        cols = np.nonzero(sel)[0]
        w = np.exp(-0.5 * (np.clip(dist[sel], 0.0, None) / sigma) ** 2)
        return cols, w

    def sweep(self, t: float, azimuth_deg: float, profile_norm: np.ndarray,
              returns: list[PPIReturn] | tuple = (), persistence_s: float = 3.0) -> None:
        """Paint the beam at *azimuth_deg* (time *t*, seconds) with *profile_norm* in [0, 1]."""
        cols, w = self.swept_columns(azimuth_deg)
        if cols.size == 0:
            return
        n = len(profile_norm)
        prof = (np.interp(np.linspace(0, n - 1, self.n_r), np.arange(n), profile_norm)
                if n else np.zeros(self.n_r))
        video = (w[:, None] * prof[None, :]).astype(np.float32)
        if returns:
            az_c = self._az_centers[cols]
            sigma_az = max(self.beamwidth_deg, 1e-3) / 2.355
            for ret in returns:
                if not 0.0 <= ret.range_m <= self.max_range_m:
                    continue
                w_az = np.exp(-0.5 * (_ang_diff(az_c, ret.azimuth_deg) / sigma_az) ** 2)
                if w_az.max() < 1e-3:
                    continue
                r_bin = ret.range_m / self.max_range_m * self.n_r
                w_r = np.exp(-0.5 * ((self._r_axis - r_bin) / 1.6) ** 2)
                amp = 0.55 + 0.45 * min(max(ret.snr_db, 0.0), 40.0) / 40.0
                video += (amp * w_az[:, None] * w_r[None, :]).astype(np.float32)
        # new paint never darkens a column below its decayed previous content
        # (the beam skirt re-crosses columns the full beam painted a moment ago)
        age = np.clip(t - self._stamp[cols], 0.0, None)
        keep = np.exp(-3.0 * age / max(persistence_s, 0.05)).astype(np.float32)
        old = self._video[cols] * keep[:, None]
        self._video[cols] = np.clip(np.maximum(video, old), 0.0, 1.0)
        self._stamp[cols] = t

    def render(self, t: float, persistence_s: float) -> np.ndarray:
        """``(size, size, 4)`` RGBA image of the video decayed to time *t*."""
        age = np.clip(t - self._stamp, 0.0, None)
        decay = np.exp(-3.0 * age / max(persistence_s, 0.05)).astype(np.float32)
        img = (self._video * decay[:, None])[self._az_idx, self._r_idx]
        img[~self._mask] = 0.0
        return apply_lut(img, PHOSPHOR)


def polar_to_unit_xy(range_m: float, azimuth_deg: float,
                     max_range_m: float) -> tuple[float, float]:
    """Map (range, azimuth) to scope coordinates in [0, 1] (north up, clockwise)."""
    r = range_m / max_range_m
    a = math.radians(azimuth_deg)
    return 0.5 + 0.5 * r * math.sin(a), 0.5 - 0.5 * r * math.cos(a)
