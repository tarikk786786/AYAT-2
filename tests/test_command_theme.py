"""Distinct color roles and readable command-center palettes."""
import unittest
from core.command_theme import PRESETS, OBSIDIAN, ATLAS, SAND, globe_style


class CommandThemeTests(unittest.TestCase):
    def test_presets_are_complete_and_distinct(self):
        for name, palette in PRESETS.items():
            self.assertEqual(palette["PRI"], name)
            self.assertEqual(set(palette), set(PRESETS[SAND]))
            self.assertEqual(len(set(palette.values())), len(palette))
            self.assertTrue(all(len(c) == 7 and int(c[1:], 16) >= 0 for c in palette.values()))
        self.assertEqual(globe_style(OBSIDIAN), "silver")
        self.assertEqual(globe_style(ATLAS), "cyan")
        self.assertEqual(globe_style(SAND), "natural")

    def test_text_contrast(self):
        def luminance(h):
            vals = [int(h[i:i+2], 16)/255 for i in (1,3,5)]
            vals = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in vals]
            return sum(a*b for a,b in zip(vals,(.2126,.7152,.0722)))
        for palette in PRESETS.values():
            for fg in ("TEXT", "TEXT_DIM", "WHITE", "PRI"):
                for bg in ("BG", "PANEL", "PANEL2"):
                    a,b = sorted((luminance(palette[fg]), luminance(palette[bg])))
                    self.assertGreaterEqual((b+.05)/(a+.05), 4.5, (fg,bg,palette["PRI"]))
