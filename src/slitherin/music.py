"""Procedural cozy synth background music synthesis (pure NumPy, zero assets).

Each theme has its own meter, groove, musical mode, signature instruments,
memorable short motif, room space, and subtle cozy atmosphere bed. Every loop
wraps circularly across the boundary for click-free seamless playback.
"""

from __future__ import annotations

import numpy as np

SAMPLE_RATE = 44100


def _midi_to_hz(note: float) -> float:
    return 440.0 * (2.0 ** ((note - 69.0) / 12.0))


def _pan_gains(pan: float) -> tuple[float, float]:
    """Equal-power stereo panning for pan in [-1.0, 1.0]."""
    angle = (float(np.clip(pan, -1.0, 1.0)) + 1.0) * (np.pi * 0.25)
    return float(np.cos(angle)), float(np.sin(angle))


def _place_circular(buf: np.ndarray, start_idx: int, chunk: np.ndarray) -> None:
    """Add a stereo chunk (m, 2) into loop buffer (n, 2) with modulo wrap."""
    n = buf.shape[0]
    m = chunk.shape[0]
    if m == 0 or n == 0:
        return
    start = start_idx % n
    end = start + m
    if end <= n:
        buf[start:end] += chunk
    else:
        first = n - start
        buf[start:] += chunk[:first]
        rem = m - first
        if rem <= n:
            buf[:rem] += chunk[first:]
        else:
            idx = np.arange(first, m) % n
            np.add.at(buf, idx, chunk[first:])


def _smooth_length(target: int) -> int:
    """Pick an even 5-smooth length within ~0.5% of target for blazing FFTs."""
    best = target
    best_diff = target
    lo = int(target * 0.995)
    hi = int(target * 1.02) + 64
    p2 = 2
    while p2 <= hi:
        p3 = p2
        while p3 <= hi:
            p5 = p3
            while p5 < lo:
                p5 *= 5
            if lo <= p5 <= hi and abs(p5 - target) < best_diff:
                best = p5
                best_diff = abs(p5 - target)
            p3 *= 3
        p2 *= 2
    return best


def _upsample_2x_circular(stereo: np.ndarray) -> np.ndarray:
    """Seamless 2x linear upsampling preserving exact loop continuity."""
    n = stereo.shape[0]
    out = np.empty((n * 2, 2), dtype=np.float32)
    out[0::2] = stereo
    out[1::2] = 0.5 * (stereo + np.roll(stereo, -1, axis=0))
    return out


def _fft_bandpass_circular(stereo: np.ndarray, low_hz: float, high_hz: float, sr: int, order: float = 2.5) -> np.ndarray:
    """Smooth loop-seamless band-pass filter."""
    n = stereo.shape[0]
    freqs = np.fft.rfftfreq(n, d=1.0 / sr).astype(np.float32)
    hp = 1.0 - (1.0 / np.sqrt(1.0 + (freqs / max(20.0, low_hz)) ** (2.0 * order)))
    lp = 1.0 / np.sqrt(1.0 + (freqs / max(80.0, high_hz)) ** (2.0 * order))
    response = (hp * lp).astype(np.float32)
    out = np.empty_like(stereo)
    for ch in range(2):
        spec = np.fft.rfft(stereo[:, ch])
        out[:, ch] = np.fft.irfft(spec * response, n=n).astype(np.float32)
    return out


def _apply_circular_shimmer(
    stereo: np.ndarray,
    sr: int,
    taps: tuple[tuple[float, float, bool], ...],
    wet: float,
    low_hz: float = 260.0,
    high_hz: float = 4000.0,
) -> np.ndarray:
    """Circular stereo ping-pong delay/reverb tail that wraps seamlessly."""
    reverb = np.zeros_like(stereo)
    for delay_sec, gain, swap in taps:
        shift = int(round(delay_sec * sr))
        delayed = np.roll(stereo, shift, axis=0)
        if swap:
            delayed = delayed[:, ::-1]
        reverb += delayed * gain
    reverb = _fft_bandpass_circular(reverb, low_hz=low_hz, high_hz=high_hz, sr=sr, order=2.0)
    return stereo + reverb * wet


def _bandlimited_warm_osc(
    phase: np.ndarray,
    num_harmonics: int,
    rolloff: float,
    odd_only: bool = False,
) -> np.ndarray:
    wave = np.zeros_like(phase, dtype=np.float32)
    norm = 0.0
    for h in range(1, num_harmonics + 1):
        if odd_only and (h % 2 == 0):
            continue
        amp = 1.0 / (h ** rolloff)
        wave += amp * np.sin(h * phase)
        norm += amp
    if norm > 0.0:
        wave /= norm
    return wave


# ---------------------------------------------------------------------------
# Expressive instrument voices
# ---------------------------------------------------------------------------

def _pad_chord_chunk(
    midi_notes: tuple[int, ...],
    dur_sec: float,
    sr: int,
    amp: float,
    rolloff: float = 1.5,
    num_harmonics: int = 6,
    detune_cents: float = 9.0,
    attack_sec: float = 1.0,
    release_sec: float = 1.5,
    drift_hz: float = 0.16,
    odd_only: bool = False,
) -> np.ndarray:
    """Lush detuned analog pad chord with gentle stereo width and tape drift."""
    total_sec = dur_sec + release_sec
    n = int(round(total_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr

    env = np.ones(n, dtype=np.float32)
    a_n = min(n, max(1, int(round(attack_sec * sr))))
    r_n = min(n, max(1, int(round(release_sec * sr))))
    env[:a_n] = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, a_n, dtype=np.float32))
    env[n - r_n:] *= 0.5 + 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, r_n, dtype=np.float32))
    env *= 0.88 + 0.12 * np.sin(2.0 * np.pi * 0.22 * t)

    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    det_ratio = 2.0 ** (detune_cents / 1200.0)
    per_voice = amp / max(1.0, np.sqrt(len(midi_notes)))

    for i, m in enumerate(midi_notes):
        base_f = _midi_to_hz(m)
        phase_offset = i * 1.13
        drift_l = 1.0 + 0.0014 * np.sin(2.0 * np.pi * drift_hz * t + phase_offset)
        drift_r = 1.0 + 0.0014 * np.sin(2.0 * np.pi * (drift_hz * 1.13) * t + phase_offset + 1.7)
        pl = 2.0 * np.pi * np.cumsum(base_f * det_ratio * drift_l, dtype=np.float32) / sr + i * 0.7
        pr = 2.0 * np.pi * np.cumsum((base_f / det_ratio) * drift_r, dtype=np.float32) / sr + i * 1.9
        pan = -0.46 + 0.92 * (i / max(1, len(midi_notes) - 1))
        gl, gr = _pan_gains(pan)
        wl = _bandlimited_warm_osc(pl, num_harmonics=num_harmonics, rolloff=rolloff, odd_only=odd_only)
        wr = _bandlimited_warm_osc(pr, num_harmonics=num_harmonics, rolloff=rolloff, odd_only=odd_only)
        left += (0.72 * wl + 0.28 * wr) * gl * per_voice
        right += (0.72 * wr + 0.28 * wl) * gr * per_voice

    return np.column_stack((left * env, right * env))


