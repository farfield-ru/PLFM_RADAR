"""Tests for the visualization showcase (GUI_Showcase.py / showcase package).

Pure-numpy pieces (antenna model, PPI raster, LUTs, colour coding) run
anywhere numpy is installed; backend/adapter tests need PyQt6 and are skipped
without it, as in test_v7.py.
"""

import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from showcase import antenna  # noqa: E402
from showcase.colormaps import THERMAL, apply_lut, make_lut, normalize_db  # noqa: E402
from showcase.ppi import PPIRenderer, PPIReturn, polar_to_unit_xy  # noqa: E402
from showcase.theme import velocity_color  # noqa: E402


def _pyqt6_available() -> bool:
    try:
        import PyQt6.QtCore  # noqa: F401
    except ImportError:
        return False
    return True


# =============================================================================
# Antenna model (mirrors 5_Simulations/array_pattern_Kaiser25dB_like.py)
# =============================================================================
class TestAntenna(unittest.TestCase):
    def test_boresight_peak_and_symmetry(self):
        th, db = antenna.cut_db(0.0)
        self.assertAlmostEqual(float(th[np.argmax(db)]), 0.0, places=6)
        self.assertAlmostEqual(float(db.max()), 0.0, places=6)
        np.testing.assert_allclose(db, db[::-1], atol=1e-6)

    def test_steering_moves_peak(self):
        for steer in (-30.0, -12.5, 20.0):
            th, db = antenna.cut_db(0.0, steer, n_pts=1801)
            self.assertAlmostEqual(float(th[np.argmax(db)]), steer, delta=0.3)

    def test_taper_lowers_sidelobes(self):
        # E-plane: 32 elements with Kaiser taper.  H-plane: 16 uniform elements (~-13.3 dB).
        _, db_e = antenna.cut_db(0.0, n_pts=1801)
        _, db_h = antenna.cut_db(90.0, n_pts=1801)
        psl_e = antenna.peak_sidelobe_db(db_e)
        psl_h = antenna.peak_sidelobe_db(db_h)
        self.assertLess(psl_e, psl_h)
        self.assertAlmostEqual(psl_h, -13.3, delta=0.6)

    def test_hpbw_scales_with_aperture(self):
        th, db_e = antenna.cut_db(0.0, n_pts=3601)
        _, db_h = antenna.cut_db(90.0, n_pts=3601)
        bw_e = antenna.hpbw_deg(th, db_e)
        bw_h = antenna.hpbw_deg(th, db_h)
        # 32 x 16.9 mm aperture is ~2.4x the 16 x 14.3 mm one -> narrower beam
        self.assertGreater(bw_e, 0.5)
        self.assertLess(bw_e, bw_h)
        self.assertLess(bw_h, 15.0)

    def test_hpbw_flat_pattern_is_full_span(self):
        th = np.linspace(-90, 90, 181)
        self.assertEqual(antenna.hpbw_deg(th, np.zeros_like(th)), 180.0)

    def test_heatmap_normalised(self):
        hm = antenna.heatmap_db(0.0, n=40)
        self.assertEqual(hm.shape, (40, 40))
        self.assertAlmostEqual(float(hm.max()), 0.0, places=6)
        self.assertTrue(np.all(np.isfinite(hm)))


