"""Tests for the V8 radar console (GUI_V8_Quick.py / v8 package).

Pure-numpy pieces (antenna model, PPI raster, LUTs, register table, tile ids)
run anywhere numpy is installed; Qt pieces (models, session, controller) need
PyQt6 and are skipped without it, as in test_v7.py.  Qt tests run headless
(``QT_QPA_PLATFORM=offscreen`` is set if no platform is configured).
"""

import json
import math
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from radar_protocol import NUM_DOPPLER_BINS, NUM_RANGE_BINS, Opcode, RadarFrame  # noqa: E402
from v8 import antenna  # noqa: E402
from v8.colormaps import LUTS, THERMAL, apply_lut, make_lut, normalize_db  # noqa: E402
from v8.ppi import PPIRenderer, PPIReturn, polar_to_unit_xy  # noqa: E402
from v8.theme import velocity_color  # noqa: E402


def _pyqt6_available() -> bool:
    try:
        import PyQt6.QtCore  # noqa: F401
    except ImportError:
        return False
    return True


_APP = None


def _app():
    global _APP
    if _APP is None:
        from PyQt6.QtGui import QGuiApplication
        _APP = QGuiApplication.instance() or QGuiApplication([])
    return _APP


def _pump(until, timeout_s: float = 5.0) -> bool:
    """Process Qt events until *until()* is true or the timeout expires."""
    from PyQt6.QtCore import QCoreApplication
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if until():
            return True
        time.sleep(0.01)
    return until()


def _frame(target=(20, 8), level=8000.0, det=True) -> RadarFrame:
    f = RadarFrame()
    rng = np.random.default_rng(1)
    f.magnitude = rng.uniform(50, 150, (NUM_RANGE_BINS, NUM_DOPPLER_BINS))
    shape = (NUM_RANGE_BINS, NUM_DOPPLER_BINS)
    f.range_doppler_i = rng.integers(-100, 100, shape).astype(np.int16)
    f.range_doppler_q = rng.integers(-100, 100, shape).astype(np.int16)
    r, d = target
    f.magnitude[r, d] = level
    f.range_doppler_i[r, d] = 6000
    if det:
        f.detections[r, d] = 1
        f.detection_count = 1
    f.range_profile = f.magnitude.sum(axis=1)
    return f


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
        for steer in (-30.0, -12.5, 20.0, 45.0):
            th, db = antenna.cut_db(0.0, steer, n_pts=1801)
            self.assertAlmostEqual(float(th[np.argmax(db)]), steer, delta=0.3)

    def test_uniform_h_plane_sidelobe(self):
        _, db_h = antenna.cut_db(90.0, n_pts=1801)
        self.assertAlmostEqual(antenna.peak_sidelobe_db(db_h), -13.3, delta=0.6)

    def test_beta_trades_sidelobes_for_beamwidth(self):
        th, db0 = antenna.cut_db(0.0, n_pts=3601, beta=0.0)       # uniform
        _, db6 = antenna.cut_db(0.0, n_pts=3601, beta=6.0)
        self.assertLess(antenna.peak_sidelobe_db(db6), antenna.peak_sidelobe_db(db0) - 10)
        self.assertGreater(antenna.hpbw_deg(th, db6), antenna.hpbw_deg(th, db0))

    def test_taper_cache_is_read_only(self):
        w = antenna.taper_z(1.65)
        self.assertEqual(len(w), antenna.N_ELEMS)
        self.assertAlmostEqual(float(w.max()), 1.0)
        with self.assertRaises(ValueError):
            w[0] = 0.0

    def test_heatmap_shape_and_peak(self):
        hm = antenna.heatmap_db(0.0, n=48)
        self.assertEqual(hm.shape, (48, 48))
        self.assertAlmostEqual(float(hm.max()), 0.0, places=6)


# =============================================================================
# PPI raster
# =============================================================================
class TestPPI(unittest.TestCase):
    def setUp(self):
        self.ppi = PPIRenderer(size=128, n_az=360, n_r=64, beamwidth_deg=2.0)

    def test_first_call_paints_beam_only(self):
        cols, w = self.ppi.swept_columns(90.0)
        self.assertTrue(np.all(np.abs(cols - 90) <= 5))
        self.assertAlmostEqual(float(w.max()), 1.0)

    def test_sweep_wraps_through_north(self):
        self.ppi.swept_columns(350.0)
        cols, _ = self.ppi.swept_columns(10.0)
        self.assertIn(0, cols)
        self.assertIn(355, cols)
        self.assertIn(5, cols)

    def test_stall_or_backwards_move_does_not_smear(self):
        self.ppi.swept_columns(10.0)
        cols, _ = self.ppi.swept_columns(5.0)       # backwards -> fresh arc at 5 deg
        self.assertLess(len(cols), 12)

    def test_fixed_beam_paints_only_boresight(self):
        prof = np.ones(64)
        for i in range(5):
            self.ppi.sweep(i * 0.03, 45.0, prof, persistence_s=3.0)
        img = self.ppi.render(0.15, 3.0)
        c = 63.5
        def alpha_at(az_deg, frac=0.6):
            a = math.radians(az_deg)
            x = int(round(c + frac * 64 * math.sin(a)))
            y = int(round(c - frac * 64 * math.cos(a)))
            return int(img[y, x, 3])
        self.assertGreater(alpha_at(45.0), 100)
        self.assertEqual(alpha_at(225.0), 0)

    def test_persistence_decays(self):
        self.ppi.sweep(0.0, 0.0, np.ones(64), persistence_s=1.0)
        fresh = int(self.ppi.render(0.0, 1.0)[..., 3].max())
        old = int(self.ppi.render(3.0, 1.0)[..., 3].max())
        self.assertGreater(fresh, old)

    def test_returns_painted_at_their_azimuth(self):
        ret = [PPIReturn(range_m=768.0, azimuth_deg=90.0, snr_db=30.0)]
        self.ppi.swept_columns(80.0)
        self.ppi.sweep(0.0, 100.0, np.zeros(64), ret, 3.0)
        img = self.ppi.render(0.0, 3.0)
        self.assertGreater(int(img[64, 64 + 32, 3]), 50)     # east, half range

    def test_zoom_maps_inner_range_to_full_scope(self):
        self.ppi.set_zoom(2.0)
        # pixel at the scope edge now shows half of max range
        self.assertEqual(int(self.ppi._r_idx[64, 127]), 31)

    def test_outside_scope_is_transparent(self):
        self.ppi.sweep(0.0, 45.0, np.ones(64), persistence_s=3.0)
        self.assertEqual(int(self.ppi.render(0.0, 3.0)[0, 0, 3]), 0)

    def test_polar_to_unit_xy(self):
        x, y = polar_to_unit_xy(1536.0, 90.0, 1536.0)
        self.assertAlmostEqual(x, 1.0)
        self.assertAlmostEqual(y, 0.5)


