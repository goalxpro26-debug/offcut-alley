#!/usr/bin/env python3
"""Offcut Alley - all audio synthesized locally with numpy. No AI
audio, no downloads. 44.1kHz 16-bit mono WAVs. Music loops are
exactly periodic: notes are scheduled on a grid and decay before
the loop boundary. The mood is a street stall in Colombia:
marimba-like plucks over a light cumbia-ish rhythm, wood knocks,
and a hand saw. Also writes the .sound components and sounds.go
(sound groups: music / sfx, managed by the defold-audio addon).
"""
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
OUT = os.path.join(PROJ, "sounds", "wav")
os.makedirs(OUT, exist_ok=True)

SR = 44100
rng = np.random.default_rng(20261211)


def write(name, data, peak_db=-3.0):
    data = np.asarray(data, dtype=np.float64)
    peak = np.max(np.abs(data)) + 1e-12
    target = 10 ** (peak_db / 20.0)
    data = np.clip(data * (target / peak), -1.0, 1.0)
    path = os.path.join(OUT, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((data * 32767).astype(np.int16).tobytes())
    print("wrote", path, f"{len(data)/SR:.2f}s")


def env(n, attack=0.005, decay=None):
    t = np.arange(n) / SR
    a = np.minimum(1.0, t / attack)
    if decay is None:
        decay = n / SR
    return a * np.exp(-t / max(decay, 1e-4))


def sine(freq, dur, amp=0.5, decay=0.15):
    n = int(dur * SR)
    t = np.arange(n) / SR
    return amp * np.sin(2 * np.pi * freq * t) * env(n, decay=decay)


def pluck(freq, dur=0.5, amp=0.5):
    """Marimba-ish pluck: sine + short-lived harmonics."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    out = amp * np.sin(2 * np.pi * freq * t) * env(n, 0.003, 0.16)
    out += 0.4 * amp * np.sin(2 * np.pi * freq * 3.9 * t) * env(n, 0.002, 0.05)
    out += 0.18 * amp * np.sin(2 * np.pi * freq * 9.2 * t) * env(n, 0.001, 0.02)
    return out


def knock(freq=180, dur=0.16, amp=0.6):
    """Wood knock: pitched thump + noise tick."""
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq * np.exp(-t * 18) + freq * 0.55
    phase = np.cumsum(f) / SR
    out = amp * np.sin(2 * np.pi * phase) * env(n, 0.002, 0.045)
    noise = rng.standard_normal(n)
    noise = np.convolve(noise, np.ones(24) / 24, mode="same")
    out += 0.35 * amp * noise * env(n, 0.001, 0.012)
    return out


def noise(dur, amp=0.5, smooth=8):
    n = int(dur * SR)
    x = rng.standard_normal(n)
    if smooth > 1:
        x = np.convolve(x, np.ones(smooth) / smooth, mode="same")
    return amp * x


def mix_at(buf, sig, at_s):
    i = int(at_s * SR)
    end = min(len(buf), i + len(sig))
    if end > i:
        buf[i:end] += sig[:end - i]
    return buf


def saw_sound():
    """Hand saw: three rhythmic noise strokes, band-swept."""
    dur = 0.55
    n = int(dur * SR)
    t = np.arange(n) / SR
    x = rng.standard_normal(n)
    # crude bandpass by differencing + smoothing
    x = np.convolve(x, np.ones(6) / 6, mode="same")
    x = np.diff(np.concatenate([[0], x])) * 3.0
    stroke = 0.5 + 0.5 * np.sin(2 * np.pi * 5.2 * t - np.pi / 2)
    stroke = stroke ** 1.6
    gate = np.minimum(1.0, t / 0.03) * np.exp(-t / 0.34)
    return 0.85 * x * stroke * gate


def jingle(notes, step=0.11, amp=0.5):
    dur = step * len(notes) + 0.55
    buf = np.zeros(int(dur * SR))
    for i, f in enumerate(notes):
        mix_at(buf, pluck(f, 0.55, amp), i * step)
    return buf


# C major pentatonic-ish street melody helpers
C4, D4, E4, G4, A4 = 261.63, 293.66, 329.63, 392.00, 440.00
C5, D5, E5, G5, A5, C6 = 523.25, 587.33, 659.25, 783.99, 880.00, 1046.50


def music_loop(bars, melody, bass_notes, busy=False):
    """Periodic loop: 4/4 at 112bpm, marimba melody + bass plucks
    + shaker ticks. Notes decay inside the loop."""
    beat = 60.0 / 112.0
    dur = bars * 4 * beat
    buf = np.zeros(int(dur * SR))
    for i, f in enumerate(melody):
        if f:
            mix_at(buf, pluck(f, 0.5, 0.34), i * beat / 2)
    for i, f in enumerate(bass_notes):
        if f:
            mix_at(buf, pluck(f / 2, 0.7, 0.42), i * beat)
    # shaker: short noise ticks on offbeats
    tick = noise(0.05, 0.10, smooth=3) * env(int(0.05 * SR), 0.002, 0.016)
    steps = bars * 8
    for i in range(steps):
        if busy or i % 2 == 1:
            mix_at(buf, tick, i * beat / 2 + beat / 4)
    # woodblock on 2 and 4
    for bar in range(bars):
        for b in (1, 3):
            mix_at(buf, knock(420, 0.1, 0.22), (bar * 4 + b) * beat)
    return buf


def main():
    write("sfx_click.wav", knock(300, 0.12, 0.55))
    write("sfx_select.wav", knock(210, 0.14, 0.5))
    write("sfx_saw.wav", saw_sound())
    write("sfx_piece.wav", jingle([E5, G5], step=0.07, amp=0.42))
    write("sfx_exact.wav", jingle([G5, C6, E5 * 2], step=0.06, amp=0.45))
    buf = np.zeros(int(0.34 * SR))
    mix_at(buf, knock(170, 0.16, 0.6), 0.0)
    mix_at(buf, knock(150, 0.16, 0.5), 0.13)
    write("sfx_offcut.wav", buf)
    write("sfx_waste.wav", knock(95, 0.3, 0.75))
    n = int(0.28 * SR)
    t = np.arange(n) / SR
    buzz = 0.4 * np.sign(np.sin(2 * np.pi * 130 * t)) * env(n, 0.005, 0.16)
    write("sfx_refuse.wav", buzz)
    # undo: rising noise whoosh
    x = noise(0.32, 0.5, smooth=14)
    tt = np.arange(len(x)) / SR
    write("sfx_undo.wav", x * np.minimum(1, tt / 0.2) * np.exp(-tt / 0.3))
    write("sfx_order.wav", jingle([C5, E5, G5, C6], step=0.09, amp=0.45))
    write("sfx_win.wav",
          jingle([C5, E5, G5, C6, G5, C6], step=0.12, amp=0.5))
    write("sfx_lose.wav", jingle([G4, E4, D4, C4], step=0.16, amp=0.45))

    menu_melody = [E5, 0, G5, 0, A5, 0, G5, E5,
                   D5, 0, E5, 0, C5, 0, 0, 0,
                   E5, 0, G5, 0, A5, 0, G5, E5,
                   D5, 0, C5, 0, D5, 0, 0, 0]
    menu_bass = [C4, 0, G4, 0, A4, 0, G4, 0,
                 F4 if False else 349.23, 0, G4, 0, C4, 0, G4, 0]
    write("bgm_menu.wav", music_loop(4, menu_melody, menu_bass), -6.0)

    game_melody = [C5, E5, G5, E5, A5, G5, E5, D5,
                   E5, G5, A5, G5, E5, D5, C5, D5,
                   C5, E5, G5, E5, A5, G5, A5, C6,
                   A5, G5, E5, D5, E5, 0, D5, 0]
    game_bass = [C4, 0, G4, 0, A4, 0, G4, 0,
                 349.23, 0, G4, 0, C4, 0, G4, 0]
    write("bgm_game.wav", music_loop(4, game_melody, game_bass,
                                     busy=True), -6.0)

    # .sound components + sounds.go (groups for the audio addon)
    sounds = [
        ("sfx_click", "sfx", 0, 0.55), ("sfx_select", "sfx", 0, 0.55),
        ("sfx_saw", "sfx", 0, 0.8), ("sfx_piece", "sfx", 0, 0.6),
        ("sfx_exact", "sfx", 0, 0.6), ("sfx_offcut", "sfx", 0, 0.65),
        ("sfx_waste", "sfx", 0, 0.7), ("sfx_refuse", "sfx", 0, 0.5),
        ("sfx_undo", "sfx", 0, 0.5), ("sfx_order", "sfx", 0, 0.65),
        ("sfx_win", "sfx", 0, 0.7), ("sfx_lose", "sfx", 0, 0.65),
        ("bgm_menu", "music", 1, 0.5), ("bgm_game", "music", 1, 0.5),
    ]
    for name, group, looping, gain in sounds:
        with open(os.path.join(PROJ, "sounds", name + ".sound"), "w") as f:
            f.write('sound: "/sounds/wav/%s.wav"\n' % name)
            f.write("looping: %d\n" % looping)
            f.write('group: "%s"\n' % group)
            f.write("gain: %s\n" % gain)
            f.write("pan: 0.0\nspeed: 1.0\n")
    with open(os.path.join(PROJ, "sounds", "sounds.go"), "w") as f:
        f.write('components {\n  id: "audio_manager"\n'
                '  component: "/audio/audio.script"\n}\n\n')
        for name, _, _, _ in sounds:
            f.write('components {\n  id: "%s"\n'
                    '  component: "/sounds/%s.sound"\n}\n\n' % (name, name))
    print("wrote sounds.go +", len(sounds), ".sound files")


if __name__ == "__main__":
    main()