def _flute_note(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
    breath_amt: float = 0.14,
    vibrato_hz: float = 4.6,
    vibrato_depth: float = 0.0045,
    rng: np.random.Generator | None = None,
) -> np.ndarray:
    """Breathy cozy flute / shakuhachi lead with delayed vibrato and air puff."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)

    # Organic vibrato fades in gently after attack
    vib_env = np.clip((t - 0.12) / 0.30, 0.0, 1.0)
    f_inst = f * (1.0 + vibrato_depth * vib_env * np.sin(2.0 * np.pi * vibrato_hz * t))
    phase = 2.0 * np.pi * np.cumsum(f_inst, dtype=np.float32) / sr

    body = 0.78 * np.sin(phase) + 0.17 * np.sin(2.0 * phase) + 0.05 * np.sin(3.0 * phase)

    # Subtle airy breath noise (stronger on attack)
    gen = rng if rng is not None else np.random.default_rng(17)
    noise = gen.normal(0.0, 0.45, n).astype(np.float32)
    kernel = np.hanning(11).astype(np.float32)
    kernel /= kernel.sum()
    breath = np.convolve(noise, kernel, mode="same") * (0.45 + 0.55 * np.exp(-t * 9.0))

    atk_n = min(n // 2, max(1, int(round(min(0.11, dur_sec * 0.25) * sr))))
    rel_n = min(n // 2, max(1, int(round(min(0.18, dur_sec * 0.35) * sr))))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    env[n - rel_n:] *= 0.5 + 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, rel_n, dtype=np.float32))

    mono = (body + breath * breath_amt) * env * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


def _nylon_pluck(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
) -> np.ndarray:
    """Warm acoustic nylon guitar / garden harp pluck."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    phase = 2.0 * np.pi * f * t

    w = (
        0.62 * np.sin(phase) * np.exp(-t * 2.7)
        + 0.28 * np.sin(2.0 * phase) * np.exp(-t * 4.8)
        + 0.14 * np.sin(3.0 * phase) * np.exp(-t * 8.2)
        + 0.07 * np.sin(4.0 * phase) * np.exp(-t * 14.0)
    )
    atk_n = max(1, int(round(0.005 * sr)))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
    rel_n = min(n // 2, max(1, int(round(0.06 * sr))))
    env[n - rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32)
    mono = w * env * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


def _vibes_note(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
    motor_hz: float = 4.2,
) -> np.ndarray:
    """Sunny warm vibraphone mallet tone with gentle motor shimmer."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    phase = 2.0 * np.pi * f * t

    # Vibraphone has a clean fundamental + quiet fast-decaying 4th partial
    w = 0.86 * np.sin(phase) * np.exp(-t * 1.45) + 0.12 * np.sin(4.0 * phase) * np.exp(-t * 11.0)
    motor = 0.80 + 0.20 * np.sin(2.0 * np.pi * motor_hz * t)
    atk_n = max(1, int(round(0.009 * sr)))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = np.sin(0.5 * np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    rel_n = min(n // 2, max(1, int(round(0.14 * sr))))
    env[n - rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32)
    mono = w * motor * env * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


def _rhodes_note(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
    trem_hz: float = 2.8,
    trem_depth: float = 0.24,
) -> np.ndarray:
    """Warm Fender Rhodes-style electric piano note with soft bell tine."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    phase = 2.0 * np.pi * f * t

    body = 0.76 * np.sin(phase) + 0.19 * np.sin(2.0 * phase) * np.exp(-t * 1.8)
    tine = (0.14 * np.sin(3.0 * phase) + 0.07 * np.sin(7.0 * phase)) * np.exp(-t * 7.2)
    atk_n = max(1, int(round(0.010 * sr)))
    env = np.exp(-t * (1.35 / max(0.32, dur_sec * 0.42)))
    env[:atk_n] *= 0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    rel_n = min(n // 2, max(1, int(round(0.12 * sr))))
    env[n - rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32) ** 1.6

    mono = (body + tine) * env * amp
    gl, gr = _pan_gains(pan)
    if trem_depth > 0.0:
        trem_l = 1.0 - trem_depth * (0.5 + 0.5 * np.sin(2.0 * np.pi * trem_hz * t))
        trem_r = 1.0 - trem_depth * (0.5 + 0.5 * np.sin(2.0 * np.pi * trem_hz * t + np.pi))
        return np.column_stack((mono * gl * trem_l, mono * gr * trem_r))
    return np.column_stack((mono * gl, mono * gr))


def _hollow_synth_lead(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
) -> np.ndarray:
    """Nostalgic warm hollow analog synth lead (soft odd harmonics + subtle chorus)."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    vib = 1.0 + 0.003 * np.clip((t - 0.14) / 0.28, 0.0, 1.0) * np.sin(2.0 * np.pi * 5.0 * t)
    p1 = 2.0 * np.pi * np.cumsum(f * 1.003 * vib, dtype=np.float32) / sr
    p2 = 2.0 * np.pi * np.cumsum(f * 0.997 * vib, dtype=np.float32) / sr
    wl = _bandlimited_warm_osc(p1, num_harmonics=7, rolloff=1.55, odd_only=True)
    wr = _bandlimited_warm_osc(p2, num_harmonics=7, rolloff=1.55, odd_only=True)

    atk_n = min(n // 2, max(1, int(round(0.032 * sr))))
    rel_n = min(n // 2, max(1, int(round(0.11 * sr))))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    env[n - rel_n:] *= 0.5 + 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, rel_n, dtype=np.float32))
    gl, gr = _pan_gains(pan)
    return np.column_stack((wl * env * amp * gl * 1.15, wr * env * amp * gr * 1.15))


def _analog_pulse_bass(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
) -> np.ndarray:
    """Classic rolling warm synthwave bass pluck (velvety low-pass sweep)."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    phase = 2.0 * np.pi * f * t
    cutoff_env = np.exp(-t * 14.0)
    w = (
        0.72 * np.sin(phase)
        + 0.28 * np.sin(2.0 * phase) * (0.3 + 0.7 * cutoff_env)
        + 0.14 * np.sin(3.0 * phase) * cutoff_env
        + 0.06 * np.sin(4.0 * phase) * (cutoff_env ** 1.5)
    )
    w = np.tanh(w * 1.35) / 1.35
    atk_n = max(1, int(round(0.005 * sr)))
    env = np.exp(-t * 6.2)
    env[:atk_n] *= np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
    rel_n = min(n // 2, max(1, int(round(0.025 * sr))))
    env[n - rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32)
    mono = w * env * amp
    return np.column_stack((mono, mono))


def _upright_bass(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
) -> np.ndarray:
    """Warm woody plucked double bass for jazz noir walking lines."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    phase = 2.0 * np.pi * f * t
    w = (
        0.78 * np.sin(phase) * np.exp(-t * 2.8)
        + 0.26 * np.sin(2.0 * phase) * np.exp(-t * 6.5)
        + 0.10 * np.sin(3.0 * phase) * np.exp(-t * 13.0)
    )
    atk_n = max(1, int(round(0.010 * sr)))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = np.sin(0.5 * np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    rel_n = min(n // 2, max(1, int(round(0.07 * sr))))
    env[n - rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32)
    mono = w * env * amp
    return np.column_stack((mono, mono))


def _koto_pluck(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
    bend_semitones: float = 0.0,
) -> np.ndarray:
    """Expressive Japanese koto string pluck with optional graceful pitch bend."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    if bend_semitones != 0.0:
        ratio = (2.0 ** (bend_semitones / 12.0)) - 1.0
        f_curve = f * (1.0 + ratio * np.exp(-t * 7.5))
    else:
        f_curve = f * (1.0 + 0.010 * np.exp(-t * 28.0))
    phase = 2.0 * np.pi * np.cumsum(f_curve, dtype=np.float32) / sr

    w = (
        0.54 * np.sin(phase) * np.exp(-t * 1.9)
        + 0.28 * np.sin(2.0 * phase) * np.exp(-t * 4.0)
        + 0.16 * np.sin(3.0 * phase) * np.exp(-t * 8.0)
        + 0.09 * np.sin(4.0 * phase) * np.exp(-t * 12.5)
    )
    atk_n = max(1, int(round(0.004 * sr)))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
    rel_n = min(n // 2, max(1, int(round(0.14 * sr))))
    env[n - rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32)
    mono = w * env * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


def _celesta_bell(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
) -> np.ndarray:
    """Glassy crystalline music-box / celesta bell for Aurora stillness."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    w = (
        0.72 * np.sin(2.0 * np.pi * f * t) * np.exp(-t * 1.05)
        + 0.20 * np.sin(2.0 * np.pi * (f * 2.002) * t) * np.exp(-t * 2.4)
        + 0.11 * np.sin(2.0 * np.pi * (f * 4.01) * t) * np.exp(-t * 5.2)
    )
    atk_n = max(1, int(round(0.008 * sr)))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = np.sin(0.5 * np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    rel_n = min(n // 2, max(1, int(round(0.28 * sr))))
    env[n - rel_n:] *= np.linspace(1.0, 0.0, rel_n, dtype=np.float32) ** 1.4
    mono = w * env * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


def _sub_bass_note(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
) -> np.ndarray:
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    phase = 2.0 * np.pi * f * t
    w = np.tanh((0.80 * np.sin(phase) + 0.20 * np.sin(2.0 * phase)) * 1.2) / 1.2
    atk_n = min(n // 2, max(1, int(round(0.09 * sr))))
    rel_n = min(n // 2, max(1, int(round(0.16 * sr))))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    env[n - rel_n:] *= 0.5 + 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, rel_n, dtype=np.float32))
    mono = w * env * amp
    return np.column_stack((mono, mono))


def _noir_horn_note(
    midi_note: int,
    dur_sec: float,
    sr: int,
    amp: float,
    pan: float = 0.0,
) -> np.ndarray:
    """Warm muted-trumpet / soft brass lounge lead for Obsidian noir."""
    n = int(round(dur_sec * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = _midi_to_hz(midi_note)
    # Soft pitch scoop up from slightly flat like a real muted horn
    f_curve = f * (1.0 - 0.015 * np.exp(-t * 14.0))
    vib = 1.0 + 0.004 * np.clip((t - 0.22) / 0.35, 0.0, 1.0) * np.sin(2.0 * np.pi * 4.4 * t)
    phase = 2.0 * np.pi * np.cumsum(f_curve * vib, dtype=np.float32) / sr
    w = (
        0.58 * np.sin(phase)
        + 0.30 * np.sin(2.0 * phase) * (0.65 + 0.35 * np.exp(-t * 3.0))
        + 0.14 * np.sin(3.0 * phase) * np.exp(-t * 4.0)
    )
    atk_n = min(n // 2, max(1, int(round(0.065 * sr))))
    rel_n = min(n // 2, max(1, int(round(0.22 * sr))))
    env = np.ones(n, dtype=np.float32)
    env[:atk_n] = 0.5 - 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, atk_n, dtype=np.float32))
    env[n - rel_n:] *= 0.5 + 0.5 * np.cos(np.pi * np.linspace(0.0, 1.0, rel_n, dtype=np.float32))
    mono = w * env * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


# ---------------------------------------------------------------------------
# Soft percussion & cozy atmosphere beds
# ---------------------------------------------------------------------------

def _soft_kick(sr: int, amp: float, pitch_start: float = 108.0, pitch_end: float = 44.0) -> np.ndarray:
    dur = 0.24
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / sr
    f = pitch_end + (pitch_start - pitch_end) * np.exp(-t * 28.0)
    phase = 2.0 * np.pi * np.cumsum(f, dtype=np.float32) / sr
    env = np.exp(-t * 13.0)
    atk_n = max(1, int(round(0.005 * sr)))
    env[:atk_n] *= np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
    mono = np.sin(phase) * env * amp
    return np.column_stack((mono, mono))


def _soft_snare_puff(sr: int, amp: float, rng: np.random.Generator) -> np.ndarray:
    """Cozy muffled lo-fi gated snare puff (zero harshness)."""
    dur = 0.16
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / sr
    noise = rng.normal(0.0, 0.5, n).astype(np.float32)
    kernel = np.hanning(9).astype(np.float32)
    kernel /= kernel.sum()
    smooth = np.convolve(noise, kernel, mode="same")
    body = np.sin(2.0 * np.pi * (165.0 - 45.0 * t / dur) * t) * np.exp(-t * 24.0) * 0.45
    env = np.exp(-t * 17.0)
    env[:max(1, int(0.004 * sr))] *= np.linspace(0.0, 1.0, max(1, int(0.004 * sr)), dtype=np.float32)
    mono = (smooth * 0.8 + body) * env * amp
    return np.column_stack((mono, mono))


def _soft_rim(sr: int, amp: float, pan: float = 0.15) -> np.ndarray:
    """Warm rounded wooden bossa rim-click."""
    dur = 0.048
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float32) / sr
    w = (
        0.65 * np.sin(2.0 * np.pi * 680.0 * t) * np.exp(-t * 68.0)
        + 0.35 * np.sin(2.0 * np.pi * 1120.0 * t) * np.exp(-t * 95.0)
    )
    atk_n = max(1, int(round(0.002 * sr)))
    w[:atk_n] *= np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
    mono = w * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


def _soft_brush(sr: int, amp: float, pan: float, rng: np.random.Generator, dur: float = 0.11, smooth_len: int = 17) -> np.ndarray:
    n = int(round(dur * sr))
    noise = rng.normal(0.0, 0.38, n).astype(np.float32)
    kernel = np.hanning(smooth_len).astype(np.float32)
    kernel /= kernel.sum()
    smooth = np.convolve(noise, kernel, mode="same")
    t = np.arange(n, dtype=np.float32) / sr
    env = np.sin(np.pi * np.clip(t / dur, 0.0, 1.0)) ** 1.6
    mono = smooth * env * amp
    gl, gr = _pan_gains(pan)
    return np.column_stack((mono * gl, mono * gr))


def _atmosphere_bed(n: int, sr: int, amp: float, low_hz: float, high_hz: float, mod_cycles: int, seed: int) -> np.ndarray:
    """Loop-seamless gently breathing breeze / rain / arctic air texture."""
    rng = np.random.default_rng(seed)
    raw = rng.normal(0.0, 0.32, (n, 2)).astype(np.float32)
    bed = _fft_bandpass_circular(raw, low_hz=low_hz, high_hz=high_hz, sr=sr, order=1.8)
    t = np.linspace(0.0, 2.0 * np.pi * mod_cycles, n, endpoint=False, dtype=np.float32)
    swell_l = 0.72 + 0.28 * np.sin(t)
    swell_r = 0.72 + 0.28 * np.sin(t + 1.1)
    return np.column_stack((bed[:, 0] * swell_l * amp, bed[:, 1] * swell_r * amp))


def _vinyl_dust(n: int, sr: int, amp: float, seed: int) -> np.ndarray:
    """Ultra-subtle warm vinyl crackle for late-night noir lounge."""
    rng = np.random.default_rng(seed)
    out = np.zeros((n, 2), dtype=np.float32)
    num_pops = max(8, int(n / sr * 5.0))
    positions = rng.integers(0, n, size=num_pops)
    for pos in positions:
        pop_len = int(rng.integers(12, 34))
        pop = rng.normal(0.0, float(rng.uniform(0.25, 0.9)), pop_len).astype(np.float32)
        pop *= np.exp(-np.linspace(0.0, 6.0, pop_len, dtype=np.float32))
        pan = float(rng.uniform(-0.7, 0.7))
        gl, gr = _pan_gains(pan)
        _place_circular(out, int(pos), np.column_stack((pop * gl * amp, pop * gr * amp)))
    return out


def _master_polish(
    stereo: np.ndarray,
    sr: int,
    lpf_hz: float,
    hpf_hz: float = 48.0,
    target_rms: float = 0.14,
    sat_drive: float = 1.15,
) -> np.ndarray:
    out = stereo.astype(np.float32, copy=True)
    out -= out.mean(axis=0, keepdims=True)
    out = _fft_bandpass_circular(out, low_hz=hpf_hz, high_hz=lpf_hz, sr=sr, order=2.4)
    out = np.tanh(out * sat_drive) / sat_drive
    rms = float(np.sqrt(np.mean(out * out)))
    if rms > 1e-6:
        out *= target_rms / rms
    peak = float(np.max(np.abs(out)))
    if peak > 0.85:
        out *= 0.85 / peak
    return np.ascontiguousarray(out, dtype=np.float32)


# ---------------------------------------------------------------------------
# Six distinct, cozy theme arrangements
# ---------------------------------------------------------------------------

def _build_botanical(sr: int) -> np.ndarray:
    """Morning Greenhouse Waltz: 3/4 F Lydian, flute melody + plucked nylon harp."""
    bpm = 96.0
    beat_raw = 60.0 / bpm
    num_bars = 12
    beats_per_bar = 3.0
    total_samples = _smooth_length(int(round(num_bars * beats_per_bar * beat_raw * sr)))
    bar_sec = (total_samples / sr) / num_bars
    beat = bar_sec / beats_per_bar
    buf = np.zeros((total_samples, 2), dtype=np.float32)
    rng = np.random.default_rng(101)

    # 12-bar pastoral waltz progression (F Lydian brightness!)
    bars = (
        # (bass, harp_chord_pair)
        (41, (57, 60, 64)),  # Fmaj7
        (41, (57, 60, 67)),  # Fadd9
        (43, (59, 62, 65)),  # G7/G6 feel -> bright Lydian lift
        (43, (59, 62, 67)),  # G
        (40, (55, 59, 62)),  # Em7
        (45, (57, 60, 64)),  # Am7
        (38, (53, 57, 60)),  # Dm7
        (38, (57, 60, 64)),  # Dm9
        (46, (53, 57, 62)),  # Bbmaj7
        (46, (58, 62, 65)),  # Bb
        (48, (55, 57, 64)),  # C6
        (48, (55, 60, 64)),  # C
    )

    for b_idx, (bass, harp) in enumerate(bars):
        t0 = b_idx * bar_sec
        # Classic gentle waltz: 1 (bass), 2 (harp dyad), 3 (harp dyad)
        _place_circular(buf, int(round(t0 * sr)), _nylon_pluck(bass, dur_sec=bar_sec * 1.15, sr=sr, amp=0.22, pan=-0.12))
        for sub in (1.0, 2.0):
            for n_i, note in enumerate(harp):
                pan = -0.32 + 0.64 * (n_i / 2.0)
                vel = 0.125 if sub == 1.0 else 0.095
                _place_circular(
                    buf,
                    int(round((t0 + sub * beat + n_i * 0.018) * sr)),
                    _nylon_pluck(note, dur_sec=beat * 1.5, sr=sr, amp=vel, pan=pan),
                )

    # Memorable lyrical waltz flute melody across all 12 bars
    # (start_beat_global, midi_note, dur_beats, amp)
    melody = (
        (0.0,  72, 2.0, 0.22), (2.0,  74, 1.0, 0.19),
        (3.0,  76, 1.5, 0.21), (4.5,  74, 0.5, 0.16), (5.0,  72, 1.0, 0.19),
        (6.0,  71, 2.0, 0.21), (8.0,  74, 1.0, 0.19),
        (9.0,  76, 2.5, 0.20),
        (12.0, 79, 2.0, 0.22), (14.0, 76, 1.0, 0.19),
        (15.0, 72, 2.0, 0.21), (17.0, 74, 1.0, 0.18),
        (18.0, 77, 1.5, 0.22), (19.5, 76, 0.5, 0.16), (20.0, 74, 1.0, 0.19),
        (21.0, 72, 2.5, 0.20),
        (24.0, 74, 2.0, 0.21), (26.0, 77, 1.0, 0.19),
        (27.0, 76, 1.5, 0.21), (28.5, 74, 0.5, 0.16), (29.0, 72, 1.0, 0.18),
        (30.0, 74, 2.0, 0.21), (32.0, 76, 1.0, 0.18),
        (33.0, 72, 2.6, 0.19),
    )
    for b_pos, note, d_beats, amp in melody:
        fl = _flute_note(note, dur_sec=d_beats * beat, sr=sr, amp=amp, pan=0.14, breath_amt=0.16, rng=rng)
        _place_circular(buf, int(round(b_pos * beat * sr)), fl)

    # Gentle sunlit garden breeze (dry, intimate greenhouse room!)
    buf += _atmosphere_bed(total_samples, sr, amp=0.022, low_hz=350.0, high_hz=1900.0, mod_cycles=2, seed=107)
    taps = ((beat * 0.65, 0.22, True), (beat * 1.30, 0.12, False))
    buf = _apply_circular_shimmer(buf, sr, taps=taps, wet=0.38, low_hz=360.0, high_hz=3400.0)
    return _master_polish(buf, sr, lpf_hz=4800.0, hpf_hz=55.0, target_rms=0.135)


def _build_synth(sr: int) -> np.ndarray:
    """Neon Rain Chillwave: 4/4 D minor, rolling 16th bass + Juno chords + hollow lead."""
    bpm = 96.0
    beat_raw = 60.0 / bpm
    num_bars = 8
    total_samples = _smooth_length(int(round(num_bars * 4.0 * beat_raw * sr)))
    bar_sec = (total_samples / sr) / num_bars
    beat = bar_sec / 4.0
    buf = np.zeros((total_samples, 2), dtype=np.float32)
    rng = np.random.default_rng(202)

    chords = (
        # (bass_root, pad_notes)
        (38, (53, 57, 60, 64)),  # Dm9
        (34, (53, 57, 58, 62)),  # Bbmaj7
        (41, (52, 57, 60, 64)),  # Fmaj7
        (36, (52, 55, 57, 62)),  # C6/9
    )

    for c_idx, (bass, pad) in enumerate(chords):
        bar_start = c_idx * 2.0 * bar_sec
        chord_dur = 2.0 * bar_sec

        # Classic wide Juno polysynth pad
        pad_chunk = _pad_chord_chunk(
            pad, dur_sec=chord_dur, sr=sr, amp=0.135,
            rolloff=1.18, num_harmonics=8, detune_cents=14.0,
            attack_sec=0.35, release_sec=0.95, drift_hz=0.26,
        )
        _place_circular(buf, int(round(bar_start * sr)), pad_chunk)

        # Rolling eighth-note analog synthwave bass (iconic pulse!)
        for step in range(16):
            octave_up = 12 if step % 2 == 1 else 0
            vel = 0.145 if step % 2 == 0 else 0.105
            b_chunk = _analog_pulse_bass(bass + octave_up, dur_sec=beat * 0.48, sr=sr, amp=vel)
            _place_circular(buf, int(round((bar_start + step * beat * 0.5) * sr)), b_chunk)

        # Soft nostalgic 80s kick + muffled gated snare puff
        for sub_bar in range(2):
            bs = bar_start + sub_bar * bar_sec
            for kb in (0.0, 2.0):
                _place_circular(buf, int(round((bs + kb * beat) * sr)), _soft_kick(sr, amp=0.145, pitch_start=118.0, pitch_end=42.0))
            for sb in (1.0, 3.0):
                _place_circular(buf, int(round((bs + sb * beat) * sr)), _soft_snare_puff(sr, amp=0.085, rng=rng))
            for hb in (0.5, 1.5, 2.5, 3.5):
                _place_circular(buf, int(round((bs + hb * beat) * sr)), _soft_brush(sr, amp=0.055, pan=0.28, rng=rng, dur=0.06, smooth_len=9))

    # Catchy nostalgic hollow-synth melody floating over the rolling bass
    lead = (
        (0.0,  74, 1.5, 0.16), (1.5,  72, 0.5, 0.13), (2.0,  69, 2.0, 0.15),
        (5.0,  72, 1.0, 0.14), (6.0,  74, 1.5, 0.15),
        (8.0,  77, 1.5, 0.16), (9.5,  76, 0.5, 0.13), (10.0, 74, 1.5, 0.15), (11.5, 72, 0.5, 0.13),
        (12.0, 69, 3.0, 0.15),
        (16.0, 76, 1.5, 0.16), (17.5, 77, 0.5, 0.13), (18.0, 79, 1.5, 0.16), (19.5, 76, 0.5, 0.13),
        (20.0, 72, 2.5, 0.15),
        (24.0, 74, 1.5, 0.16), (25.5, 72, 0.5, 0.13), (26.0, 71, 1.5, 0.15), (27.5, 67, 0.5, 0.12),
        (28.0, 69, 3.2, 0.15),
    )
    for b_pos, note, d_beats, amp in lead:
        _place_circular(buf, int(round(b_pos * beat * sr)), _hollow_synth_lead(note, dur_sec=d_beats * beat, sr=sr, amp=amp, pan=-0.10))

    # Subtle distant midnight rain shimmer
    buf += _atmosphere_bed(total_samples, sr, amp=0.025, low_hz=900.0, high_hz=4800.0, mod_cycles=1, seed=209)
    taps = ((beat * 0.75, 0.42, True), (beat * 1.50, 0.26, False), (beat * 2.25, 0.15, True))
    buf = _apply_circular_shimmer(buf, sr, taps=taps, wet=0.66, low_hz=280.0, high_hz=5200.0)
    return _master_polish(buf, sr, lpf_hz=6000.0, hpf_hz=48.0, target_rms=0.145, sat_drive=1.22)


def _build_obsidian(sr: int) -> np.ndarray:
    """Smoked-Glass Noir Jazz: swung C Dorian, walking bass + Rhodes stabs + horn."""
    bpm = 66.0
    beat_raw = 60.0 / bpm
    num_bars = 8
    total_samples = _smooth_length(int(round(num_bars * 4.0 * beat_raw * sr)))
    bar_sec = (total_samples / sr) / num_bars
    beat = bar_sec / 4.0
    swing = 0.64  # Relaxed authentic jazz swing ratio
    buf = np.zeros((total_samples, 2), dtype=np.float32)
    rng = np.random.default_rng(303)

    # Classic noir jazz progression with walking bass lines (1 note per beat)
    bars = (
        # (walking_bass_4_beats, rhodes_voicing)
        ((36, 39, 41, 42), (55, 58, 62, 63)),  # Cm9
        ((43, 41, 39, 38), (55, 58, 62, 63)),  # Cm9 turnaround
        ((41, 45, 48, 46), (57, 62, 63, 69)),  # F13 feel
        ((45, 44, 43, 42), (57, 62, 63, 69)),  # F13 -> Ab
        ((44, 48, 51, 50), (55, 58, 60, 63)),  # Abmaj9
        ((44, 46, 48, 46), (55, 58, 60, 63)),  # Abmaj9
        ((43, 41, 39, 41), (53, 55, 59, 63)),  # G7alt
        ((43, 42, 41, 38), (53, 55, 59, 62)),  # G7 -> Cm9
    )

    for b_idx, (walk, voicing) in enumerate(bars):
        t0 = b_idx * bar_sec
        # Walking upright bass (human soft swing feel)
        for beat_i, note in enumerate(walk):
            _place_circular(buf, int(round((t0 + beat_i * beat) * sr)), _upright_bass(note, dur_sec=beat * 0.96, sr=sr, amp=0.19))

        # Swung comping Fender Rhodes chords (syncopated stabs, NOT held blocks!)
        comp_hits = (0.0, 2.0 + swing) if b_idx % 2 == 0 else (1.0 + swing, 3.0)
        for h_pos in comp_hits:
            dur = beat * (1.6 if h_pos < 2.0 else 1.25)
            for n_i, note in enumerate(voicing):
                pan = -0.34 + 0.68 * (n_i / max(1, len(voicing) - 1))
                _place_circular(
                    buf,
                    int(round((t0 + h_pos * beat + n_i * 0.032) * sr)),
                    _rhodes_note(note, dur_sec=dur, sr=sr, amp=0.135, pan=pan, trem_hz=2.5, trem_depth=0.26),
                )

        # Classic swung jazz brush ride pattern: 1, 2, 2& (swung), 3, 4, 4& (swung)
        for bi in (0.0, 1.0, 1.0 + swing, 2.0, 3.0, 3.0 + swing):
            is_accent = bi in (1.0, 3.0)
            _place_circular(
                buf,
                int(round((t0 + bi * beat) * sr)),
                _soft_brush(sr, amp=0.072 if is_accent else 0.042, pan=0.30, rng=rng, dur=0.13 if is_accent else 0.08, smooth_len=15),
            )

    # Sparse smoky muted-horn bluesy noir motif
    horn = (
        (0.5,  67, 1.8, 0.16), (2.0 + swing, 65, 0.9, 0.14), (4.0, 63, 2.6, 0.17),
        (9.0,  62, 1.1, 0.14), (10.0 + swing, 63, 1.2, 0.15), (12.0, 65, 2.4, 0.15),
        (16.0, 67, 1.8, 0.16), (18.0, 70, 1.4, 0.16), (20.0, 67, 2.5, 0.15),
        (25.0, 63, 1.2, 0.14), (26.0 + swing, 62, 1.4, 0.15), (28.0, 60, 3.0, 0.15),
    )
    for b_pos, note, d_beats, amp in horn:
        _place_circular(buf, int(round(b_pos * beat * sr)), _noir_horn_note(note, dur_sec=d_beats * beat, sr=sr, amp=amp, pan=-0.20))

    # Faint late-night vinyl crackle dust
    buf += _vinyl_dust(total_samples, sr, amp=0.055, seed=311)
    taps = ((beat * 0.75, 0.30, True), (beat * 1.50, 0.17, False))
    buf = _apply_circular_shimmer(buf, sr, taps=taps, wet=0.46, low_hz=240.0, high_hz=2800.0)
    return _master_polish(buf, sr, lpf_hz=3500.0, hpf_hz=50.0, target_rms=0.14, sat_drive=1.20)


def _build_sakura(sr: int) -> np.ndarray:
    """Kyoto Lanterns: D Hirajoshi Japanese pentatonic (D-E-F-A-Bb), koto + bamboo flute."""
    bpm = 70.0
    beat_raw = 60.0 / bpm
    num_bars = 8
    total_samples = _smooth_length(int(round(num_bars * 4.0 * beat_raw * sr)))
    bar_sec = (total_samples / sr) / num_bars
    beat = bar_sec / 4.0
    buf = np.zeros((total_samples, 2), dtype=np.float32)
    rng = np.random.default_rng(404)

    # Open Japanese fifth/fourth drones (NOT Western pop 9th chords!)
    drones = (
        (38, (50, 57)),       # D open fifth
        (46, (50, 58)),       # Bb open sixth/fifth
        (43, (50, 55)),       # G open fourth
        (45, (52, 57)),       # A open fifth
    )
    for d_idx, (bass, fifth) in enumerate(drones):
        t0 = d_idx * 2.0 * bar_sec
        _place_circular(buf, int(round(t0 * sr)), _pad_chord_chunk(fifth, dur_sec=2.0 * bar_sec, sr=sr, amp=0.095, rolloff=1.8, num_harmonics=4, detune_cents=5.0, attack_sec=1.5, release_sec=2.2))
        _place_circular(buf, int(round(t0 * sr)), _sub_bass_note(bass, dur_sec=1.9 * bar_sec, sr=sr, amp=0.13))
        # Quiet resonant wooden pulse once per 2 bars
        _place_circular(buf, int(round(t0 * sr)), _soft_kick(sr, amp=0.11, pitch_start=86.0, pitch_end=48.0))

    # Expressive koto Hirajoshi runs with authentic grace pitch-bends & rests!
    koto_events = (
        # (beat_global, note, amp, pan, bend_semitones)
        (0.0,  62, 0.22, -0.35, 0.0), (0.5,  64, 0.16, -0.15, 0.0), (1.0,  65, 0.19, 0.05, -0.8),
        (2.0,  69, 0.22,  0.30, 0.0), (3.25, 70, 0.17,  0.42, -1.0),
        (6.0,  69, 0.20, -0.20, 0.0), (6.5,  65, 0.16,  0.10, 0.0), (7.0,  64, 0.17, 0.28, 0.0),
        (8.0,  58, 0.21, -0.40, 0.0), (8.75, 62, 0.18, -0.10, 0.0), (9.5,  65, 0.20, 0.20, 0.0),
        (11.0, 69, 0.21,  0.38, -0.6), (13.0, 70, 0.18, -0.28, 0.0), (14.0, 69, 0.19, 0.0, 0.0),
        (16.0, 62, 0.22, -0.32, 0.0), (16.5, 69, 0.19,  0.08, 0.0), (17.5, 70, 0.18, 0.34, -0.8),
        (18.5, 74, 0.22,  0.48, 0.0), (20.5, 70, 0.17, -0.18, 0.0), (21.5, 69, 0.19, 0.15, 0.0),
        (24.0, 64, 0.20, -0.35, 0.0), (24.75, 65, 0.18, -0.05, 0.0), (25.5, 69, 0.21, 0.24, 0.0),
        (27.0, 65, 0.18,  0.10, -0.8), (28.5, 64, 0.17, -0.22, 0.0), (29.5, 62, 0.20, 0.0, 0.0),
    )
    for b_pos, note, amp, pan, bend in koto_events:
        _place_circular(buf, int(round(b_pos * beat * sr)), _koto_pluck(note, dur_sec=2.6, sr=sr, amp=amp, pan=pan, bend_semitones=bend))

    # Serene shakuhachi-like bamboo flute phrases floating in empty space
    flute_phrases = (
        (2.5,  74, 3.2, 0.17), (9.5,  77, 2.8, 0.16), (13.0, 74, 2.6, 0.15),
        (19.0, 81, 3.0, 0.15), (26.0, 74, 3.8, 0.16),
    )
    for b_pos, note, d_beats, amp in flute_phrases:
        _place_circular(buf, int(round(b_pos * beat * sr)), _flute_note(note, dur_sec=d_beats * beat, sr=sr, amp=amp, pan=0.22, breath_amt=0.28, vibrato_hz=4.0, rng=rng))

    # Delicate glass wind-chime (furin) sparkles
    for b_pos, note, pan in ((4.5, 86, -0.60), (15.0, 82, 0.62), (22.5, 89, -0.52), (30.5, 81, 0.58)):
        _place_circular(buf, int(round(b_pos * beat * sr)), _celesta_bell(note, dur_sec=3.6, sr=sr, amp=0.075, pan=pan))

    buf += _atmosphere_bed(total_samples, sr, amp=0.022, low_hz=260.0, high_hz=1500.0, mod_cycles=2, seed=419)
    taps = ((beat * 0.9, 0.38, True), (beat * 1.8, 0.24, False), (beat * 2.7, 0.14, True))
    buf = _apply_circular_shimmer(buf, sr, taps=taps, wet=0.70, low_hz=320.0, high_hz=4600.0)
    return _master_polish(buf, sr, lpf_hz=5000.0, hpf_hz=48.0, target_rms=0.132)


def _build_arctic(sr: int) -> np.ndarray:
    """Aurora Glass: Beatless floating E Lydian ambient, bowed ice pads + celesta drops."""
    bpm = 56.0
    beat_raw = 60.0 / bpm
    num_bars = 6
    total_samples = _smooth_length(int(round(num_bars * 4.0 * beat_raw * sr)))
    bar_sec = (total_samples / sr) / num_bars
    beat = bar_sec / 4.0
    buf = np.zeros((total_samples, 2), dtype=np.float32)

    # Ethereal suspended E Lydian drones (ZERO percussion, ZERO bass pulse!)
    drones = (
        (52, 59, 63, 66, 70),  # Eadd#11 (pure shimmering northern lights!)
        (49, 56, 61, 63, 68),  # C#m9
        (51, 56, 59, 64, 66),  # E/D# floating inversion
    )
    for d_idx, notes in enumerate(drones):
        t0 = d_idx * 2.0 * bar_sec
        pad_chunk = _pad_chord_chunk(
            notes, dur_sec=2.0 * bar_sec, sr=sr, amp=0.165,
            rolloff=1.25, num_harmonics=7, detune_cents=13.5,
            attack_sec=2.4, release_sec=3.0, drift_hz=0.09, odd_only=True,
        )
        _place_circular(buf, int(round(t0 * sr)), pad_chunk)

    # Crystalline music-box / celesta droplets drifting across wide stereo space
    drops = (
        (0.5,  76, -0.68), (2.2,  83,  0.52), (3.8,  80, -0.25),
        (5.4,  78,  0.66), (6.9,  85, -0.48),
        (8.6,  80,  0.34), (10.3, 83, -0.62), (12.0, 88,  0.58),
        (13.8, 82, -0.30), (15.5, 76,  0.68),
        (17.2, 78, -0.56), (19.0, 83,  0.42), (20.8, 80, -0.20), (22.4, 76, 0.55),
    )
    for b_pos, note, pan in drops:
        _place_circular(buf, int(round(b_pos * beat * sr)), _celesta_bell(note, dur_sec=4.6, sr=sr, amp=0.135, pan=pan))

    # Cold shimmering high aurora wind aura
    buf += _atmosphere_bed(total_samples, sr, amp=0.030, low_hz=420.0, high_hz=2800.0, mod_cycles=1, seed=521)
    taps = (
        (beat * 0.72, 0.48, True),
        (beat * 1.44, 0.34, False),
        (beat * 2.16, 0.24, True),
        (beat * 3.05, 0.16, False),
    )
    buf = _apply_circular_shimmer(buf, sr, taps=taps, wet=0.92, low_hz=360.0, high_hz=6400.0)
    return _master_polish(buf, sr, lpf_hz=6600.0, hpf_hz=55.0, target_rms=0.135, sat_drive=1.08)


def _build_sunset(sr: int) -> np.ndarray:
    """Coastal Cassette: Sunny Bossa Nova G major, nylon clave guitar + vibraphone."""
    bpm = 104.0
    beat_raw = 60.0 / bpm
    num_bars = 12
    total_samples = _smooth_length(int(round(num_bars * 4.0 * beat_raw * sr)))
    bar_sec = (total_samples / sr) / num_bars
    beat = bar_sec / 4.0
    buf = np.zeros((total_samples, 2), dtype=np.float32)
    rng = np.random.default_rng(606)

    # Breezy 12-bar bossa nova progression
    chords = (
        # (root, fifth, guitar_voicing), each lasts 2 bars
        (43, 38, (59, 62, 66)),  # Gmaj7
        (43, 38, (57, 61, 64)),  # A7/G sunny lift
        (45, 40, (55, 60, 64)),  # Am7
        (38, 45, (54, 60, 64)),  # D9
        (40, 47, (55, 59, 62)),  # Em7
        (36, 43, (55, 59, 64)),  # Cmaj7
    )

    # Classic bossa nova clave hits across a 2-bar (8-beat) phrase
    bossa_hits = (0.0, 1.5, 3.0, 5.0, 6.5)

    for c_idx, (root, fifth, gtr) in enumerate(chords):
        bar_start = c_idx * 2.0 * bar_sec

        # Alternating warm acoustic bass on beats 1 and 3 of each bar
        for sub_bar in range(2):
            bs = bar_start + sub_bar * bar_sec
            _place_circular(buf, int(round(bs * sr)), _upright_bass(root, dur_sec=beat * 1.65, sr=sr, amp=0.165))
            _place_circular(buf, int(round((bs + 2.0 * beat) * sr)), _upright_bass(fifth, dur_sec=beat * 1.65, sr=sr, amp=0.145))

        # Nylon guitar strumming the unmistakable bossa clave!
        for h_beat in bossa_hits:
            for n_i, note in enumerate(gtr):
                pan = -0.36 + 0.22 * n_i
                _place_circular(
                    buf,
                    int(round((bar_start + h_beat * beat + n_i * 0.015) * sr)),
                    _nylon_pluck(note, dur_sec=beat * 1.15, sr=sr, amp=0.135, pan=pan),
                )
            # Soft rounded wooden rim-click echoing the bossa clave
            _place_circular(buf, int(round((bar_start + h_beat * beat) * sr)), _soft_rim(sr, amp=0.068, pan=0.22))

        # Relaxed beachside shaker on eighth notes
        for step in range(16):
            vel = 0.052 if step % 2 == 0 else 0.030
            _place_circular(buf, int(round((bar_start + step * beat * 0.5) * sr)), _soft_brush(sr, amp=vel, pan=-0.26, rng=rng, dur=0.055, smooth_len=11))

    # Sunny warm vibraphone melody dancing across the bossa groove
    vibes = (
        (0.0,  71, 1.5, 0.21), (1.5,  74, 1.5, 0.19), (3.0,  78, 2.0, 0.21), (5.5,  76, 1.5, 0.18),
        (8.0,  73, 2.0, 0.20), (10.5, 76, 1.5, 0.19), (12.0, 74, 2.5, 0.20),
        (16.0, 72, 1.5, 0.21), (17.5, 74, 1.5, 0.19), (19.0, 76, 2.0, 0.20), (21.5, 74, 1.5, 0.18),
        (24.0, 76, 1.5, 0.21), (25.5, 74, 1.5, 0.19), (27.0, 71, 2.5, 0.20),
        (32.0, 74, 2.0, 0.21), (34.5, 76, 1.5, 0.19), (36.0, 79, 2.5, 0.21),
        (40.0, 76, 1.5, 0.20), (41.5, 74, 1.5, 0.19), (43.0, 71, 3.0, 0.20),
    )
    for b_pos, note, d_beats, amp in vibes:
        _place_circular(buf, int(round(b_pos * beat * sr)), _vibes_note(note, dur_sec=d_beats * beat, sr=sr, amp=amp, pan=0.18, motor_hz=4.4))

    taps = ((beat * 0.75, 0.28, True), (beat * 1.50, 0.15, False))
    buf = _apply_circular_shimmer(buf, sr, taps=taps, wet=0.42, low_hz=320.0, high_hz=4200.0)
    return _master_polish(buf, sr, lpf_hz=4900.0, hpf_hz=52.0, target_rms=0.14, sat_drive=1.20)


_BUILDERS = {
    "botanical": _build_botanical,
    "synth": _build_synth,
    "obsidian": _build_obsidian,
    "sakura": _build_sakura,
    "arctic": _build_arctic,
    "sunset": _build_sunset,
}


def build_theme_track(theme_id: str, sample_rate: int = SAMPLE_RATE) -> np.ndarray:
    """Return a seamless float32 stereo loop (n, 2) in [-1, 1] for the given theme."""
    builder = _BUILDERS.get(theme_id, _build_botanical)
    # Synthesize at 22.05 kHz when targeting 44.1 kHz (2x faster, Nyquist > LPF)
    if sample_rate == 44100:
        return _upsample_2x_circular(builder(22050))
    return builder(sample_rate)