# =============================================================================
# Colour maps and target colour code
# =============================================================================
class TestColormaps(unittest.TestCase):
    def test_luts_are_rgba_256(self):
        for name, lut in LUTS.items():
            self.assertEqual(lut.shape, (256, 4), name)
            self.assertEqual(lut.dtype, np.uint8, name)

    def test_make_lut_endpoints(self):
        lut = make_lut([(0.0, "#000000", 0.0), (1.0, "#ff8000", 1.0)])
        np.testing.assert_array_equal(lut[0], [0, 0, 0, 0])
        np.testing.assert_array_equal(lut[-1], [255, 128, 0, 255])

    def test_apply_lut_clips_and_handles_nan(self):
        out = apply_lut(np.array([-1.0, np.nan, 2.0]), THERMAL)
        np.testing.assert_array_equal(out[0], THERMAL[0])
        np.testing.assert_array_equal(out[2], THERMAL[-1])

    def test_normalize_db_span(self):
        norm, lo, hi = normalize_db(np.array([1.0, 10.0, 1e4]), max_span_db=40.0)
        self.assertAlmostEqual(hi - lo, 40.0, places=6)
        self.assertEqual(float(norm.max()), 1.0)

    def test_velocity_colors_match_v7_map(self):
        self.assertEqual(velocity_color(60.0), "#FF1744")
        self.assertEqual(velocity_color(5.0), "#FF8A65")
        self.assertEqual(velocity_color(0.0), "#9E9E9E")
        self.assertEqual(velocity_color(-20.0), "#2196F3")
        self.assertEqual(velocity_color(-80.0), "#1565C0")


# =============================================================================
# Register table vs. the FPGA contract
# =============================================================================
class TestRegisterTable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from v8 import registers
        cls.reg = registers

    def test_every_register_is_a_protocol_opcode(self):
        for spec in self.reg.REGISTERS:
            self.assertIn(spec.opcode, set(Opcode), spec.label)

    def test_opcodes_unique(self):
        ops = [s.opcode for s in self.reg.REGISTERS]
        self.assertEqual(len(ops), len(set(ops)))

    def test_defaults_within_range(self):
        for s in self.reg.REGISTERS:
            self.assertLessEqual(s.minimum, s.default, s.name)
            self.assertLessEqual(s.default, s.max_value, s.name)
            self.assertLessEqual(s.max_value, (1 << s.bits) - 1, s.name)

    def test_defaults_match_software_fpga_reset(self):
        try:
            from v7.software_fpga import SoftwareFPGA
        except ImportError:
            self.skipTest("v7.software_fpga unavailable")
        fpga = SoftwareFPGA()
        for s in self.reg.REGISTERS:
            if s.sw_attr:
                self.assertEqual(int(getattr(fpga, s.sw_attr)), s.default, s.name)

    def test_defaults_match_rtl_reset_branch(self):
        top = Path(__file__).resolve().parents[1] / "9_2_FPGA" / "radar_system_top.v"
        if not top.is_file():
            self.skipTest("RTL not available")
        text = top.read_text()
        expected = {"host_long_chirp_cycles": 0x10, "host_long_listen_cycles": 0x11,
                    "host_guard_cycles": 0x12, "host_short_chirp_cycles": 0x13,
                    "host_short_listen_cycles": 0x14, "host_detect_threshold": 0x03}
        import re
        for reg_name, op in expected.items():
            m = re.search(rf"{reg_name}\s*<=\s*16'd(\d+);", text)
            self.assertIsNotNone(m, reg_name)
            self.assertEqual(int(m.group(1)), self.reg.BY_OPCODE[op].default, reg_name)

    def test_validate_clamps(self):
        v, warn = self.reg.validate(Opcode.CFAR_TRAIN, 0)
        self.assertEqual(v, 1)
        self.assertTrue(warn)
        v, warn = self.reg.validate(Opcode.CHIRPS_PER_ELEV, 40)
        self.assertEqual(v, 32)
        v, warn = self.reg.validate(Opcode.AGC_TARGET, 200)
        self.assertEqual((v, warn), (200, ""))
        v, warn = self.reg.validate(0x77, 70000)          # unknown opcode -> 16-bit clamp
        self.assertEqual(v, 0xFFFF)

    def test_describe(self):
        by = self.reg.BY_OPCODE
        self.assertEqual(by[Opcode.RADAR_MODE].describe(1), "AUTO-SCAN")
        self.assertEqual(by[Opcode.STREAM_CONTROL].describe(0b101), "RANGE+CFAR")
        self.assertEqual(by[Opcode.LONG_CHIRP].describe(3000), "30.00 µs")
        self.assertEqual(by[Opcode.CFAR_ALPHA].describe(0x30), "alpha 3.000")
        self.assertEqual(by[Opcode.GAIN_SHIFT].describe(0b1010), "ATTEN 2")

    def test_actions_are_protocol_opcodes(self):
        for op, _ in self.reg.ACTIONS.values():
            self.assertIn(op, set(Opcode))


