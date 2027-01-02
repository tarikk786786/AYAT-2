"""Native dashboard pure presentation contracts."""
import math
import unittest

from core.dashboard_view import finite_number, permission_summary, sphere_points, system_summary, _sphere_base


class DashboardViewTests(unittest.TestCase):
    def test_telemetry_unknown_stale_and_zero_are_distinct(self):
        self.assertIn("awaiting", system_summary({}, 10))
        self.assertIn("stale", system_summary({"sample_at": 1}, 10))
        sample = {"sample_at": 10, "cpu": 0, "mem": 25, "gpu": -1,
                  "disk": 75, "ayat_rss_mib": 123.4}
        self.assertEqual(system_summary(sample, 10),
                         "CPU 0%  ·  RAM 25%  ·  GPU N/A  ·  Disk 75%  ·  AYAT 123 MiB")
        self.assertIn("awaiting", system_summary({"sample_at": 11}, 10))
        self.assertIn("CPU N/A", system_summary({"sample_at": 10, "cpu": float("nan")}, 10))

    def test_permission_grants_never_claim_active_devices(self):
        self.assertEqual(permission_summary({}), "Permission state unavailable")
        self.assertIn("Emergency stop active", permission_summary({"emergency_stop_active": True}))
        result = permission_summary({"emergency_stop_active": False, "camera_enabled": True,
                                     "screen_capture_enabled": False, "location_monitoring_enabled": 1})
        self.assertEqual(result, "Camera allowed  ·  Screen blocked  ·  Location unknown  ·  Messages unknown")

    def test_number_validation(self):
        for v in (None, True, "12", float("nan"), float("inf"), 10**400):
            self.assertIsNone(finite_number(v))
        self.assertEqual(finite_number(0), 0.0)

    def test_cached_geometry_is_bounded_immutable_and_reactive(self):
        _sphere_base.cache_clear()
        first = sphere_points(240, 0.1, 0)
        second = sphere_points(240, 0.2, 0.5)
        self.assertNotEqual(first, second)
        self.assertEqual(len(first), 240)
        self.assertTrue(all(math.isclose(x*x+y*y+z*z, 1.0) for x,y,z in first))
        self.assertEqual(_sphere_base.cache_info().hits, 1)
        self.assertIsInstance(_sphere_base(240), tuple)
        self.assertEqual(len(sphere_points(900, 0, 0)), 320)
        self.assertEqual(len(sphere_points(0, 0, 0)), 12)
        for n in range(30, 70):
            sphere_points(n, 0, 0)
        self.assertLessEqual(_sphere_base.cache_info().currsize, 16)


class AdaptiveLayoutTests(unittest.TestCase):
    def test_companion_and_overview_fit(self):
        from core.dashboard_view import companion_strip_height, overview_columns
        self.assertEqual([overview_columns(w) for w in (180, 449, 450, 820, 1080, 1200)], [1, 1, 2, 2, 4, 4])
        self.assertEqual(companion_strip_height(580), 122)
        self.assertEqual(companion_strip_height(720), 180)
        self.assertEqual(companion_strip_height(1080), 270)
        self.assertEqual(companion_strip_height(2160), 280)
        self.assertEqual(companion_strip_height(100), 116)


class EarthResizeTests(unittest.TestCase):
    def test_compact_fixed_and_large_owner_resizable(self):
        from core.dashboard_view import companion_strip_limits
        self.assertEqual(companion_strip_limits(820, 580), (122, 122))
        self.assertEqual(companion_strip_limits(980, 700), (175, 329))
        self.assertEqual(companion_strip_limits(1920, 1080), (292, 508))
        self.assertEqual(companion_strip_limits(3840, 2160), (310, 620))