# =============================================================================
# PPI raster
# =============================================================================
class TestPPI(unittest.TestCase):
    def test_polar_to_unit_xy_compass(self):
        np.testing.assert_allclose(polar_to_unit_xy(100, 0, 100), (0.5, 0.0), atol=1e-12)
        np.testing.assert_allclose(polar_to_unit_xy(100, 90, 100), (1.0, 0.5), atol=1e-12)
        np.testing.assert_allclose(polar_to_unit_xy(100, 180, 100), (0.5, 1.0), atol=1e-12)
        np.testing.assert_allclose(polar_to_unit_xy(0, 123, 100), (0.5, 0.5), atol=1e-12)

    def _renderer(self):
        return PPIRenderer(size=128, n_az=360, n_r=64, period_s=4.0, persistence_s=2.0,
                           max_range_m=1000.0)

    def test_target_painted_at_its_bearing(self):
        ppi = self._renderer()
        prof = np.zeros(64)
        target = PPIReturn(range_m=600.0, azimuth_deg=90.0, snr_db=40.0)
        ppi.update(0.0, prof, [target])
        img = None
        for k in range(1, 15):   # sweep from 0 deg past 90 deg (beam at 22.5 deg/0.25 s)
            img = ppi.update(k * 0.1, prof, [target])
        x, y = polar_to_unit_xy(600.0, 90.0, 1000.0)
        px, py = round(x * 127), round(y * 127)
        hit = int(img[py, px, 1])
        opposite = int(img[127 - py, 127 - px, 1])   # 270 deg, not swept yet
        self.assertGreater(hit, 120)
        self.assertLess(opposite, hit // 3)

    def test_outside_scope_is_transparent(self):
        ppi = self._renderer()
        for k in range(10):
            img = ppi.update(k * 0.2, np.ones(64), [])
        self.assertEqual(int(img[0, 0, 3]), 0)
        self.assertEqual(int(img[127, 127, 3]), 0)

    def test_persistence_decays_behind_beam(self):
        ppi = self._renderer()
        prof = np.zeros(64)
        target = PPIReturn(range_m=500.0, azimuth_deg=45.0, snr_db=40.0)
        x, y = polar_to_unit_xy(500.0, 45.0, 1000.0)
        px, py = round(x * 127), round(y * 127)
        ppi.update(0.0, prof, [target])
        for k in range(1, 7):
            img = ppi.update(k * 0.1, prof, [target])
        fresh = int(img[py, px, 1])
        for k in range(7, 30):   # beam moves on; target no longer re-painted
            img = ppi.update(k * 0.1, prof, [])
        self.assertLess(int(img[py, px, 1]), fresh)

    def test_stall_is_clamped_and_wraps(self):
        ppi = self._renderer()
        ppi.update(3.9, np.zeros(64), [])             # ~351 deg
        cols = ppi._swept_columns(ppi.sweep_angle(4.1))  # wraps through 0
        self.assertTrue(np.all((cols >= 0) & (cols < 360)))
        self.assertIn(0, cols)
        ppi._swept_columns(0.0)
        cols = ppi._swept_columns(200.0)              # 200 deg jump -> limited to 90
        self.assertLessEqual(cols.size, 91 + 1)

    def test_out_of_range_targets_ignored(self):
        ppi = self._renderer()
        ppi.update(0.0, np.zeros(64), [])
        for k in range(1, 41):
            img = ppi.update(k * 0.1, np.zeros(64),
                             [PPIReturn(-5.0, 10.0, 30.0), PPIReturn(5000.0, 10.0, 30.0)])
        self.assertTrue(np.all(np.isfinite(img)))

    def test_empty_profile_ok(self):
        ppi = self._renderer()
        ppi.update(0.0, np.array([]), [])
        img = ppi.update(0.5, np.array([]), [])
        self.assertEqual(img.shape, (128, 128, 4))


# =============================================================================
# LUTs + colour code
# =============================================================================
class TestColormaps(unittest.TestCase):
    def test_lut_endpoints(self):
        lut = make_lut([(0.0, "#000000", 0.0), (1.0, "#ff8000", 1.0)])
        self.assertEqual(lut.shape, (256, 4))
        self.assertEqual(tuple(lut[0]), (0, 0, 0, 0))
        self.assertEqual(tuple(lut[-1]), (255, 128, 0, 255))

    def test_apply_lut_clips_and_handles_nan(self):
        out = apply_lut(np.array([-1.0, 0.0, 1.0, 2.0, np.nan]), THERMAL)
        np.testing.assert_array_equal(out[0], THERMAL[0])
        np.testing.assert_array_equal(out[2], THERMAL[255])
        np.testing.assert_array_equal(out[3], THERMAL[255])
        np.testing.assert_array_equal(out[4], THERMAL[0])

    def test_normalize_db_constant_input(self):
        norm, lo, hi = normalize_db(np.zeros((4, 4)))
        self.assertTrue(np.all(norm == 0.0))
        self.assertEqual(lo, hi)

    def test_normalize_db_range(self):
        norm, _, _ = normalize_db(np.array([1.0, 10.0, 100.0, 1e4]), floor_pct=0.0)
        self.assertAlmostEqual(float(norm.min()), 0.0)
        self.assertAlmostEqual(float(norm.max()), 1.0)

    def test_velocity_color_matches_map_widget(self):
        cases = {60: "#FF1744", 50: "#FF5252", 11: "#FF5252", 10: "#FF8A65", 1.5: "#FF8A65",
                 1: "#9E9E9E", 0: "#9E9E9E", -1: "#9E9E9E", -5: "#64B5F6", -10: "#64B5F6",
                 -20: "#2196F3", -50: "#2196F3", -51: "#1565C0"}
        for v, expected in cases.items():
            self.assertEqual(velocity_color(v), expected, msg=f"v={v}")


# =============================================================================
# Qt-dependent: Tk after() shim + backend reduction
# =============================================================================
@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestQtPieces(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PyQt6.QtGui import QGuiApplication
        cls._app = QGuiApplication.instance() or QGuiApplication(["test", "-platform", "offscreen"])

    def _spin(self, ms):
        from PyQt6.QtCore import QEventLoop, QTimer
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def test_after_shim_fires_and_cancels(self):
        from showcase.sources import _TkAfterShim
        shim = _TkAfterShim()
        fired = []
        shim.after(10, lambda: fired.append("a"))
        key_b = shim.after(10, lambda: fired.append("b"))
        shim.after_cancel(key_b)
        shim.after_cancel("after#does-not-exist")   # must be a no-op
        self._spin(80)
        self.assertEqual(fired, ["a"])

    def _backend(self):
        from showcase.backend import LiveImageProvider, ShowcaseBackend
        provider = LiveImageProvider()
        return provider, ShowcaseBackend(provider)

    def _frame(self, mag, det=None):
        from radar_protocol import RadarFrame
        f = RadarFrame()
        f.magnitude = mag.astype(np.float64)
        f.range_doppler_i = np.clip(mag, -32768, 32767).astype(np.int16)
        f.range_doppler_q = np.zeros_like(f.range_doppler_i)
        f.range_profile = mag.max(axis=1)
        if det is not None:
            f.detections = det.astype(np.uint8)
            f.detection_count = int(det.sum())
        return f

    def test_frame_reduction(self):
        from PyQt6.QtCore import QSize
        provider, be = self._backend()
        mag = np.full((64, 32), 10.0)
        mag[20, 8] = 5000.0
        det = np.zeros((64, 32))
        det[20, 8] = 1
        be._on_frame(self._frame(mag, det))
        self.assertEqual(be.rdRev, 1)
        self.assertEqual((be.peakRangeBin, be.peakDopplerBin), (20, 8))
        self.assertEqual(be.detections, [{"r": 20, "d": 8}])
        self.assertEqual(len(be.rangeProfile), 64)
        self.assertEqual(len(be.dopplerSpectrum), 32)
        self.assertAlmostEqual(be.dopplerSpectrum[8], 1.0, places=3)
        img, size = provider.requestImage("rd/1", QSize())
        self.assertEqual((size.width(), size.height()), (32, 64))
        # range 0 is drawn at the bottom: peak at bin 20 -> image row 63-20
        self.assertEqual(img.pixelColor(8, 63 - 20).name(), "#fff6e0")
        self.assertEqual(len(be.agcGain), 1)

    def test_all_zero_frame_is_safe(self):
        _, be = self._backend()
        for _ in range(3):
            be._on_frame(self._frame(np.zeros((64, 32))))
        self.assertTrue(all(math.isfinite(v) for v in be.rangeProfile))
        self.assertEqual(be.detections, [])
        self.assertTrue(math.isfinite(be.rdHiDb))

    def test_agc_ramps_up_then_attacks_on_saturation(self):
        _, be = self._backend()
        weak = np.full((64, 32), 100.0)      # peak far below target -> decay (gain up)
        for _ in range(16):
            be._on_frame(self._frame(weak))
        self.assertEqual(be.agcNow["gain"], 7)
        strong = np.full((64, 32), 30000.0)  # any positive shift overflows int16
        for _ in range(3):
            be._on_frame(self._frame(strong))
        now = be.agcNow
        self.assertEqual(now["gain"], 4)     # attack = 1 step per saturated frame
        self.assertGreater(now["satTotal"], 0)
        self.assertTrue(all(0.0 <= v <= 1.0 for v in be.agcSat))
        self.assertTrue(all(0.0 <= v <= 1.0 for v in be.agcGain))

    def test_tracks_and_trails(self):
        from v7.models import RadarTarget
        _, be = self._backend()
        pos = be.radarPosition
        for k in range(40):
            be._on_tracks([RadarTarget(id=1, range=500.0 - k, velocity=20.0, azimuth=90.0,
                                       elevation=5.0, latitude=pos["lat"], longitude=pos["lon"],
                                       snr=20.0, classification="drone")])
        tr = be.tracks[0]
        self.assertEqual(len(tr["mtrail"]), 30)        # capped like map_widget maxTrailLength
        self.assertEqual(be.selectedId, 1)
        self.assertAlmostEqual(tr["mx"], 0.5, places=6)
        self.assertGreater(tr["px"], 0.5)               # east of centre on the scope
        be._on_tracks([])                               # track drops -> trail pruned
        self.assertEqual(be.tracks, [])
        self.assertEqual(be._map_trails, {})
        counts = {c["name"]: c["count"] for c in be.classCounts}
        self.assertEqual(sum(counts.values()), 0)

    def test_graticule_inside_view(self):
        _, be = self._backend()
        lines = be.graticule
        self.assertTrue(any(g["v"] for g in lines))
        self.assertTrue(any(not g["v"] for g in lines))
        self.assertTrue(all(0.0 <= g["pos"] <= 1.0 for g in lines))

    def test_unknown_source_rejected(self):
        from showcase.sources import FrameHub
        hub = FrameHub()
        self.assertFalse(hub.switch("BOGUS"))
        self.assertEqual(hub.name, "")


if __name__ == "__main__":
    unittest.main()