# =============================================================================
# Map tiles (no network: urlopen is patched)
# =============================================================================
class TestTiles(unittest.TestCase):
    def test_parse_tile_id(self):
        from v8.tiles import parse_tile_id
        self.assertEqual(parse_tile_id("osm/3/4/2#1"), ("osm", 3, 4, 2))
        self.assertIsNone(parse_tile_id("osm/3/8/2"))          # x out of range at z=3
        self.assertIsNone(parse_tile_id("nope/3/4/2"))
        self.assertIsNone(parse_tile_id("osm/x/4/2"))
        self.assertIsNone(parse_tile_id("osm/25/4/2"))         # above max zoom

    def test_fetch_uses_disk_cache_and_negative_cache(self):
        from v8 import tiles
        with tempfile.TemporaryDirectory() as d:
            f = tiles.TileFetcher(Path(d))
            cached = f.cache_path("osm", 1, 0, 0)
            cached.parent.mkdir(parents=True)
            cached.write_bytes(b"PNGDATA")
            with mock.patch.object(tiles.urllib.request, "urlopen") as op:
                self.assertEqual(f.fetch("osm", 1, 0, 0), b"PNGDATA")
                op.assert_not_called()
            with mock.patch.object(tiles.urllib.request, "urlopen",
                                   side_effect=tiles.urllib.error.URLError("offline")) as op:
                self.assertIsNone(f.fetch("osm", 2, 1, 1))
                self.assertIsNone(f.fetch("osm", 2, 1, 1))       # within retry window
                self.assertEqual(op.call_count, 1)
                self.assertFalse(f.online)

    def test_fetch_sends_identifying_user_agent(self):
        from v8 import tiles
        with tempfile.TemporaryDirectory() as d:
            f = tiles.TileFetcher(Path(d))
            resp = mock.MagicMock()
            resp.__enter__.return_value.read.return_value = b"X"
            with mock.patch.object(tiles.urllib.request, "urlopen", return_value=resp) as op:
                self.assertEqual(f.fetch("osm", 0, 0, 0), b"X")
            req = op.call_args[0][0]
            self.assertIn("AERIS-10", req.get_header("User-agent"))
            self.assertTrue(f.cache_path("osm", 0, 0, 0).is_file())


# =============================================================================
# Qt: preferences, models
# =============================================================================
@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestPrefs(unittest.TestCase):
    def setUp(self):
        _app()
        from PyQt6.QtCore import QSettings
        self.tmp = tempfile.TemporaryDirectory()
        self.ini = str(Path(self.tmp.name) / "p.ini")
        self.QSettings = QSettings

    def tearDown(self):
        self.tmp.cleanup()

    def _prefs(self):
        from v8.prefs import Prefs
        return Prefs(self.QSettings(self.ini, self.QSettings.Format.IniFormat))

    def test_round_trip_and_types(self):
        p = self._prefs()
        p.set("siteLat", 10.5)
        p.set("replayLoop", False)
        p.set("dspMinSamples", 7)
        p.sync()
        q = self._prefs()
        self.assertEqual(q.get("siteLat"), 10.5)
        self.assertIs(q.get("replayLoop"), False)
        self.assertEqual(q.get("dspMinSamples"), 7)

    def test_qml_write_is_persisted_and_coerced(self):
        p = self._prefs()
        seen = []
        p.changed.connect(seen.append)
        p.qml_map.insert("ppiZoom", 4)                       # as a QML assignment would:
        p.qml_map.valueChanged.emit("ppiZoom", 4)            # store, then notify
        self.assertEqual(seen, ["ppiZoom"])
        self.assertEqual(p.get("ppiZoom"), 4.0)
        self.assertIsInstance(p.get("ppiZoom"), float)
        p.sync()
        self.assertEqual(self._prefs().get("ppiZoom"), 4.0)

    def test_garbage_falls_back_to_default(self):
        s = self.QSettings(self.ini, self.QSettings.Format.IniFormat)
        s.setValue("prefs/siteLat", "not-a-number")
        s.sync()
        self.assertEqual(self._prefs().get("siteLat"), 41.9028)

    def test_default_language_is_russian_but_saved_choice_wins(self):
        self.assertEqual(self._prefs().get("language"), "ru")
        p = self._prefs()
        p.set("language", "en")
        p.sync()
        self.assertEqual(self._prefs().get("language"), "en")


