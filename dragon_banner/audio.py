# Lightweight 8-bit / 16-bit SFX + Chiptune MIDI Sequencer using numpy + pygame.mixer
import math
import random
from typing import Dict, List, Optional

import numpy as np
import pygame

from .music_data import MUSIC_DATA

SAMPLE_RATE = 44100


def _ensure_mixer() -> bool:
    if pygame.mixer.get_init():
        return True
    try:
        pygame.mixer.init(frequency=SAMPLE_RATE, size=-16, channels=2, buffer=1024)
        pygame.mixer.set_num_channels(16)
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
        self._cache: Dict[str, Optional[pygame.mixer.Sound]] = {}
        self._advisor_variants: List[Optional[pygame.mixer.Sound]] = []

    def is_muted(self) -> bool:
        return self.muted

    def toggle_mute(self) -> bool:
        self.muted = not self.muted
        return self.muted

    def _play_buf(self, key: str, total_dur: float, builder) -> None:
        if self.muted or not _ensure_mixer():
            return
        if key not in self._cache:
            buf = np.zeros(int(total_dur * SAMPLE_RATE) + 1024, dtype=np.float32)
            builder(buf)
            self._cache[key] = _to_sound(buf)
        snd = self._cache[key]
        if snd:
            snd.play()

    def click(self) -> None:
        self._play_buf("click", 0.12, lambda b: _add_pluck(b, 784.0, 0.09, 0.055, 0.0))

    def select_city(self) -> None:
        def build(b):
            _add_pluck(b, 587.3, 0.14, 0.05, 0.0)
            _add_pluck(b, 880.0, 0.18, 0.045, 0.05)
        self._play_buf("select_city", 0.26, build)

    def recruit(self) -> None:
        def build(b):
            for i, f in enumerate((293.7, 329.6, 392.0, 440.0, 587.3)):
                _add_pluck(b, f, 0.18, 0.06, i * 0.055)
        self._play_buf("recruit", 0.45, build)

    def fortify(self) -> None:
        def build(b):
            for i, f in enumerate((659.3, 784.0, 987.8)):
                _add_pluck(b, f, 0.28, 0.055, i * 0.08)
        self._play_buf("fortify", 0.48, build)

    def march(self) -> None:
        def build(b):
            _add_tone(b, 110.0, 0.14, "triangle", 0.11, 0.0)
            _add_pluck(b, 293.7, 0.16, 0.07, 0.04)
            _add_pluck(b, 392.0, 0.16, 0.07, 0.12)
            _add_pluck(b, 440.0, 0.24, 0.08, 0.2)
        self._play_buf("march", 0.48, build)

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
        def build(b):
            _add_tone(b, 140.0, 0.09, "sawtooth", 0.08, 0.0)
            _add_tone(b, 95.0, 0.11, "square", 0.06, 0.04)
        self._play_buf("clash", 0.18, build)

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

    def raid_tune(self) -> None:
        def build(b):
            for i, f in enumerate((587.3, 659.3, 784.0, 659.3, 880.0, 1174.7)):
                _add_pluck(b, f, 0.15, 0.055, i * 0.05)
        self._play_buf("raid_tune", 0.45, build)

    def help_chime(self) -> None:
        def build(b):
            for i, f in enumerate((659.3, 784.0, 1174.7)):
                _add_pluck(b, f, 0.2, 0.04, i * 0.06)
        self._play_buf("help_chime", 0.36, build)

    def advisor_voice(self) -> None:
        if self.muted or not _ensure_mixer():
            return
        if not self._advisor_variants:
            for base in (440.0, 494.0, 523.0, 587.0):
                b = np.zeros(int(0.28 * SAMPLE_RATE), dtype=np.float32)
                for i in range(4):
                    f1 = base * (0.9 + random.random() * 0.28)
                    f2 = f1 * (0.92 + random.random() * 0.2)
                    _add_tone(b, f1, 0.048, "triangle" if i % 2 == 0 else "sine", 0.065, i * 0.055, freq_end=f2)
                self._advisor_variants.append(_to_sound(b))
        snd = random.choice(self._advisor_variants)
        if snd:
            snd.play()


def _midi_to_freq(m: int) -> float:
    return 440.0 * (2.0 ** ((m - 69) / 12.0))


def _generate_raid_track() -> Dict:
    scales = [
        [62, 64, 67, 69, 71, 74, 76, 79],
        [62, 64, 65, 69, 70, 74, 76, 77],
        [62, 65, 67, 69, 72, 74, 77, 79],
    ]
    sc = random.choice(scales)
    step_ms = 115
    notes = []
    prev_idx = 2
    for i in range(64):
        t = i * step_ms
        if i % 2 == 0:
            bass_pitch = 50 if (i % 16 < 8) else (45 if (i % 16 < 12) else 47)
            notes.append([t, int(step_ms * 1.6), bass_pitch, 0])
        if random.random() < 0.82:
            delta = random.randint(-2, 2)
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

    def play_playlist(self, tracks: List[str], shuffle_start: bool = False) -> None:
        if not tracks:
            return
        if self.playlist == tracks and self._channel and self._channel.get_busy():
            return
        self.playlist = list(tracks)
        self.playlist_idx = random.randrange(len(self.playlist)) if shuffle_start else 0
        self._start_track(self.playlist[self.playlist_idx], loops=0)

    def next_track(self) -> Optional[str]:
        if not self.playlist:
            return self.current_track
        self.playlist_idx = (self.playlist_idx + 1) % len(self.playlist)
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
            self._start_track(self.playlist[self.playlist_idx], loops=0)
        elif self.current_track:
            tr = self.current_track
            self.current_track = None
            self._start_track(tr, loops=-1)
        return self.music_muted


SFX = SFXManager()
BGM = BGMManager()
