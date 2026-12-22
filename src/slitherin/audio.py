"""Procedural audio synthesis using NumPy + Pygame mixer (zero external asset files)."""

from __future__ import annotations

import logging
import threading

import numpy as np
import pygame

from .music import SAMPLE_RATE, build_theme_track

logger = logging.getLogger(__name__)

MUSIC_VOLUME = 0.30

# Pentatonic frequencies (warm, musical, never harsh on combos!)
PENTATONIC_HZ = (
    392.00,  # G4
    440.00,  # A4
    493.88,  # B4
    587.33,  # D5
    659.25,  # E5
    783.99,  # G5
    880.00,  # A5
    987.77,  # B5
)


class SoundEngine:
    """Synthesizes warm, tactile arcade SFX in memory."""

    def __init__(self, enabled: bool = True, initial_theme: str | None = None) -> None:
        self.enabled = enabled
        self.available = False
        self._sounds: dict[str, pygame.mixer.Sound] = {}
        self._combo_sounds: list[pygame.mixer.Sound] = []

        # Background music crossfade state (two dedicated reserved channels)
        self._music_waves: dict[str, np.ndarray] = {}
        self._music_waves_lock = threading.Lock()
        self._music_sounds: dict[str, pygame.mixer.Sound] = {}
        self._music_channels: list[pygame.mixer.Channel] = []
        self._slot_theme: list[str | None] = [None, None]
        self._slot_gain: list[float] = [0.0, 0.0]
        self._active_slot = 0
        self._active_theme: str | None = None
        self._duck = 1.0
        self._target_duck = 1.0

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=1024)
            pygame.mixer.set_num_channels(14)
            pygame.mixer.set_reserved(2)
            self._music_channels = [pygame.mixer.Channel(0), pygame.mixer.Channel(1)]
            self.available = True
        except pygame.error as exc:
            logger.warning("Audio mixer initialization failed: %s", exc)
            self.available = False
            return

        try:
            self._build_all()
        except Exception as exc:
            logger.warning("SFX synthesis failed (music may still play): %s", exc)

        if initial_theme is not None:
            try:
                self.set_theme(initial_theme)
            except Exception as exc:
                logger.warning("Initial music theme '%s' failed to start: %s", initial_theme, exc)

    def _to_sound(self, mono_wave: np.ndarray, volume: float = 1.0) -> pygame.mixer.Sound:
        clipped = np.clip(mono_wave * volume, -0.98, 0.98)
        pcm = (clipped * 32767.0).astype(np.int16)
        stereo = np.column_stack((pcm, pcm))
        return pygame.mixer.Sound(buffer=np.ascontiguousarray(stereo))

    def _stereo_to_sound(self, stereo_wave: np.ndarray) -> pygame.mixer.Sound:
        clipped = np.clip(stereo_wave, -0.98, 0.98)
        pcm = (clipped * 32767.0).astype(np.int16)
        return pygame.mixer.Sound(buffer=np.ascontiguousarray(pcm))

    def preload_themes(self, theme_ids: tuple[str, ...]) -> None:
        """Synthesize remaining theme waveforms in a daemon thread (zero SDL calls)."""
        if not self.available:
            return
        with self._music_waves_lock:
            missing = [
                tid for tid in theme_ids
                if tid not in self._music_sounds and tid not in self._music_waves
            ]
        if not missing:
            return

        def _worker() -> None:
            for tid in missing:
                wave = build_theme_track(tid, sample_rate=SAMPLE_RATE)
                with self._music_waves_lock:
                    if tid not in self._music_waves and tid not in self._music_sounds:
                        self._music_waves[tid] = wave

        threading.Thread(target=_worker, name="slitherin-music-prewarm", daemon=True).start()

    def _get_music_sound(self, theme_id: str) -> pygame.mixer.Sound:
        snd = self._music_sounds.get(theme_id)
        if snd is None:
            with self._music_waves_lock:
                wave = self._music_waves.pop(theme_id, None)
            if wave is None:
                wave = build_theme_track(theme_id, sample_rate=SAMPLE_RATE)
            snd = self._stereo_to_sound(wave)
            with self._music_waves_lock:
                self._music_sounds[theme_id] = snd
                self._music_waves.pop(theme_id, None)
        return snd

    def set_theme(self, theme_id: str) -> None:
        """Crossfade seamlessly to the cozy synth loop matching theme_id."""
        if theme_id == self._active_theme:
            return
        self._active_theme = theme_id
        if not self.available or len(self._music_channels) < 2:
            return
        try:
            other_slot = 1 - self._active_slot
            # Reuse the other slot if it is still fading out the requested theme
            if self._slot_theme[other_slot] == theme_id and self._music_channels[other_slot].get_busy():
                self._active_slot = other_slot
                return

            snd = self._get_music_sound(theme_id)
            target_slot = other_slot
            ch = self._music_channels[target_slot]
            ch.stop()
            ch.set_volume(0.0)
            ch.play(snd, loops=-1)
            self._slot_theme[target_slot] = theme_id
            self._slot_gain[target_slot] = 0.0
            self._active_slot = target_slot
        except pygame.error:
            pass

    def set_duck(self, factor: float) -> None:
        """Smoothly adjust relative music level (e.g. duck on pause/game over)."""
        self._target_duck = max(0.0, min(1.0, factor))

    def update(self, dt: float) -> None:
        """Advance smooth music crossfades, mute ramps, and state ducking."""
        if not self.available or len(self._music_channels) < 2:
            return
        # Smooth ducking ramp
        duck_step = min(1.0, dt * 3.0)
        self._duck += (self._target_duck - self._duck) * duck_step

        fade_speed = 1.15 if self.enabled else 3.2
        try:
            for i in range(2):
                ch = self._music_channels[i]
                want = 1.0 if (i == self._active_slot and self.enabled) else 0.0
                if self._slot_gain[i] < want:
                    self._slot_gain[i] = min(want, self._slot_gain[i] + dt * fade_speed)
                elif self._slot_gain[i] > want:
                    self._slot_gain[i] = max(want, self._slot_gain[i] - dt * fade_speed)

                if self._slot_gain[i] <= 0.001 and want == 0.0 and i != self._active_slot:
                    if ch.get_busy():
                        ch.stop()
                elif i == self._active_slot and self.enabled and not ch.get_busy() and self._active_theme:
                    snd = self._get_music_sound(self._active_theme)
                    ch.play(snd, loops=-1)
                    self._slot_theme[i] = self._active_theme

                ch.set_volume(MUSIC_VOLUME * self._slot_gain[i] * self._duck)
        except pygame.error:
            pass

    def _env_ad(self, n: int, attack_frac: float = 0.04, decay_pow: float = 2.0) -> np.ndarray:
        a = max(1, int(n * attack_frac))
        env = np.empty(n, dtype=np.float32)
        env[:a] = np.linspace(0.0, 1.0, a, dtype=np.float32)
        rem = n - a
        env[a:] = np.linspace(1.0, 0.0, rem, dtype=np.float32) ** decay_pow
        return env

    def _make_eat_chime(self, base_freq: float) -> pygame.mixer.Sound:
        # Soft crunchy pop + warm harmonic chime
        dur = 0.16
        n = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        # Subtle upward pitch chirp for juicy bite feel
        f_glide = base_freq * (1.0 + 0.16 * np.exp(-t * 28.0))
        phase = 2.0 * np.pi * np.cumsum(f_glide) / SAMPLE_RATE
        tone = 0.65 * np.sin(phase) + 0.25 * np.sin(2.0 * phase) + 0.10 * np.sin(3.0 * phase)
        # Crisp tiny bite pop in first 18ms
        pop_len = int(SAMPLE_RATE * 0.018)
        rng = np.random.default_rng(42)
        noise = np.zeros(n, dtype=np.float32)
        noise[:pop_len] = rng.uniform(-1.0, 1.0, pop_len) * np.linspace(1.0, 0.0, pop_len) ** 2.2
        env = self._env_ad(n, attack_frac=0.025, decay_pow=2.1)
        return self._to_sound(tone * env * 0.55 + noise * 0.14, volume=0.72)

    def _make_golden(self) -> pygame.mixer.Sound:
        notes = (587.33, 783.99, 987.77, 1174.66)
        parts: list[np.ndarray] = []
        for idx, f in enumerate(notes):
            dur = 0.065 if idx < 3 else 0.28
            n = int(SAMPLE_RATE * dur)
            t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
            w = 0.72 * np.sin(2 * np.pi * f * t) + 0.28 * np.sin(2 * np.pi * f * 2 * t)
            parts.append(w * self._env_ad(n, 0.04, 1.8 if idx == 3 else 1.2))
        return self._to_sound(np.concatenate(parts) * 0.45, volume=0.8)

    def _make_powerup(self) -> pygame.mixer.Sound:
        dur = 0.34
        n = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        freqs = np.geomspace(340.0, 1020.0, n).astype(np.float32)
        phase = 2.0 * np.pi * np.cumsum(freqs) / SAMPLE_RATE
        shimmer = np.sin(phase) * 0.65 + np.sin(phase * 1.5) * 0.25 + np.sin(phase * 2.0) * 0.1
        env = self._env_ad(n, 0.06, 1.5)
        return self._to_sound(shimmer * env * 0.42, volume=0.75)

    def _make_portal(self) -> pygame.mixer.Sound:
        dur = 0.26
        n = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        f = 240.0 + 480.0 * np.sin(np.pi * t / dur)
        phase = 2.0 * np.pi * np.cumsum(f) / SAMPLE_RATE
        w = np.sin(phase) * 0.65 + np.sin(phase * 2.02) * 0.2
        env = self._env_ad(n, 0.14, 1.4)
        return self._to_sound(w * env * 0.38, volume=0.75)

    def _make_turn(self) -> pygame.mixer.Sound:
        dur = 0.028
        n = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        w = np.sin(2.0 * np.pi * np.linspace(210, 150, n) * t)
        env = self._env_ad(n, 0.08, 2.5)
        return self._to_sound(w * env * 0.14, volume=0.55)

    def _make_near_miss(self) -> pygame.mixer.Sound:
        dur = 0.055
        n = int(SAMPLE_RATE * dur)
        rng = np.random.default_rng(7)
        noise = rng.uniform(-1.0, 1.0, n).astype(np.float32)
        # Simple smoothing low-pass feel
        kernel = np.ones(6, dtype=np.float32) / 6.0
        smooth = np.convolve(noise, kernel, mode="same")
        env = self._env_ad(n, 0.2, 2.0)
        return self._to_sound(smooth * env * 0.22, volume=0.45)

    def _make_shield_break(self) -> pygame.mixer.Sound:
        dur = 0.28
        n = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        rng = np.random.default_rng(99)
        noise = rng.uniform(-1.0, 1.0, n).astype(np.float32)
        glass = np.sin(2 * np.pi * 1240 * t) * 0.4 + np.sin(2 * np.pi * 1860 * t) * 0.3
        thump = np.sin(2 * np.pi * np.geomspace(190, 58, n) * t) * 0.6
        env = self._env_ad(n, 0.02, 2.1)
        return self._to_sound((glass * 0.5 + noise * 0.35 + thump * 0.45) * env * 0.5, volume=0.8)

    def _make_wall_spawn(self) -> pygame.mixer.Sound:
        dur = 0.11
        n = int(SAMPLE_RATE * dur)
        f = np.geomspace(165.0, 72.0, n).astype(np.float32)
        phase = 2.0 * np.pi * np.cumsum(f) / SAMPLE_RATE
        env = self._env_ad(n, 0.05, 2.4)
        return self._to_sound(np.sin(phase) * env * 0.32, volume=0.65)

    def _make_cursed(self) -> pygame.mixer.Sound:
        dur = 0.30
        n = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        f = np.geomspace(270.0, 96.0, n).astype(np.float32) * (1.0 + 0.04 * np.sin(2.0 * np.pi * 22.0 * t))
        phase = 2.0 * np.pi * np.cumsum(f) / SAMPLE_RATE
        # Slightly hollow uneasy fifth/tritone undertone
        w = 0.58 * np.sin(phase) + 0.28 * np.sin(phase * 1.414) + 0.18 * np.tanh(1.8 * np.sin(phase * 0.5))
        env = self._env_ad(n, 0.04, 1.8)
        return self._to_sound(w * env * 0.42, volume=0.72)

    def _make_shrink(self) -> pygame.mixer.Sound:
        notes = (880.0, 659.25, 523.25)
        parts: list[np.ndarray] = []
        for idx, f in enumerate(notes):
            dur = 0.065 if idx < 2 else 0.20
            n = int(SAMPLE_RATE * dur)
            t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
            w = 0.75 * np.sin(2.0 * np.pi * f * t) + 0.25 * np.sin(2.0 * np.pi * f * 2.0 * t)
            parts.append(w * self._env_ad(n, 0.05, 1.9))
        return self._to_sound(np.concatenate(parts) * 0.38, volume=0.72)

    def _make_die(self) -> pygame.mixer.Sound:
        dur = 0.42
        n = int(SAMPLE_RATE * dur)
        f = np.geomspace(340.0, 62.0, n).astype(np.float32)
        phase = 2.0 * np.pi * np.cumsum(f) / SAMPLE_RATE
        w = 0.62 * np.sin(phase) + 0.28 * np.tanh(2.2 * np.sin(phase))
        rng = np.random.default_rng(13)
        noise = rng.uniform(-1.0, 1.0, n).astype(np.float32) * np.exp(-np.linspace(0, 14, n))
        env = self._env_ad(n, 0.02, 1.6)
        return self._to_sound((w * 0.72 + noise * 0.28) * env * 0.52, volume=0.82)

    def _make_new_best(self) -> pygame.mixer.Sound:
        notes = (523.25, 659.25, 783.99, 1046.50)
        dur_note = 0.09
        chunks: list[np.ndarray] = []
        for i, f in enumerate(notes):
            dur = dur_note if i < 3 else 0.35
            n = int(SAMPLE_RATE * dur)
            t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
            w = 0.65 * np.sin(2 * np.pi * f * t) + 0.25 * np.sin(2 * np.pi * f * 1.5 * t)
            chunks.append(w * self._env_ad(n, 0.04, 1.7))
        return self._to_sound(np.concatenate(chunks) * 0.42, volume=0.78)

    def _make_click(self) -> pygame.mixer.Sound:
        dur = 0.036
        n = int(SAMPLE_RATE * dur)
        t = np.linspace(0, dur, n, endpoint=False, dtype=np.float32)
        w = np.sin(2 * np.pi * 660 * t) * self._env_ad(n, 0.05, 2.8)
        return self._to_sound(w * 0.24, volume=0.6)

    def _build_all(self) -> None:
        self._combo_sounds = [self._make_eat_chime(f) for f in PENTATONIC_HZ]
        self._sounds = {
            "golden": self._make_golden(),
            "powerup": self._make_powerup(),
            "portal": self._make_portal(),
            "turn": self._make_turn(),
            "near_miss": self._make_near_miss(),
            "shield_break": self._make_shield_break(),
            "wall_spawn": self._make_wall_spawn(),
            "cursed": self._make_cursed(),
            "shrink": self._make_shrink(),
            "die": self._make_die(),
            "new_best": self._make_new_best(),
            "click": self._make_click(),
        }

    def toggle(self) -> bool:
        self.enabled = not self.enabled
        return self.enabled

    def play(self, name: str, combo: int = 1) -> None:
        if not self.enabled or not self.available:
            return
        try:
            if name == "eat":
                idx = max(0, min(len(self._combo_sounds) - 1, combo - 1))
                self._combo_sounds[idx].play()
                return
            snd = self._sounds.get(name)
            if snd is not None:
                snd.play()
        except pygame.error:
            pass
