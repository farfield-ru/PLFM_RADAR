"""Planar array-factor model of the AERIS-10 antenna.

Same geometry, taper and element factor as
``5_Simulations/array_pattern_Kaiser25dB_like.py``: 16 x 32 elements at
10.5 GHz, uniform weights along y and a Kaiser (beta = 1.65) taper along z.
That script runs its plots when imported, so the maths is restated here in
vectorised form.  The console adds a steering angle ``theta0`` and an
adjustable Kaiser ``beta`` so the operator can explore steering and taper.

One difference: the script normalises the theta/phi heatmap row by row,
while this module normalises the whole grid to its single peak.
"""

from __future__ import annotations

import functools

import numpy as np

C0 = 299_792_458.0
F0 = 10.5e9
K0 = 2.0 * np.pi / (C0 / F0)
M_ELEMS = 16
N_ELEMS = 32
DY = 14.275831333333334e-3
DZ = 16.915e-3
KAISER_BETA = 1.65

_Y_POS = (np.arange(M_ELEMS) - (M_ELEMS - 1) / 2.0) * DY
_Z_POS = (np.arange(N_ELEMS) - (N_ELEMS - 1) / 2.0) * DZ
_WY = np.ones(M_ELEMS)


@functools.lru_cache(maxsize=32)
def taper_z(beta: float = KAISER_BETA) -> np.ndarray:
    """Normalised Kaiser weights along z (read-only cached array)."""
    w = np.kaiser(N_ELEMS, beta)
    w = w / w.max()
    w.flags.writeable = False
    return w


def pattern(theta_rad: np.ndarray, phi_rad: np.ndarray,
            theta0_rad: float = 0.0, phi0_rad: float = 0.0,
            beta: float = KAISER_BETA) -> np.ndarray:
    """Return |AF * EF| (linear, un-normalised) for matching theta/phi arrays."""
    ky = K0 * np.sin(theta_rad) * np.sin(phi_rad)
    kz = K0 * np.sin(theta_rad) * np.cos(phi_rad)
    ky0 = K0 * np.sin(theta0_rad) * np.sin(phi0_rad)
    kz0 = K0 * np.sin(theta0_rad) * np.cos(phi0_rad)
    flat_ky = (ky - ky0).ravel()
    flat_kz = (kz - kz0).ravel()
    ay = (_WY[:, None] * np.exp(1j * _Y_POS[:, None] * flat_ky[None, :])).sum(axis=0)
    wz = taper_z(round(float(beta), 3))
    az = (wz[:, None] * np.exp(1j * _Z_POS[:, None] * flat_kz[None, :])).sum(axis=0)
    ef = np.abs(np.cos(theta_rad)).ravel()
    return (np.abs(ay * az) * ef).reshape(np.shape(theta_rad))


def cut_db(phi_deg: float, theta0_deg: float = 0.0, n_pts: int = 361,
           beta: float = KAISER_BETA) -> tuple[np.ndarray, np.ndarray]:
    """Principal-plane cut from -90 to +90 deg.  Returns ``(theta_deg, gain_db)``."""
    th_deg = np.linspace(-90.0, 90.0, n_pts)
    th = np.deg2rad(th_deg)
    ph = np.full_like(th, np.deg2rad(phi_deg))
    pat = pattern(th, ph, np.deg2rad(theta0_deg), beta=beta)
    pat = pat / max(pat.max(), 1e-30)
    return th_deg, 20.0 * np.log10(pat + 1e-15)


def hpbw_deg(theta_deg: np.ndarray, gain_db: np.ndarray) -> float:
    """-3 dB beamwidth of the main lobe (contiguous region around the peak)."""
    p = int(np.argmax(gain_db))
    thresh = gain_db[p] - 3.0
    lo = p
    while lo > 0 and gain_db[lo - 1] >= thresh:
        lo -= 1
    hi = p
    while hi < len(gain_db) - 1 and gain_db[hi + 1] >= thresh:
        hi += 1
    return float(theta_deg[hi] - theta_deg[lo])


def peak_sidelobe_db(gain_db: np.ndarray) -> float:
    """Highest local maximum outside the main lobe (dB relative to peak)."""
    p = int(np.argmax(gain_db))
    lo = p
    while lo > 0 and gain_db[lo - 1] < gain_db[lo]:
        lo -= 1
    hi = p
    while hi < len(gain_db) - 1 and gain_db[hi + 1] < gain_db[hi]:
        hi += 1
    side = np.concatenate([gain_db[:lo], gain_db[hi + 1:]])
    return float(side.max()) if side.size else float("-inf")


def heatmap_db(theta0_deg: float = 0.0, n: int = 96, beta: float = KAISER_BETA) -> np.ndarray:
    """Gain (dB, peak-normalised) over theta 0..90 (columns) x phi -90..90 (rows)."""
    th_deg = np.linspace(0.0, 90.0, n)
    ph_deg = np.linspace(-90.0, 90.0, n)
    th, ph = np.meshgrid(np.deg2rad(th_deg), np.deg2rad(ph_deg), indexing="xy")
    pat = pattern(th, ph, np.deg2rad(abs(theta0_deg)), beta=beta)
    pat = pat / max(pat.max(), 1e-30)
    return 20.0 * np.log10(pat + 1e-15)