def _target(tid, track_id=-1, rng=100.0, az=0.0, vel=0.0):
    from v7.models import RadarTarget
    return RadarTarget(id=tid, range=rng, velocity=vel, azimuth=az, elevation=0.0,
                       latitude=41.9, longitude=12.5, snr=20.0, track_id=track_id)


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestTrackModel(unittest.TestCase):
    def setUp(self):
        _app()
        from v8.models import DETECTION_KEY_BASE, TrackModel
        self.m = TrackModel()
        self.base = DETECTION_KEY_BASE

    def test_snapshot_insert_update_remove(self):
        self.m.update([_target(0, 1), _target(1, 2)])
        self.assertEqual(self.m.count, 2)
        self.m.update([_target(0, 2, rng=200.0)])
        self.assertEqual(self.m.count, 1)
        self.assertEqual(self.m.rows[0]["range"], 200.0)
        self.assertEqual(self.m.rows[0]["label"], "T02")

    def test_trails_only_for_tracked(self):
        for r in (100.0, 110.0, 120.0):
            self.m.update([_target(0, 5, rng=r), _target(3)])
        trail_role = [k for k, v in self.m.roleNames().items() if bytes(v) == b"trail"][0]
        trails = {len(self.m.data(self.m.index(i, 0), trail_role)) for i in range(self.m.count)}
        self.assertEqual(trails, {0, 3})

    def test_selection_follows_and_clears(self):
        self.m.update([_target(0, 1), _target(1, 2, rng=50.0)])
        self.m.select(1)
        self.assertEqual(self.m.selected["label"], "T01")
        self.m.selectRelative(1)        # range order: T02 (50 m), T01 (100 m) -> wraps to T02
        self.assertEqual(self.m.selectedKey, 2)
        self.m.update([_target(0, 1)])
        self.assertEqual(self.m.selectedKey, -1)

    def test_prune_after_coast(self):
        self.m.coast_s = 0.0
        self.m.update([_target(0, 1)])
        time.sleep(0.01)
        self.m._prune_stale()
        self.assertEqual(self.m.count, 0)

    def test_class_counts(self):
        self.m.update([_target(0, 1), _target(1, 2)])
        counts = {c["name"]: c["count"] for c in self.m.classCounts}
        self.assertEqual(counts["unknown"], 2)


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestLogModel(unittest.TestCase):
    def setUp(self):
        _app()
        from v8.models import LogModel
        self.m = LogModel()

    def test_levels_filter_and_counts(self):
        self.m.append("t", 20, "a", "hello")
        self.m.append("t", 30, "b", "careful")
        self.m.append("t", 40, "c", "broken")
        self.assertEqual((self.m.rowCount(), self.m.warningCount, self.m.errorCount), (3, 1, 1))
        self.m.minLevel = 30
        self.assertEqual(self.m.rowCount(), 2)
        self.m.textFilter = "BROK"
        self.assertEqual(self.m.rowCount(), 1)
        self.m.acknowledge()
        self.assertEqual(self.m.errorCount, 0)
        self.assertEqual(self.m.total, 3)

    def test_handler_and_save(self):
        import logging
        lg = logging.getLogger("v8.test")
        lg.addHandler(self.m.handler)
        lg.setLevel(logging.INFO)
        lg.warning("from logging %d", 42)
        _pump(lambda: self.m.total > 0)
        lg.removeHandler(self.m.handler)
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "log.txt"
            self.assertEqual(self.m.saveTo(str(path)), "")
            self.assertIn("from logging 42", path.read_text())


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestRegisterModel(unittest.TestCase):
    def setUp(self):
        _app()
        from v8.registers import RegisterModel
        self.sent = []
        self.ok = True
        self.m = RegisterModel(lambda op, v: self.ok and (self.sent.append((op, v)) or True))

    def test_fresh_table_is_in_sync(self):
        self.assertEqual(self.m.dirtyCount, 0)
        self.assertEqual(self.m.applyDirty(), 0)

    def test_edit_apply_cycle(self):
        self.m.setValue(Opcode.MTI_ENABLE, 1)
        self.m.setValue(Opcode.CFAR_ALPHA, 999)                 # clamped to 255
        self.assertEqual(self.m.dirtyCount, 2)
        self.assertEqual(self.m.applyDirty(), 2)
        self.assertIn((Opcode.CFAR_ALPHA, 255), self.sent)
        self.assertEqual(self.m.dirtyCount, 0)

    def test_failed_send_keeps_pending(self):
        self.ok = False
        self.m.setValue(Opcode.MTI_ENABLE, 1)
        self.assertFalse(self.m.apply(Opcode.MTI_ENABLE))
        self.assertEqual(self.m.dirtyCount, 1)

    def test_readback_adopted_then_mismatch_flagged(self):
        self.m.set_readback({Opcode.DETECT_THRESHOLD: 1234})
        self.assertEqual(self.m.value(Opcode.DETECT_THRESHOLD), 1234)    # adopted
        self.assertEqual(self.m.dirtyCount, 0)
        self.m.setAndApply(Opcode.DETECT_THRESHOLD, 2000)
        self.m.set_readback({Opcode.DETECT_THRESHOLD: 1999})
        self.assertTrue(self.m.get(Opcode.DETECT_THRESHOLD)["mismatch"])

    def test_revert_and_defaults(self):
        self.m.setAndApply(Opcode.AGC_TARGET, 150)
        self.m.setValue(Opcode.AGC_TARGET, 100)
        self.m.revertToApplied()
        self.assertEqual(self.m.value(Opcode.AGC_TARGET), 150)
        self.m.revertToDefaults()
        self.assertEqual(self.m.value(Opcode.AGC_TARGET), 200)

    def test_preset_round_trip_and_validation(self):
        self.m.setValue(Opcode.CFAR_GUARD, 5)
        with tempfile.TemporaryDirectory() as d:
            path = str(Path(d) / "p.json")
            self.assertEqual(self.m.savePreset(path), "")
            self.m.revertToDefaults()
            self.assertEqual(self.m.loadPreset(path), "")
            self.assertEqual(self.m.value(Opcode.CFAR_GUARD), 5)
            data = json.loads(Path(path).read_text())
            data["registers"]["CFAR_GUARD"] = 99
            data["registers"]["BOGUS"] = 1
            Path(path).write_text(json.dumps(data))
            warn = self.m.loadPreset(path)
            self.assertIn("BOGUS", warn)
            self.assertIn("clamped", warn)
            Path(path).write_text("{}")
            self.assertIn("not an AERIS-10", self.m.loadPreset(path))


