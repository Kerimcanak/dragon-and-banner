# Lightweight 8-bit / 16-bit SFX + Chiptune MIDI Sequencer using numpy + pygame.mixer
import math
from typing import Dict, List, Optional

import numpy as np
import pygame

from .fx import FX_RNG
from .music_data import MUSIC_DATA
from .paths import resource_path

SAMPLE_RATE = 44100


def _ensure_mixer() -> bool:
    if pygame.mixer.get_init():
        return True
    try:
        pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=1024)
        pygame.mixer.set_num_channels(16)
        pygame.mixer.set_reserved(4)
        return True
    except pygame.error:
        return False


def _wave(wave_type: str, phase: np.ndarray) -> np.ndarray:
    if wave_type == "sine":
        return np.sin(phase)
    if wave_type == "square":
        return np.where(np.sin(phase) >= 0.0, 1.0, -1.0)
    if wave_type == "triangle":
        return 2.0 * np.abs(2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0) - 1.0
    if wave_type == "sawtooth":
        return 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
    return np.sin(phase)


def _add_tone(
    buf: np.ndarray,
    freq: float,
    duration: float,
    wave_type: str = "square",
    gain: float = 0.08,
    delay: float = 0.0,
    freq_end: Optional[float] = None,
) -> None:
    start_idx = int(delay * SAMPLE_RATE)
    n = max(1, int(duration * SAMPLE_RATE))
    end_idx = min(len(buf), start_idx + n)
    if end_idx <= start_idx:
        return
    count = end_idx - start_idx
    t = np.linspace(0.0, count / SAMPLE_RATE, count, endpoint=False, dtype=np.float32)
    if freq_end is not None and freq_end != freq:
        # Exponential or linear sweep
        freqs = np.geomspace(max(1.0, freq), max(1.0, freq_end), count, dtype=np.float32)
        phase = 2.0 * math.pi * np.cumsum(freqs) / SAMPLE_RATE
    else:
        phase = 2.0 * math.pi * freq * t
    env = gain * np.exp(-t * (6.9 / max(0.02, duration)))
    buf[start_idx:end_idx] += _wave(wave_type, phase) * env


def _add_pluck(
    buf: np.ndarray,
    freq: float,
    duration: float = 0.24,
    gain: float = 0.075,
    delay: float = 0.0,
) -> None:
    start_idx = int(delay * SAMPLE_RATE)
    n = max(1, int(duration * SAMPLE_RATE))
    end_idx = min(len(buf), start_idx + n)
    if end_idx <= start_idx:
        return
    count = end_idx - start_idx
    t = np.linspace(0.0, count / SAMPLE_RATE, count, endpoint=False, dtype=np.float32)
    atk_n = min(count, max(1, int(0.012 * SAMPLE_RATE)))
    env = np.exp(-t * (6.5 / max(0.02, duration)))
    env[:atk_n] *= np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
    p1 = 2.0 * math.pi * freq * t
    p2 = 2.0 * math.pi * (freq * 2.0) * t
    env2 = np.exp(-t * (6.5 / max(0.02, duration * 0.55))) * (gain * 0.35)
    buf[start_idx:end_idx] += _wave("triangle", p1) * (gain * env) + np.sin(p2) * env2


def _add_gong(buf: np.ndarray, base_freq: float = 110.0, duration: float = 1.2) -> None:
    for idx, ratio in enumerate((1.0, 1.48, 2.03, 2.62)):
        wtype = "triangle" if idx == 0 else "sine"
        peak = 0.08 / (idx + 1)
        f0 = base_freq * ratio
        _add_tone(buf, f0, duration, wtype, peak, 0.0, freq_end=f0 * 0.985)


def _add_noise(
    buf: np.ndarray,
    dur: float,
    gain: float = 0.04,
    delay: float = 0.0,
    lowpass_alpha: float = 0.12,
    attack: float = 0.015,
) -> None:
    start_idx = int(delay * SAMPLE_RATE)
    n = max(1, int(dur * SAMPLE_RATE))
    end_idx = min(len(buf), start_idx + n)
    if end_idx <= start_idx:
        return
    count = end_idx - start_idx
    rng = np.random.default_rng(1337 + int(delay * 1000))
    noise = rng.uniform(-1.0, 1.0, count).astype(np.float32)
    alpha = max(0.01, min(1.0, lowpass_alpha))
    if alpha < 0.99:
        k_len = min(128, max(8, int(4.0 / alpha)))
        k = np.power(1.0 - alpha, np.arange(k_len, dtype=np.float32))
        k /= k.sum()
        noise = np.convolve(noise, k, mode="same").astype(np.float32)
    t = np.linspace(0.0, count / SAMPLE_RATE, count, endpoint=False, dtype=np.float32)
    atk_n = min(count, max(1, int(attack * SAMPLE_RATE)))
    env = np.exp(-t * (4.5 / max(0.05, dur))) * gain
    env[:atk_n] *= np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
    buf[start_idx:end_idx] += noise * env


