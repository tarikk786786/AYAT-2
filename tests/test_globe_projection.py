"""Offline Earth projection and resource bounds (no network or Qt required)."""
import unittest
import hashlib
from pathlib import Path

import numpy as np
from core.globe_projection import globe_frame, render_globe, texture, view_angles, TEXTURE_PATH


class EarthProjectionTests(unittest.TestCase):
    def tearDown(self):
        globe_frame.cache_clear()

    def test_texture_integrity_and_geometry(self):
        self.assertEqual(texture().shape, (512, 1024, 3))
        self.assertFalse(texture().flags.writeable)
        self.assertEqual(hashlib.sha256(Path(TEXTURE_PATH).read_bytes()).hexdigest(),
                         "a719997a489fc0371618be4f5c3f60219bcaf1050bcde734915dcf1151f5e99c")
        data = globe_frame(128, *view_angles(0))
        px = np.frombuffer(data, dtype=np.uint8).reshape(128, 128, 4)
        self.assertEqual(px[0, 0, 3], 0)
        self.assertEqual(tuple(px[0, 0, :3]), (0, 0, 0))
        self.assertEqual(px[64, 64, 3], 255)
        self.assertGreater(np.std(px[30:90, 30:90, :3]), 10)

    def test_rotation_and_bounded_cache(self):
        self.assertNotEqual(globe_frame(192, 84, 18), globe_frame(192, 174, 18))
        for angle in range(0, 360, 10):
            globe_frame(128, angle, 18)
        self.assertLessEqual(globe_frame.cache_info().currsize, 6)
        self.assertEqual(view_angles(0, 370, 100), (9, 78))
        self.assertEqual(view_angles(0, float("nan"), 0), (81, 18))

    def test_command_center_surface_styles(self):
        natural, silver, cyan = (globe_frame(128, 84, 18, style)
                                 for style in ("natural", "silver", "cyan"))
        self.assertNotEqual(natural, silver)
        self.assertNotEqual(silver, cyan)
        for data in (silver, cyan):
            px = np.frombuffer(data, dtype=np.uint8).reshape(128, 128, 4)
            self.assertEqual(tuple(px[0, 0]), (0, 0, 0, 0))
            self.assertEqual(px[64, 64, 3], 255)
            self.assertGreater(np.std(px[25:100, 25:100, :3]), 5)
        px = np.frombuffer(cyan, dtype=np.uint8).reshape(128, 128, 4)
        self.assertGreater(px[30:90,30:90,2].mean(), px[30:90,30:90,0].mean())
        with self.assertRaises(ValueError):
            globe_frame(128, 84, 18, "unknown")

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            render_globe(texture(), 1024, 10, 20)
        with self.assertRaises(ValueError):
            render_globe(np.zeros((2, 2, 3), dtype=np.uint8), 128, 10, 20)
