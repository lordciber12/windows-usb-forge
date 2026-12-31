import unittest

from windows_usb_forge.gui import anim


class EasingTests(unittest.TestCase):
    def test_endpoints_and_clamp(self):
        for fn in anim.EASINGS.values():
            self.assertAlmostEqual(fn(0), 0.0)
            self.assertAlmostEqual(fn(1), 1.0)
            self.assertAlmostEqual(fn(-5), 0.0)
            self.assertAlmostEqual(fn(7), 1.0)

    def test_monotonic(self):
        for fn in anim.EASINGS.values():
            vals = [fn(i / 100.0) for i in range(101)]
            self.assertEqual(vals, sorted(vals))

    def test_in_out_symmetry_and_midpoint(self):
        f = anim.ease_in_out_cubic
        self.assertAlmostEqual(f(0.5), 0.5)
        self.assertAlmostEqual(f(0.2) + f(0.8), 1.0)
        self.assertLess(f(0.1), 0.1)      # starts slow
        self.assertGreater(anim.ease_out_cubic(0.1), 0.1)  # starts fast


class BlendTests(unittest.TestCase):
    def test_hex_roundtrip(self):
        self.assertEqual(anim.hex_to_rgb("#2d8cff"), (45, 140, 255))
        self.assertEqual(anim.hex_to_rgb("#fff"), (255, 255, 255))
        self.assertEqual(anim.rgb_to_hex((45, 140, 255)), "#2d8cff")
        with self.assertRaises(ValueError):
            anim.hex_to_rgb("#12")

    def test_blend(self):
        self.assertEqual(anim.blend("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(anim.blend("#000000", "#ffffff", 1), "#ffffff")
        self.assertEqual(anim.blend("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(anim.blend("#102030", "#102030", 0.37), "#102030")
        self.assertEqual(anim.blend("#000000", "#ffffff", 9), "#ffffff")
        self.assertEqual(anim.blend("#000000", "#ffffff", -9), "#000000")


class TweenTests(unittest.TestCase):
    def test_tween_values(self):
        tw = anim.Tween(10, 20, 2.0, anim.linear, t0=100.0)
        self.assertEqual(tw.value(100.0), 10)
        self.assertEqual(tw.value(101.0), 15)
        self.assertEqual(tw.value(500.0), 20)
        self.assertFalse(tw.done(101.0))
        self.assertTrue(tw.done(102.0))

    def test_zero_duration_and_retarget(self):
        self.assertTrue(anim.Tween(0, 1, 0).done(0))
        tw = anim.Tween(0, 10, 1.0, anim.linear, t0=0.0)
        tw.retarget(0, 0.5)
        self.assertEqual(tw.start, 5)
        self.assertEqual(tw.value(0.5), 5)
        self.assertEqual(tw.value(1.5), 0)

    def test_approach(self):
        v = 0.0
        for _ in range(200):
            nv = anim.approach(v, 1.0, 0.016)
            self.assertGreaterEqual(nv, v)
            self.assertLessEqual(nv, 1.0)
            v = nv
        self.assertEqual(v, 1.0)
        self.assertEqual(anim.approach(0.3, 1.0, 0), 0.3)
        self.assertAlmostEqual(anim.approach(0, 1, 0.5, 2.0), 1 - 2.718281828459045 ** -1, places=6)


if __name__ == "__main__":
    unittest.main()