# =============================================================================
# Qt: session state machine (MOCK / SIM / REPLAY need no hardware)
# =============================================================================
@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestSession(unittest.TestCase):
    def setUp(self):
        _app()
        from v7.models import GPSData, RadarSettings
        from v7.processing import RadarProcessor
        from v8.session import RadarSession, SessionError
        self.SessionError = SessionError
        self.s = RadarSession(GPSData(41.9, 12.5, 0.0, 0.0), RadarSettings(), RadarProcessor())
        self.frames = []
        self.targets = []
        self.s.frameReady.connect(self.frames.append)
        self.s.targetsUpdated.connect(self.targets.append)

    def tearDown(self):
        self.s.shutdown()

    def test_unknown_mode(self):
        with self.assertRaises(self.SessionError):
            self.s.start("RADIO")
        self.assertFalse(self.s.running)

    def test_commands_refused_when_idle(self):
        ok, msg = self.s.send_command(Opcode.MTI_ENABLE, 1)
        self.assertFalse(ok)
        self.assertIn("Not connected", msg)

    def test_mock_frames_and_commands(self):
        self.s.start("MOCK")
        self.assertTrue(self.s.running)
        self.assertTrue(_pump(lambda: self.frames, 10.0), "no mock frame")
        ok, _ = self.s.send_command(Opcode.MTI_ENABLE, 1)
        self.assertTrue(ok)
        self.assertEqual(self.s.commands_sent, 1)
        self.s.stop()
        self.assertFalse(self.s.running)
        self.assertEqual(self.s.mode, "")

    def test_live_without_driver_fails_cleanly(self):
        from v7.models import FTDI_AVAILABLE
        if FTDI_AVAILABLE:
            self.skipTest("pyftdi installed; would probe real hardware")
        with self.assertRaises(self.SessionError) as cm:
            self.s.start("LIVE")
        self.assertIn("FT2232H", str(cm.exception))
        self.assertFalse(self.s.running)

    def test_sim_frames_and_targets_no_commands(self):
        self.s.start("SIM")
        self.assertTrue(_pump(lambda: self.frames and self.targets, 10.0))
        ok, msg = self.s.send_command(Opcode.MTI_ENABLE, 1)
        self.assertFalse(ok)
        self.assertIn("SIM", msg)
        self.assertTrue(self.s.add_sim_target())

    def test_replay_default_cosim_and_software_fpga(self):
        try:
            import v7.software_fpga  # noqa: F401
        except ImportError:
            self.skipTest("v7.software_fpga unavailable")
        self.s.start("REPLAY", replay_interval_ms=20)
        self.assertGreaterEqual(self.s.replay_total, 1)
        self.assertTrue(_pump(lambda: self.frames, 10.0))
        ok, _ = self.s.send_command(Opcode.CFAR_ENABLE, 1)
        self.assertTrue(ok)
        self.assertTrue(self.s.software_fpga.cfar_enable)
        ok, msg = self.s.send_command(Opcode.LONG_CHIRP, 100)
        self.assertFalse(ok)
        self.assertIn("not modelled", msg)
        self.s.replay_pause()
        self.s.replay_step(1)
        self.s.replay_set_interval(5)
        self.assertEqual(self.s.replay_interval, 10)

    def test_replay_missing_path(self):
        with self.assertRaises(self.SessionError):
            self.s.start("REPLAY", replay_path="/nonexistent/capture.h5")
        self.assertFalse(self.s.running)

    def test_recording_requires_h5py(self):
        from radar_protocol import HDF5_AVAILABLE
        self.s.start("SIM")
        with tempfile.TemporaryDirectory() as d:
            if not HDF5_AVAILABLE:
                with self.assertRaises(self.SessionError):
                    self.s.start_recording(d)
                return
            path = self.s.start_recording(d)
            _pump(lambda: self.s.record_frames > 2, 10.0)
            self.s.stop_recording()
            self.assertTrue(Path(path).is_file())


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestTkAfterShim(unittest.TestCase):
    def test_after_and_cancel(self):
        _app()
        from v8.session import _TkAfterShim
        shim = _TkAfterShim()
        hits = []
        shim.after(1, lambda: hits.append("a"))
        key = shim.after(1, lambda: hits.append("b"))
        shim.after_cancel(key)
        _pump(lambda: hits, 2.0)
        _pump(lambda: False, 0.05)
        self.assertEqual(hits, ["a"])


