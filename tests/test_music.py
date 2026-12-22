"""Unit tests for procedural cozy synth background music."""

from __future__ import annotations

import os
import unittest

import numpy as np

from slitherin.music import SAMPLE_RATE, build_theme_track


class TestProceduralMusic(unittest.TestCase):
    def test_all_themes_are_seamless_balanced_stereo(self) -> None:
        waves = {}
        theme_ids = ("botanical", "synth", "obsidian", "sakura", "arctic", "sunset")
        for theme_id in theme_ids:
            wave = build_theme_track(theme_id, sample_rate=22050)
            waves[theme_id] = wave

            self.assertEqual(wave.ndim, 2)
            self.assertEqual(wave.shape[1], 2)
            self.assertEqual(wave.dtype, np.float32)
            self.assertGreater(wave.shape[0] / 22050.0, 18.0)
            self.assertTrue(np.all(np.isfinite(wave)))

            rms = float(np.sqrt(np.mean(wave * wave)))
            peak = float(np.max(np.abs(wave)))
            dc = float(np.max(np.abs(wave.mean(axis=0))))
            seam = float(np.max(np.abs(wave[0] - wave[-1])))
            typ_step = float(np.percentile(np.abs(np.diff(wave, axis=0)), 95))
            lr_diff = float(np.sqrt(np.mean((wave[:, 0] - wave[:, 1]) ** 2)))

            self.assertAlmostEqual(rms, 0.14, delta=0.025)
            self.assertLessEqual(peak, 0.88)
            self.assertLess(dc, 0.005)
            self.assertLess(seam, typ_step)
            self.assertGreater(lr_diff, 0.02)

        # Ensure each theme has its own distinct arrangement/length
        lengths = {tid: w.shape[0] for tid, w in waves.items()}
        self.assertEqual(len(set(lengths.values())), len(theme_ids))

    def test_44k_upsample_shape_and_fallback(self) -> None:
        w22 = build_theme_track("botanical", sample_rate=22050)
        w44 = build_theme_track("botanical", sample_rate=SAMPLE_RATE)
        self.assertEqual(w44.shape, (w22.shape[0] * 2, 2))
        self.assertEqual(w44.dtype, np.float32)

        fallback = build_theme_track("unknown-theme", sample_rate=22050)
        np.testing.assert_allclose(fallback, w22, atol=1e-6)

    def test_sound_engine_crossfade_and_duck(self) -> None:
        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        import pygame
        from slitherin.audio import SoundEngine

        from slitherin.audio import SoundEngine

        pygame.init()
        try:
            se = SoundEngine(enabled=True, initial_theme="botanical")
            if not se.available:
                self.skipTest("SDL mixer unavailable in this environment")
            self.assertEqual(se._active_theme, "botanical")
            se.set_duck(0.5)
            for _ in range(60):
                se.update(1.0 / 60.0)
            self.assertAlmostEqual(se._slot_gain[se._active_slot], 1.0, places=2)
            self.assertLess(se._duck, 0.65)

            se.set_theme("synth")
            self.assertEqual(se._active_theme, "synth")
            for _ in range(90):
                se.update(1.0 / 60.0)
            self.assertAlmostEqual(se._slot_gain[se._active_slot], 1.0, places=2)
            self.assertAlmostEqual(se._slot_gain[1 - se._active_slot], 0.0, places=2)

            se.toggle()
            for _ in range(60):
                se.update(1.0 / 60.0)
            self.assertAlmostEqual(se._slot_gain[se._active_slot], 0.0, places=2)
        finally:
            pygame.quit()

    def test_audio_init_isolates_music_failure_from_sfx(self) -> None:
        import os
        from unittest.mock import patch

        import pygame
        from slitherin.audio import SoundEngine

        os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        pygame.init()
        try:
            with patch.object(SoundEngine, "set_theme", side_effect=RuntimeError("boom")):
                se = SoundEngine(enabled=True, initial_theme="botanical")
            self.assertTrue(se.available)
            self.assertIn("golden", se._sounds)
            self.assertIn("click", se._sounds)
        finally:
            pygame.quit()


if __name__ == "__main__":
    unittest.main()