def _resample(buf: np.ndarray, factor: float) -> np.ndarray:
    if abs(factor - 1.0) < 1e-4 or len(buf) < 4:
        return buf
    out_len = max(4, int(len(buf) / factor))
    x_old = np.arange(len(buf), dtype=np.float32)
    x_new = np.linspace(0.0, len(buf) - 1, out_len, dtype=np.float32)
    return np.interp(x_new, x_old, buf).astype(np.float32)


def _to_sound(mono: np.ndarray) -> Optional[pygame.mixer.Sound]:
    if not _ensure_mixer():
        return None
    clipped = np.clip(mono * 1.35, -0.95, 0.95)
    pcm = (clipped * 32767.0).astype(np.int16)
    stereo = np.column_stack((pcm, pcm))
    return pygame.sndarray.make_sound(stereo)


class SFXManager:
    def __init__(self) -> None:
        self.muted = False
        self._cache: Dict[str, List[Optional[pygame.mixer.Sound]]] = {}
        self._wav_cache: Dict[str, Optional[pygame.mixer.Sound]] = {}
        self._voice_channel: Optional[pygame.mixer.Channel] = None
        self._walk_channel: Optional[pygame.mixer.Channel] = None
        self._last_hit_ms: int = 0
        self._advisor_variants: List[Optional[pygame.mixer.Sound]] = []

    def _get_wav(self, filename: str, volume: float = 0.85) -> Optional[pygame.mixer.Sound]:
        if not _ensure_mixer():
            return None
        if filename not in self._wav_cache:
            try:
                snd = pygame.mixer.Sound(resource_path(f"assets/sfx/{filename}"))
                snd.set_volume(volume)
                self._wav_cache[filename] = snd
            except Exception:
                self._wav_cache[filename] = None
        return self._wav_cache[filename]

    def play_voice(self, *filenames: str, volume: float = 0.85) -> None:
        if self.muted or not filenames or not _ensure_mixer():
            return
        fname = FX_RNG.choice(filenames)
        snd = self._get_wav(fname, volume=volume)
        if snd:
            if self._voice_channel is None:
                self._voice_channel = pygame.mixer.Channel(2)
            self._voice_channel.play(snd)

    def voice_select(self) -> None:
        self.play_voice("voice_zhunbeijiuxu.wav", "voice_qingxiamingling.wav", "voice_zenmele.wav")

    def voice_ack(self) -> None:
        self.play_voice("voice_shide.wav", "voice_haode.wav")

    def hit(self, volume: float = 0.22) -> None:
        if self.muted or not _ensure_mixer():
            return
        now = pygame.time.get_ticks()
        if now - self._last_hit_ms < 110:
            return
        self._last_hit_ms = now
        snd = self._get_wav("sfx_hit.wav", volume=volume)
        if snd:
            snd.play()

    def map_walk_start(self, volume: float = 0.45) -> None:
        if self.muted or not _ensure_mixer():
            return
        if self._walk_channel is None:
            self._walk_channel = pygame.mixer.Channel(3)
        if self._walk_channel.get_busy():
            return
        snd = self._get_wav("map_walk.wav", volume=volume)
        if snd:
            self._walk_channel.play(snd, loops=-1)

    def map_walk_stop(self) -> None:
        if self._walk_channel and self._walk_channel.get_busy():
            self._walk_channel.fadeout(120)

    def is_muted(self) -> bool:
        return self.muted

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        if self.muted and self._walk_channel:
            self._walk_channel.stop()
        return self.muted

    def _play_buf(self, key: str, total_dur: float, builder) -> None:
        if self.muted or not _ensure_mixer():
            return
        if key not in self._cache:
            buf = np.zeros(int(total_dur * SAMPLE_RATE) + 1024, dtype=np.float32)
            builder(buf)
            self._cache[key] = [_to_sound(_resample(buf, f)) for f in (0.97, 1.0, 1.03)]
        variants = self._cache[key]
        snd = FX_RNG.choice(variants) if variants else None
        if snd:
            snd.play()

    def click(self) -> None:
        self._play_buf("click", 0.12, lambda b: _add_pluck(b, 784.0, 0.09, 0.055, 0.0))

    def select_city(self, voice: bool = True) -> None:
        def build(b):
            _add_pluck(b, 587.3, 0.14, 0.05, 0.0)
            _add_pluck(b, 880.0, 0.18, 0.045, 0.05)
        self._play_buf("select_city", 0.26, build)
        if voice:
            self.play_voice("voice_zenmele.wav", "voice_qingxiamingling.wav")

    def recruit(self) -> None:
        def build(b):
            for i, f in enumerate((293.7, 329.6, 392.0, 440.0, 587.3)):
                _add_pluck(b, f, 0.18, 0.06, i * 0.055)
        self._play_buf("recruit", 0.45, build)
        self.play_voice("voice_zhunbeihaole.wav", "voice_zhunbeijiuxu.wav")

    def fortify(self) -> None:
        def build(b):
            for i, f in enumerate((659.3, 784.0, 987.8)):
                _add_pluck(b, f, 0.28, 0.055, i * 0.08)
        self._play_buf("fortify", 0.48, build)
        self.play_voice("voice_haode.wav")

    def march(self) -> None:
        def build(b):
            _add_tone(b, 110.0, 0.14, "triangle", 0.11, 0.0)
            _add_pluck(b, 293.7, 0.16, 0.07, 0.04)
            _add_pluck(b, 392.0, 0.16, 0.07, 0.12)
            _add_pluck(b, 440.0, 0.24, 0.08, 0.2)
        self._play_buf("march", 0.48, build)
        self.play_voice("voice_shide.wav", "voice_haode.wav")

    def loot(self) -> None:
        def build(b):
            for i, f in enumerate((880.0, 987.8, 1174.7, 1318.5)):
                _add_pluck(b, f, 0.16, 0.055, i * 0.05)
        self._play_buf("loot", 0.36, build)

    def gong(self) -> None:
        self._play_buf("gong", 1.35, lambda b: _add_gong(b, 110.0, 1.3))

    def event_good(self) -> None:
        def build(b):
            _add_gong(b, 146.8, 0.9)
            for i, f in enumerate((587.3, 659.3, 784.0, 880.0, 1174.7)):
                _add_pluck(b, f, 0.25, 0.06, 0.08 + i * 0.07)
        self._play_buf("event_good", 0.95, build)

    def event_bad(self) -> None:
        def build(b):
            _add_gong(b, 98.0, 1.1)
            for i, f in enumerate((440.0, 392.0, 329.6, 293.7)):
                _add_pluck(b, f, 0.26, 0.065, 0.1 + i * 0.09)
        self._play_buf("event_bad", 1.15, build)

    def clash(self) -> None:
        self.hit(volume=0.22)

    def volley(self) -> None:
        def build(b):
            _add_tone(b, 740.0, 0.05, "triangle", 0.05, 0.0)
            _add_tone(b, 580.0, 0.06, "triangle", 0.04, 0.05)
        self._play_buf("volley", 0.14, build)

    def siege_hit(self) -> None:
        def build(b):
            _add_tone(b, 82.0, 0.18, "sawtooth", 0.11, 0.0)
            _add_tone(b, 65.0, 0.2, "triangle", 0.11, 0.05)
        self._play_buf("siege_hit", 0.28, build)
        self.hit(volume=0.28)

    def cannon(self) -> None:
        self._play_buf("cannon", 0.26, lambda b: _add_tone(b, 110.0, 0.24, "triangle", 0.14, 0.0, freq_end=32.0))

    def hoofbeat(self) -> None:
        def build(b):
            _add_tone(b, 150.0, 0.045, "triangle", 0.075, 0.0)
            _add_tone(b, 125.0, 0.05, "triangle", 0.065, 0.065)
        self._play_buf("hoofbeat", 0.14, build)

    def rebel_alarm(self) -> None:
        def build(b):
            _add_gong(b, 92.5, 1.1)
            _add_tone(b, 110.0, 0.12, "triangle", 0.1, 0.08)
            _add_tone(b, 110.0, 0.12, "triangle", 0.1, 0.22)
            _add_pluck(b, 440.0, 0.2, 0.07, 0.12)
            _add_pluck(b, 329.6, 0.25, 0.07, 0.26)
        self._play_buf("rebel_alarm", 1.15, build)

    def victory(self) -> None:
        def build(b):
            _add_gong(b, 146.8, 1.4)
            for i, f in enumerate((587.3, 659.3, 784.0, 880.0, 1174.7)):
                _add_pluck(b, f, 0.32, 0.075, 0.08 + i * 0.1)
        self._play_buf("victory", 1.45, build)

    def defeat(self) -> None:
        def build(b):
            _add_gong(b, 82.4, 1.5)
            for i, f in enumerate((392.0, 329.6, 293.7, 220.0)):
                _add_pluck(b, f, 0.35, 0.07, 0.1 + i * 0.14)
        self._play_buf("defeat", 1.55, build)

    def turn_chime(self, season_idx: int) -> None:
        notes = (587.3, 659.3, 784.0, 880.0) if season_idx == 0 else (880.0, 784.0, 659.3, 587.3)
        def build(b):
            for i, f in enumerate(notes):
                _add_pluck(b, f, 0.24, 0.045, i * 0.09)
        self._play_buf(f"turn_chime_{season_idx}", 0.6, build)

    def battle_fanfare(self, is_siege: bool) -> None:
        def build(b):
            _add_tone(b, 98.0, 0.16, "triangle", 0.11, 0.0)
            if is_siege:
                _add_gong(b, 110.0, 0.85)
                for i, f in enumerate((293.7, 392.0, 440.0, 587.3)):
                    _add_pluck(b, f, 0.22, 0.065, 0.06 + i * 0.07)
            else:
                for i, f in enumerate((440.0, 587.3, 659.3, 784.0, 880.0)):
                    _add_pluck(b, f, 0.18, 0.06, i * 0.055)
        self._play_buf(f"fanfare_{int(is_siege)}", 0.9, build)
        self.play_voice("voice_kaizhan.wav")

    def raid_tune(self) -> None:
        def build(b):
            for i, f in enumerate((587.3, 659.3, 784.0, 659.3, 880.0, 1174.7)):
                _add_pluck(b, f, 0.15, 0.055, i * 0.05)
        self._play_buf("raid_tune", 0.45, build)
        self.play_voice("voice_kaizhan.wav", "voice_shide.wav")

    def help_chime(self) -> None:
        def build(b):
            for i, f in enumerate((659.3, 784.0, 1174.7)):
                _add_pluck(b, f, 0.2, 0.04, i * 0.06)
        self._play_buf("help_chime", 0.36, build)

    def advisor_voice(self) -> None:
        if self.muted or not _ensure_mixer():
            return
        self.play_voice("voice_zenmele.wav", volume=0.75)

    def hover(self) -> None:
        self._play_buf("hover", 0.06, lambda b: _add_pluck(b, 1568.0, 0.035, 0.018, 0.0))

    def coin(self) -> None:
        def build(b):
            for i, f in enumerate((1318.5, 1568.0, 2093.0)):
                _add_pluck(b, f, 0.14, 0.04, i * 0.045)
        self._play_buf("coin", 0.28, build)

    def bird_chirp(self) -> None:
        def build(b):
            _add_tone(b, 2400.0, 0.06, "sine", 0.025, 0.0, freq_end=3200.0)
            _add_tone(b, 2550.0, 0.055, "sine", 0.022, 0.09, freq_end=3350.0)
            _add_tone(b, 2450.0, 0.065, "sine", 0.024, 0.18, freq_end=3150.0)
        self._play_buf("bird_chirp", 0.3, build)

    def crow_caw(self) -> None:
        def build(b):
            _add_tone(b, 520.0, 0.14, "sawtooth", 0.035, 0.0, freq_end=430.0)
            _add_tone(b, 505.0, 0.14, "sawtooth", 0.032, 0.21, freq_end=415.0)
        self._play_buf("crow_caw", 0.42, build)

    def horse_neigh(self) -> None:
        def build(b):
            n = int(0.5 * SAMPLE_RATE)
            t = np.linspace(0.0, 0.5, n, endpoint=False, dtype=np.float32)
            # Sweep 700 -> 1100 -> 600 Hz with vibrato
            mid = n // 3
            f1 = np.linspace(700.0, 1100.0, mid, dtype=np.float32)
            f2 = np.linspace(1100.0, 600.0, n - mid, dtype=np.float32)
            freqs = np.concatenate([f1, f2]) + 45.0 * np.sin(2.0 * math.pi * 24.0 * t)
            phase = 2.0 * math.pi * np.cumsum(freqs) / SAMPLE_RATE
            env = 0.04 * np.exp(-t * 3.8)
            atk = min(n, int(0.03 * SAMPLE_RATE))
            env[:atk] *= np.linspace(0.0, 1.0, atk, dtype=np.float32)
            b[:n] += _wave("triangle", phase) * env
        self._play_buf("horse_neigh", 0.55, build)

    def distant_drum(self) -> None:
        def build(b):
            for i in range(3):
                _add_tone(b, 70.0, 0.22, "sine", 0.05, i * 0.35, freq_end=45.0)
        self._play_buf("distant_drum", 1.0, build)

    def temple_bell(self) -> None:
        def build(b):
            _add_gong(b, 330.0, 1.6)
            b *= 0.5
        self._play_buf("temple_bell", 1.65, build)

    def wind_gust(self) -> None:
        self._play_buf("wind_gust", 1.45, lambda b: _add_noise(b, 1.4, 0.03, 0.0, lowpass_alpha=0.04, attack=0.35))

    def war_cry(self) -> None:
        def build(b):
            for idx, (f0, dly) in enumerate(((190.0, 0.0), (225.0, 0.03), (255.0, 0.06), (205.0, 0.09))):
                _add_tone(b, f0, 0.35, "sawtooth", 0.015, dly, freq_end=f0 * 0.85)
            _add_noise(b, 0.42, 0.025, 0.02, lowpass_alpha=0.18, attack=0.05)
        self._play_buf("war_cry", 0.5, build)

    def capture_sting(self) -> None:
        def build(b):
            _add_tone(b, 72.0, 0.25, "sine", 0.07, 0.0, freq_end=45.0)
            for i, f in enumerate((587.3, 784.0, 1174.7)):
                _add_pluck(b, f, 0.28, 0.065, 0.06 + i * 0.07)
        self._play_buf("capture_sting", 0.65, build)