# =============================================================================
# Qt: display, AGC monitor, controller
# =============================================================================
def _console(tmpdir):
    from PyQt6.QtCore import QSettings
    from v8.controller import RadarConsole
    from v8.display import LiveImageProvider
    from v8.prefs import Prefs
    prefs = Prefs(QSettings(str(Path(tmpdir) / "c.ini"), QSettings.Format.IniFormat))
    provider = LiveImageProvider()
    return RadarConsole(prefs, provider), provider


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestDisplayAndAgc(unittest.TestCase):
    def setUp(self):
        _app()
        self.tmp = tempfile.TemporaryDirectory()
        self.c, self.provider = _console(self.tmp.name)

    def tearDown(self):
        self.c.shutdown()
        self.tmp.cleanup()

    def test_frame_reduction(self):
        d = self.c.display
        d.on_frame(_frame())
        self.assertTrue(d.hasFrame)
        self.assertEqual((d.peakRangeBin, d.peakDopplerBin), (20, 8))
        self.assertEqual(d.detections, [{"r": 20, "d": 8}])
        self.assertEqual(len(d.dopplerCut), NUM_DOPPLER_BINS)
        self.assertEqual(len(d.rangeCut), NUM_RANGE_BINS)
        img = self.provider.image("rd")
        self.assertEqual((img.width(), img.height()), (NUM_DOPPLER_BINS, NUM_RANGE_BINS))
        self.assertTrue(d.cellInfo(20, 8)["det"])
        self.assertEqual(d.cellInfo(-1, 0), {})

    def test_pin_and_freeze(self):
        d = self.c.display
        d.on_frame(_frame())
        d.pin(5, 30)
        self.assertTrue(d.pinned)
        self.assertEqual((d.cutRangeBin, d.cutDopplerBin), (5, 30))
        d.frozen = True
        rev = d.rdRev
        d.on_frame(_frame(target=(40, 2)))
        self.assertEqual(d.rdRev, rev)
        d.frozen = False
        d.unpin()
        d.on_frame(_frame(target=(40, 2)))
        self.assertEqual((d.cutRangeBin, d.cutDopplerBin), (40, 2))

    def test_agc_model_then_status_takes_over(self):
        from radar_protocol import StatusResponse
        agc = self.c.agc
        agc.on_frame(_frame())
        self.assertEqual(agc.source, "MODEL")
        st = StatusResponse(agc_enable=1, agc_current_gain=0b1011, agc_peak_magnitude=180,
                            agc_saturation_count=3)
        agc.on_status(st)
        self.assertEqual(agc.source, "FPGA")
        self.assertEqual(agc.now["peak"], 180)
        self.assertEqual(agc.now["sat"], 3)
        n = agc.now["samples"]
        agc.on_frame(_frame())          # model suppressed while status is fresh
        self.assertEqual(agc.now["samples"], n)


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestController(unittest.TestCase):
    def setUp(self):
        _app()
        self.tmp = tempfile.TemporaryDirectory()
        self.c, _ = _console(self.tmp.name)
        self.notices = []
        self.c.notice.connect(lambda lvl, txt: self.notices.append((lvl, txt)))

    def tearDown(self):
        self.c.shutdown()
        self.tmp.cleanup()

    def test_start_stop_from_prefs(self):
        self.c.setMode("MOCK")
        self.c.start()
        self.assertTrue(self.c.running)
        self.assertEqual(self.c.mode, "MOCK")
        self.assertTrue(self.c.acceptsCommands)
        self.assertEqual(self.c.scanMode, "fixed")
        self.c.toggleRun()
        self.assertFalse(self.c.running)

    def test_start_failure_is_reported(self):
        self.c.prefs.set("mode", "REPLAY")
        self.c.prefs.set("replayPath", "/nonexistent/x.h5")
        self.c.start()
        self.assertFalse(self.c.running)
        self.assertEqual(self.notices[-1][0], "error")

    def test_sim_rotates_beam(self):
        self.c.setMode("SIM")
        self.c.start()
        self.assertEqual(self.c.scanMode, "rotate")
        a, b = self.c.beam_azimuth(0.0), self.c.beam_azimuth(1.0)
        self.assertAlmostEqual((b - a) % 360, 360.0 / self.c.prefs.get("ppiPeriod"), places=6)
        self.c.prefs.set("ppiScan", "fixed")
        self.assertEqual(self.c.beam_azimuth(5.0), self.c.site["heading"])

    def test_register_write_routes_through_session(self):
        self.assertFalse(self.c.registers.setAndApply(Opcode.MTI_ENABLE, 1))   # idle
        self.c.setMode("MOCK")
        self.c.start()
        self.assertTrue(self.c.registers.setAndApply(Opcode.MTI_ENABLE, 1))
        self.assertEqual(self.c.commandsSent, 1)

    def test_send_raw_validation(self):
        self.assertIn("hex", self.c.sendRaw("zz", "1"))
        self.assertIn("0-65535", self.c.sendRaw("26", "70000"))
        self.c.setMode("MOCK")
        self.c.start()
        self.assertEqual(self.c.sendRaw("26", "0x1"), "")
        self.assertEqual(self.c.registers.value(Opcode.MTI_ENABLE), 1)

    def test_site_follows_prefs(self):
        self.c.setSite(10.0, 20.0)
        self.assertEqual((self.c.site["lat"], self.c.site["lon"]), (10.0, 20.0))
        self.c.prefs.set("siteHeading", 90.0)
        self.assertEqual(self.c.site["heading"], 90.0)

    def test_ppi_renderer_refcount(self):
        self.c.setPpiActive(True)
        self.c.setPpiActive(True)
        self.c.setPpiActive(False)
        self.assertTrue(self.c.display._ppi_active)
        self.c.setPpiActive(False)
        self.c.setPpiActive(False)
        self.assertFalse(self.c.display._ppi_active)

    def test_self_test_decoding(self):
        from radar_protocol import StatusResponse
        self.assertEqual(self.c.selfTests[0]["state"], "NO STATUS")
        self.c._on_status(StatusResponse(self_test_flags=0b10111, self_test_detail=0xA5))
        states = [t["state"] for t in self.c.selfTests]
        self.assertEqual(states, ["PASS", "PASS", "PASS", "FAIL", "PASS"])
        self.assertEqual(self.c.selfTestDetail["detail"], "0xA5")

    def test_status_readback_reaches_registers(self):
        from radar_protocol import StatusResponse
        self.c._on_status(StatusResponse(radar_mode=2, long_chirp=2500))
        self.assertEqual(self.c.registers.get(Opcode.RADAR_MODE)["readback"], 2)
        self.assertEqual(self.c.registers.value(Opcode.LONG_CHIRP), 2500)


# =============================================================================
# Antenna mount link (v8.mount <-> 9_Firmware/9_4_Mount over UDP)
# =============================================================================
class TestMountProtocol(unittest.TestCase):
    def test_set_message(self):
        from v8.mount import Setpoint, console_ms, format_set
        self.assertEqual(format_set(7, Setpoint(True, 370.5, 90.0), True, 1234),
                         b"AER1 SET 7 T 10.500 90.000 1 1234")
        self.assertEqual(format_set(8, Setpoint(True, -90.0, -45.0), False, 2**32 + 5),
                         b"AER1 SET 8 T 270.000 -45.000 0 5")          # timestamp wraps
        # hold carries no motion, whatever the setpoint says
        self.assertEqual(format_set(9, Setpoint(False, 123.0, 50.0), True, 0),
                         b"AER1 SET 9 H 0.000 0.000 1 0")
        self.assertEqual(console_ms(4294967.297), 1)

    def test_parse_hello_and_telemetry(self):
        from v8.mount import parse
        self.assertEqual(parse(b"AER1 HELLO aeris-mount 1.0 1600"),
                         {"kind": "HELLO", "name": "aeris-mount", "fw": "1.0", "stepsPerRev": 1600})
        tlm = parse(b"AER1 TLM 42 90.225 89.9 90.500 TRACK 1 -40 401")
        self.assertEqual((tlm["seq"], tlm["angle"], tlm["state"], tlm["motor"], tlm["steps"]),
                         (42, 90.225, "TRACK", True, 401))

    def test_parse_rejects_garbage(self):
        from v8.mount import parse
        for bad in (b"", b"AER1", b"AER2 HELLO x 1 2", b"AER1 TLM 1 2", b"AER1 TLM x 1 2 3 S 1 0 0",
                    b"AER1 HELLO m fw notanint", b"\xff\xfe", b"AER1 SET 1 T 0 0 1"):
            self.assertIsNone(parse(bad), bad)

    def test_wrap180(self):
        from v8.mount import wrap180
        for raw, wrapped in ((0, 0), (179, 179), (181, -179), (-181, 179), (360, 0), (725, 5)):
            self.assertAlmostEqual(wrap180(raw), wrapped)


