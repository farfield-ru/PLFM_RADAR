"""Classic rotating-sweep PPI (plan position indicator) raster generator.

The radar video is kept in a polar buffer (azimuth x range).  Each update the
columns crossed by the beam since the previous update are repainted, then the
whole buffer is faded by its age behind the beam (phosphor persistence) and
resampled to a square cartesian RGBA image through a precomputed index map.

Video content
-------------
* Target returns come from the existing ``v7.workers.TargetSimulator`` tracks.
* Near-range clutter is a fixed random "terrain" field whose range structure
  is modulated by the live range profile of the active frame source.
* Receiver speckle is random noise.

The frame sources carry no azimuth information, so the clutter/speckle
texture is presentation dressing.  The target positions are real simulator
output.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .colormaps import PHOSPHOR, apply_lut


@dataclass
class PPIReturn:
    """One point target painted into the scope."""

    range_m: float
    azimuth_deg: float
    snr_db: float


class PPIRenderer:
    """Generate RGBA frames of a rotating-sweep PPI scope."""

    def __init__(self, size: int = 512, n_az: int = 720, n_r: int = 256,
                 period_s: float = 4.0, persistence_s: float = 3.2,
                 max_range_m: float = 1536.0, beamwidth_deg: float = 2.4,
                 seed: int = 7) -> None:
        self.size = size
        self.n_az = n_az
        self.n_r = n_r
        self.period_s = period_s
        self.persistence_s = persistence_s
        self.max_range_m = max_range_m
        self.beamwidth_deg = beamwidth_deg
        self._rng = np.random.default_rng(seed)
        self._video = np.zeros((n_az, n_r), dtype=np.float32)
        self._last_angle: float | None = None

        # Cartesian -> polar index map (north up, clockwise azimuth)
        c = (size - 1) / 2.0
        yy, xx = np.mgrid[0:size, 0:size].astype(np.float64)
        dx = xx - c
        dy = c - yy
        r = np.hypot(dx, dy) / (size / 2.0)
        az = np.degrees(np.arctan2(dx, dy)) % 360.0
        self._mask = r <= 1.0
        self._az_idx = (az / 360.0 * n_az).astype(np.int32) % n_az
        self._r_idx = np.clip((r * n_r).astype(np.int32), 0, n_r - 1)

        self._az_centers = (np.arange(n_az) + 0.5) * 360.0 / n_az
        self._r_axis = np.arange(n_r, dtype=np.float64)

        # Static clutter field: lumpy, strongest at short range, a few "ridges"
        coarse = self._rng.random((n_az // 8, n_r // 8))
        field = np.kron(coarse, np.ones((8, 8)))
        kernel = np.ones(9) / 9.0
        field = np.apply_along_axis(lambda v: np.convolve(v, kernel, "same"), 0, field)
        field = np.apply_along_axis(lambda v: np.convolve(v, kernel, "same"), 1, field)
        falloff = np.exp(-self._r_axis / (0.22 * n_r))
        self._clutter = (np.clip(field - 0.45, 0, None) * 2.2 * falloff[None, :]).astype(
            np.float32)

    # ------------------------------------------------------------------
    def sweep_angle(self, t: float) -> float:
        """Beam azimuth (degrees, 0 = north, clockwise) at monotonic time *t*."""
        return (t / self.period_s * 360.0) % 360.0

    def _swept_columns(self, angle: float) -> np.ndarray:
        """Azimuth columns crossed since the previous update (handles wrap)."""
        prev = self._last_angle
        self._last_angle = angle
        if prev is None:
            return np.array([], dtype=np.int64)
        span = (angle - prev) % 360.0
        if span > 90.0:  # paused / first frame after a stall -> don't smear
            span = 90.0
            prev = (angle - span) % 360.0
        start = int(prev / 360.0 * self.n_az)
        count = int(span / 360.0 * self.n_az) + 1
        return (start + np.arange(count)) % self.n_az

    def update(self, t: float, range_profile_norm: np.ndarray,
               returns: list[PPIReturn]) -> np.ndarray:
        """Advance the sweep to time *t* and return an ``(size, size, 4)`` RGBA image."""
        angle = self.sweep_angle(t)
        cols = self._swept_columns(angle)
        if cols.size:
            self._paint(cols, range_profile_norm, returns)

        age_deg = (angle - self._az_centers) % 360.0
        age_s = age_deg / 360.0 * self.period_s
        decay = np.exp(-3.0 * age_s / self.persistence_s).astype(np.float32)
        faded = self._video * decay[:, None]
        img = faded[self._az_idx, self._r_idx]
        img[~self._mask] = 0.0
        return apply_lut(img, PHOSPHOR)

    def _paint(self, cols: np.ndarray, profile: np.ndarray,
               returns: list[PPIReturn]) -> None:
        k = cols.size
        prof = np.interp(
            np.linspace(0, len(profile) - 1, self.n_r), np.arange(len(profile)), profile
        ) if len(profile) else np.zeros(self.n_r)
        video = self._clutter[cols] * (0.35 + 0.65 * prof[None, :]).astype(np.float32)
        video += (self._rng.random((k, self.n_r)) ** 8 * 0.35).astype(np.float32)

        az_c = self._az_centers[cols]
        sigma_az = self.beamwidth_deg / 2.355
        for ret in returns:
            if not 0.0 <= ret.range_m <= self.max_range_m:
                continue
            daz = (az_c - ret.azimuth_deg + 180.0) % 360.0 - 180.0
            w_az = np.exp(-0.5 * (daz / sigma_az) ** 2)
            if w_az.max() < 1e-3:
                continue
            r_bin = ret.range_m / self.max_range_m * self.n_r
            w_r = np.exp(-0.5 * ((self._r_axis - r_bin) / 1.6) ** 2)
            amp = 0.55 + 0.45 * min(max(ret.snr_db, 0.0), 40.0) / 40.0
            video += (amp * w_az[:, None] * w_r[None, :]).astype(np.float32)
        self._video[cols] = np.clip(video, 0.0, 1.0)


def polar_to_unit_xy(range_m: float, azimuth_deg: float,
                     max_range_m: float) -> tuple[float, float]:
    """Map (range, azimuth) to scope coordinates in [0, 1] (north up, clockwise)."""
    r = range_m / max_range_m
    a = math.radians(azimuth_deg)
    return 0.5 + 0.5 * r * math.sin(a), 0.5 - 0.5 * r * math.cos(a)