def _midi_to_freq(m: int) -> float:
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def _generate_raid_track() -> Dict:
    scales = [
        [62, 64, 67, 69, 71, 74, 76, 79],
        [62, 64, 65, 69, 70, 74, 76, 77],
        [62, 65, 67, 69, 72, 74, 77, 79],
    ]
    sc = FX_RNG.choice(scales)
    step_ms = 115
    notes = []
    prev_idx = 2
    for i in range(64):
        t = i * step_ms
        if i % 2 == 0:
            bass_pitch = 50 if (i % 16 < 8) else (45 if (i % 16 < 12) else 47)
            notes.append([t, int(step_ms * 1.6), bass_pitch, 0])
        if FX_RNG.random() < 0.82:
            delta = FX_RNG.randint(-2, 2)
            prev_idx = max(0, min(len(sc) - 1, prev_idx + delta))
            notes.append([t, int(step_ms * 0.9), sc[prev_idx], 0])
        if i % 4 == 0:
            notes.append([t, 60, 36, 1])
        elif i % 4 == 2:
            notes.append([t, 50, 38, 1])
    return {"dur": 64 * step_ms, "notes": notes}


def _render_track_sound(track: Dict) -> Optional[pygame.mixer.Sound]:
    if not _ensure_mixer():
        return None
    dur_sec = max(0.5, track["dur"] / 1000.0)
    n_samples = int(dur_sec * SAMPLE_RATE)
    buf = np.zeros(n_samples, dtype=np.float32)

    last_drum_at = -1.0
    rng = np.random.default_rng(42)
    noise_sample = rng.uniform(-1.0, 1.0, int(0.045 * SAMPLE_RATE)).astype(np.float32)

    for start_ms, dur_ms, pitch, is_drum in track["notes"]:
        when = start_ms / 1000.0
        if when >= dur_sec:
            continue
        if is_drum:
            if when - last_drum_at < 0.095:
                continue
            last_drum_at = when
            if pitch in (35, 36):
                _add_tone(buf, 95.0, 0.075, "sine", 0.065, when, freq_end=48.0)
            elif pitch in (41, 43, 45, 47, 48):
                _add_tone(buf, 92.0 if pitch <= 41 else 118.0, 0.055, "triangle", 0.045, when)
            elif pitch in (80, 81):
                _add_tone(buf, 2093.0, 0.065, "sine", 0.014, when)
            elif pitch in (38, 40):
                s_idx = int(when * SAMPLE_RATE)
                e_idx = min(n_samples, s_idx + len(noise_sample))
                cnt = e_idx - s_idx
                if cnt > 0:
                    t = np.linspace(0.0, cnt / SAMPLE_RATE, cnt, endpoint=False, dtype=np.float32)
                    env = 0.022 * np.exp(-t * 110.0)
                    buf[s_idx:e_idx] += noise_sample[:cnt] * env
            continue

        safe_pitch = pitch + 12 if pitch < 40 else pitch
        freq = _midi_to_freq(safe_pitch)
        is_bass = safe_pitch < 58
        wtype = "triangle" if is_bass else "square"
        peak = 0.055 if is_bass else 0.03
        clamped_dur = max(0.06, min(1.6, dur_ms / 1000.0))

        s_idx = int(when * SAMPLE_RATE)
        n = int(clamped_dur * SAMPLE_RATE)
        e_idx = min(n_samples, s_idx + n)
        cnt = e_idx - s_idx
        if cnt <= 0:
            continue
        t = np.linspace(0.0, cnt / SAMPLE_RATE, cnt, endpoint=False, dtype=np.float32)
        atk_n = min(cnt, max(1, int(0.015 * SAMPLE_RATE)))
        env = np.exp(-t * (6.2 / clamped_dur)) * peak
        env[:atk_n] *= np.linspace(0.0, 1.0, atk_n, dtype=np.float32)
        phase = 2.0 * math.pi * freq * t
        buf[s_idx:e_idx] += _wave(wtype, phase) * env

    return _to_sound(buf)