class _FakeMount:
    """Minimal stand-in for the firmware: HELLO beacons, TLM replies, records commands."""

    def __init__(self, console_port):
        import socket
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.setblocking(False)
        self.port = self.sock.getsockname()[1]
        self.console = ("127.0.0.1", console_port)
        self.received: list[str] = []
        self.angle = 12.5
        self.reply = True

    def hello(self):
        self.sock.sendto(b"AER1 HELLO fake-mount 9.9 1600", self.console)

    def poll(self):
        while True:
            try:
                data, addr = self.sock.recvfrom(256)
            except BlockingIOError:
                return
            msg = data.decode()
            self.received.append(msg)
            if self.reply:
                f = msg.split()
                state = "TRACK" if f[1] == "SET" and f[3] == "T" else "HOLD"
                target = f[4] if state == "TRACK" else "0.0"     # echo the commanded angle
                self.sock.sendto(f"AER1 TLM {f[2]} {self.angle} 0.0 {target} {state} 1 -42 56"
                                 .encode(), addr)

    def close(self):
        self.sock.close()


def _free_udp_port():
    import socket
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestMountLink(unittest.TestCase):
    def setUp(self):
        _app()
        from PyQt6.QtCore import QSettings
        from v8.mount import MountLink, Setpoint
        from v8.prefs import Prefs
        self.tmp = tempfile.TemporaryDirectory()
        self.prefs = Prefs(QSettings(str(Path(self.tmp.name) / "m.ini"),
                                     QSettings.Format.IniFormat))
        listen = _free_udp_port()
        self.fake = _FakeMount(listen)
        self.sp = Setpoint(True, 30.0, 90.0)
        self.link = MountLink(self.prefs, lambda: self.sp, cmd_port=self.fake.port,
                              listen_port=listen)

    def tearDown(self):
        self.link.shutdown()
        self.fake.close()
        self.tmp.cleanup()

    def _run(self, until, timeout=3.0):
        def step():
            self.fake.poll()
            return until()
        return _pump(step, timeout)

    def test_disabled_link_sends_nothing(self):
        self.fake.hello()
        self.assertTrue(self._run(lambda: self.link.discoveredHost == "127.0.0.1"))
        _pump(lambda: False, 0.3)
        self.fake.poll()
        self.assertEqual(self.fake.received, [])
        self.assertEqual(self.link.state, "off")

    def test_discovery_streaming_and_telemetry(self):
        self.prefs.set("mountEnabled", True)
        self.assertEqual(self.link.state, "searching")
        self.fake.hello()
        self.assertTrue(self._run(lambda: self.link.linked))
        self.assertEqual((self.link.name, self.link.stepsPerRev, self.link.host),
                         ("fake-mount", 1600, "127.0.0.1"))
        n0 = len(self.fake.received)
        _pump(lambda: self.fake.poll() or False, 0.5)
        sets = [m for m in self.fake.received[n0:] if m.split()[1] == "SET"]
        self.assertGreaterEqual(len(sets), 6)            # ~20 Hz
        f = sets[-1].split()
        self.assertEqual((f[3], float(f[4]), float(f[5]), f[6]), ("T", 30.0, 90.0, "1"))
        stamps = [int(m.split()[7]) for m in sets]
        self.assertTrue(all(b > a for a, b in zip(stamps, stamps[1:])))   # console time, rising
        self.assertAlmostEqual(self.link.angle, 12.5)
        self.assertAlmostEqual(self.link.error, 17.5)    # mount target 30 - actual 12.5
        self.assertGreater(self.link.rttMs, 0.0)
        self.assertEqual((self.link.mountState, self.link.rssi), ("TRACK", -42))

    def test_motor_flag_hold_and_disable(self):
        from v8.mount import Setpoint
        self.prefs.set("mountHost", "127.0.0.1")          # manual address, no beacon needed
        self.prefs.set("mountMotor", False)
        self.sp = Setpoint(False)
        self.prefs.set("mountEnabled", True)
        self.assertTrue(self._run(lambda: self.link.linked))
        self.assertIn(" H 0.000 0.000 0 ", self.fake.received[-1])
        self.prefs.set("mountEnabled", False)
        _pump(lambda: self.fake.poll() or False, 0.3)
        n = len(self.fake.received)
        self.assertEqual(self.fake.received[-1].split()[3], "H")   # one final hold on disable
        _pump(lambda: self.fake.poll() or False, 0.3)
        self.assertEqual(len(self.fake.received), n)                # then silence

    def test_jog_zero_and_link_loss(self):
        self.prefs.set("mountHost", "127.0.0.1")
        self.prefs.set("mountEnabled", True)
        self.assertTrue(self._run(lambda: self.link.linked))
        self.link.jog(-1.5)
        self.link.zero()
        self.assertTrue(self._run(lambda: any(" JOG " in m for m in self.fake.received)
                                  and any(" ZERO " in m for m in self.fake.received)))
        jog = next(m for m in self.fake.received if " JOG " in m)
        self.assertTrue(jog.endswith(" -1.500"))
        self.fake.reply = False
        self.assertTrue(self._run(lambda: self.link.state == "lost", 4.0))
        self.assertTrue(math.isnan(self.link.angleNow()))


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestMountSetpoint(unittest.TestCase):
    """The console commands what the PPI shows: beam azimuth minus site heading."""

    def setUp(self):
        _app()
        self.tmp = tempfile.TemporaryDirectory()
        self.c, _ = _console(self.tmp.name)
        self.c.prefs.set("siteHeading", 30.0)

    def tearDown(self):
        self.c.shutdown()
        self.tmp.cleanup()

    def _running(self, on):
        return mock.patch.object(type(self.c.session), "running", new_callable=mock.PropertyMock,
                                 return_value=on)

    def test_hold_while_stopped(self):
        with self._running(False):
            self.assertFalse(self.c._mount_setpoint().track)

    def test_rotate_follows_the_beam(self):
        self.c.prefs.set("ppiScan", "rotate")
        self.c.prefs.set("ppiPeriod", 4.0)
        with self._running(True), mock.patch.object(self.c.display, "scope_time",
                                                    return_value=10.5):
            sp = self.c._mount_setpoint()
            beam = self.c.beam_azimuth(10.5)
        self.assertTrue(sp.track)
        self.assertAlmostEqual(sp.speed, 90.0)
        self.assertAlmostEqual(sp.angle, (beam - 30.0) % 360.0)
        self.assertAlmostEqual(sp.angle, (90.0 * 10.5) % 360.0)

    def test_fixed_points_at_the_site_heading(self):
        self.c.prefs.set("ppiScan", "fixed")
        with self._running(True):
            sp = self.c._mount_setpoint()
        self.assertEqual((sp.track, sp.angle, sp.speed), (True, 0.0, 0.0))


# =============================================================================
# Translations (Qt Linguist catalogue in v8/translations)
# =============================================================================
_TS = Path(__file__).resolve().parent / "v8" / "translations" / "aeris10_ru.ts"
_PLACEHOLDER = __import__("re").compile(r"%\d|\{[^{}]*\}")


def _ts_messages(path):
    import xml.etree.ElementTree as ET
    out = []
    for ctx in ET.parse(path).getroot().iter("context"):
        name = ctx.findtext("name")
        for m in ctx.iter("message"):
            tr = m.find("translation")
            out.append((name, m.findtext("source"), tr.text or "", tr.get("type", "")))
    return out


class TestTranslationCatalogue(unittest.TestCase):
    def test_every_message_translated(self):
        msgs = _ts_messages(_TS)
        self.assertGreater(len(msgs), 500)
        todo = [(c, s) for c, s, t, typ in msgs if not t or typ in ("unfinished", "vanished",
                                                                       "obsolete")]
        self.assertEqual(todo, [])

    def test_placeholders_preserved(self):
        bad = [(c, s, t) for c, s, t, _ in _ts_messages(_TS)
               if sorted(_PLACEHOLDER.findall(s)) != sorted(_PLACEHOLDER.findall(t))]
        self.assertEqual(bad, [])

    def test_catalogue_matches_sources(self):
        """Re-extract with lupdate: no marked string may be missing from the .ts."""
        import shutil
        import subprocess
        exe = (shutil.which("pyside6-lupdate")
               or str(Path(sys.executable).parent / "pyside6-lupdate"))
        if not Path(exe).exists():
            self.skipTest("pyside6-lupdate not installed (pip install pyside6-essentials)")
        gui = Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory() as d:
            fresh = Path(d) / "fresh.ts"
            files = [str(p) for p in sorted((gui / "v8").glob("*.py"))]
            files += [str(p) for p in sorted((gui / "v8" / "qml").glob("*.qml"))]
            subprocess.run([exe, *files, "-ts", str(fresh)], check=True, capture_output=True)
            have = {(c, s) for c, s, _, _ in _ts_messages(_TS)}
            need = {(c, s) for c, s, _, _ in _ts_messages(fresh)}
        self.assertEqual(sorted(need - have), [], "run lupdate and translate the new strings")


@unittest.skipUnless(_pyqt6_available(), "PyQt6 not installed")
class TestTranslationsRuntime(unittest.TestCase):
    def setUp(self):
        from PyQt6.QtCore import QCoreApplication
        from v8.i18n import Translations
        self.app = _app()
        self.translate = QCoreApplication.translate
        self.tr = Translations(self.app)

    def tearDown(self):
        self.tr.apply("en")

    def test_compiled_catalogue_loads(self):
        self.assertEqual(self.tr.apply("ru"), "ru")
        self.assertEqual(self.translate("RadarConsole", "LIVE"), "РЛС")
        self.assertEqual(self.translate("Main", "Settings"), "Настройки")
        self.assertEqual(self.tr.apply("en"), "en")
        self.assertEqual(self.translate("RadarConsole", "LIVE"), "LIVE")

    def test_unknown_language_falls_back(self):
        from v8.i18n import resolve
        self.assertEqual(resolve("ru"), "ru")
        self.assertIn(resolve("xx"), ("en", "ru"))      # auto-detect: system language or English

    def test_backend_strings_follow_language(self):
        from v8.registers import BY_OPCODE, RegisterModel
        self.tr.apply("ru")
        spec = BY_OPCODE[Opcode.CFAR_ENABLE]
        self.assertEqual(spec.describe(1), "ВКЛ")
        self.assertEqual(BY_OPCODE[Opcode.LONG_CHIRP].describe(3000), "30.00 мкс")
        m = RegisterModel(lambda op, v: True)
        self.assertEqual(m.get(Opcode.RADAR_MODE)["label"], "Режим РЛС")
        self.assertEqual(m.groupTitle("WAVEFORM"), "ЗОНДИРУЮЩИЙ СИГНАЛ")
        self.tr.apply("en")
        self.assertEqual(m.get(Opcode.RADAR_MODE)["label"], "Radar mode")

    def test_console_switches_language(self):
        with tempfile.TemporaryDirectory() as d:
            c, _ = _console(d)
            c._i18n = self.tr
            calls = []
            c.set_retranslate(lambda: calls.append(1))
            c.setLanguage("ru")
            self.assertEqual((c.language, c.modeLabel("REPLAY"), calls), ("ru", "ВОСПР", [1]))
            self.assertEqual(c.prefs.get("language"), "ru")
            c.setLanguage("en")
            self.assertEqual(c.modeLabel("REPLAY"), "REPLAY")
            c.set_retranslate(None)
            c.shutdown()


if __name__ == "__main__":
    unittest.main()