class BGMManager:
    def __init__(self) -> None:
        self.music_muted = False
        self.current_track: Optional[str] = None
        self.playlist: List[str] = []
        self.playlist_idx: int = 0
        self._cache: Dict[str, Optional[pygame.mixer.Sound]] = {}
        self._channel: Optional[pygame.mixer.Channel] = None

    def is_muted(self) -> bool:
        return self.music_muted

    def get_current_track(self) -> Optional[str]:
        return self.current_track

    def _start_track(self, track_name: str, loops: int) -> None:
        if track_name == "raid_procedural":
            self._cache["raid_procedural"] = _render_track_sound(_generate_raid_track())
        self.current_track = track_name
        if self.music_muted or not _ensure_mixer():
            return
        if track_name not in self._cache:
            track = MUSIC_DATA.get(track_name)
            if not track:
                return
            self._cache[track_name] = _render_track_sound(track)
        snd = self._cache.get(track_name)
        if snd:
            if self._channel is None:
                self._channel = pygame.mixer.Channel(0)
            self._channel.play(snd, loops=loops)

    def play(self, track_name: str) -> None:
        if track_name != "raid_procedural" and not self.playlist and self.current_track == track_name and self._channel and self._channel.get_busy():
            return
        self.playlist = []
        self._start_track(track_name, loops=-1)

    def _pick_random_idx(self, exclude_current: bool = True) -> int:
        if len(self.playlist) <= 1:
            return 0
        if exclude_current and 0 <= self.playlist_idx < len(self.playlist):
            choices = [i for i in range(len(self.playlist)) if i != self.playlist_idx]
            return FX_RNG.choice(choices)
        return FX_RNG.randrange(len(self.playlist))

    def play_playlist(self, tracks: List[str], shuffle_start: bool = True) -> None:
        if not tracks:
            return
        if self.playlist == tracks and self._channel and self._channel.get_busy():
            return
        self.playlist = list(tracks)
        self.playlist_idx = self._pick_random_idx(exclude_current=False) if shuffle_start else 0
        self._start_track(self.playlist[self.playlist_idx], loops=0)

    def next_track(self) -> Optional[str]:
        if not self.playlist:
            return self.current_track
        self.playlist_idx = self._pick_random_idx(exclude_current=True)
        trk = self.playlist[self.playlist_idx]
        self._start_track(trk, loops=0)
        return trk

    def update(self) -> None:
        if self.music_muted or not self.playlist or not _ensure_mixer():
            return
        if self._channel is None or not self._channel.get_busy():
            self.next_track()

    def stop(self) -> None:
        self.current_track = None
        self.playlist = []
        if self._channel:
            self._channel.stop()

    def toggle_mute(self) -> bool:
        self.music_muted = not self.music_muted
        if self.music_muted:
            if self._channel:
                self._channel.stop()
        elif self.playlist:
            self.next_track()
        elif self.current_track:
            tr = self.current_track
            self.current_track = None
            self._start_track(tr, loops=-1)
        return self.music_muted


class AmbienceManager:
    def __init__(self) -> None:
        self.scene = "menu"
        self.weather = "clear"
        self._timer_ms = 8000.0
        self._loop_cache: Dict[str, Optional[pygame.mixer.Sound]] = {}
        self._channel: Optional[pygame.mixer.Channel] = None
        self._active_loop_key: Optional[str] = None

    def _build_weather_loop(self, kind: str) -> Optional[pygame.mixer.Sound]:
        if not _ensure_mixer():
            return None
        dur = 3.0
        n = int(dur * SAMPLE_RATE)
        rng = np.random.default_rng(7001 if kind == "rain" else 7002)
        noise = rng.uniform(-1.0, 1.0, n).astype(np.float32)
        alpha = 0.09 if kind == "rain" else 0.03
        k_len = min(128, max(12, int(4.0 / alpha)))
        k = np.power(1.0 - alpha, np.arange(k_len, dtype=np.float32))
        k /= k.sum()
        filtered = np.convolve(noise, k, mode="same").astype(np.float32)
        t = np.linspace(0.0, dur, n, endpoint=False, dtype=np.float32)
        if kind == "rain":
            buf = filtered * 0.025
        else:
            mod = 0.65 + 0.35 * np.sin(2.0 * math.pi * (t / dur) * 2.0)
            buf = filtered * (0.02 * mod)
        # Seamless crossfade at edges (30ms)
        fade = int(0.03 * SAMPLE_RATE)
        ramp = np.linspace(0.0, 1.0, fade, dtype=np.float32)
        buf[:fade] = buf[:fade] * ramp + buf[-fade:] * (1.0 - ramp)
        return _to_sound(buf)

    def _sync_loop(self, sfx_muted: bool) -> None:
        if not _ensure_mixer():
            return
        if self._channel is None:
            self._channel = pygame.mixer.Channel(1)
        want_key = None
        if not sfx_muted and self.scene != "menu":
            if self.weather == "rain":
                want_key = "rain"
            elif self.weather in ("wind", "snow"):
                want_key = "wind"

        if want_key is None:
            if self._active_loop_key is not None:
                self._channel.stop()
                self._active_loop_key = None
            return

        if want_key != self._active_loop_key or not self._channel.get_busy():
            if want_key not in self._loop_cache:
                self._loop_cache[want_key] = self._build_weather_loop(want_key)
            snd = self._loop_cache.get(want_key)
            if snd:
                self._channel.set_volume(0.6)
                self._channel.play(snd, loops=-1)
                self._active_loop_key = want_key

    def set_scene(self, scene: str, weather: str = "clear") -> None:
        if scene == self.scene and weather == self.weather:
            return
        self.scene = scene
        self.weather = weather
        self._timer_ms = FX_RNG.uniform(2500.0, 5000.0) if scene in ("battle", "raid") else FX_RNG.uniform(7000.0, 14000.0)
        self._sync_loop(SFX.is_muted())

    def update(self, dt_ms: float, sfx_muted: bool) -> None:
        self._sync_loop(sfx_muted)
        if sfx_muted or self.scene == "menu":
            return
        self._timer_ms -= dt_ms
        if self._timer_ms > 0:
            return
        if self.scene in ("battle", "raid"):
            FX_RNG.choice((SFX.war_cry, SFX.distant_drum, SFX.horse_neigh))()
            self._timer_ms = FX_RNG.uniform(2500.0, 5000.0)
        elif self.scene == "map":
            pool = [SFX.temple_bell, SFX.distant_drum, SFX.horse_neigh]
            if self.weather in ("petals", "clear", "rain"):
                pool.append(SFX.bird_chirp)
            if self.weather in ("leaves", "wind", "snow", "fog"):
                pool.extend((SFX.crow_caw, SFX.wind_gust))
            FX_RNG.choice(pool)()
            self._timer_ms = FX_RNG.uniform(7000.0, 16000.0)


SFX = SFXManager()
BGM = BGMManager()
AMBIENCE = AmbienceManager()
