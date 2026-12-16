"""Prepare the SFX library in assets/sfx/ (run once; the results are committed).

  meme/   real meme reaction clips, cleaned: leading/trailing silence trimmed, capped at ~3 s with a short
          fade-out, peak-normalised, mono 48 kHz 16-bit WAV
  synth/  effects generated here (numpy): boom (vine-boom style hit), airhorn, riser, bassdrop, ding

Usage:
    python tools/build_audio_assets.py SRC_DIR [SRC_DIR ...]      # folders holding the source clips
Source clips used for the committed set (npm packages `memer-cli` and `@shreyash1601/oopsify`):
bruh, fahh, faaah, among-us, chin_tapak_dum_dum, moye_moye, Aayein, Arey_kehna_kya_chahte_ho, abe-saale.
"""
from __future__ import annotations

import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, sosfilt

SR = 48000
OUT = Path(__file__).resolve().parent.parent / "assets" / "sfx"

# name -> (source file stem, max seconds)
MEME = {
    "bruh": ("bruh", 1.2),
    "fahh": ("fahh", 2.6),
    "faaah": ("faaah", 2.4),
    "among_us": ("among-us", 2.6),
    "chin_tapak_dum_dum": ("chin_tapak_dum_dum", 2.6),
    "moye_moye": ("moye_moye", 3.4),
    "aayein": ("Aayein", 1.2),
    "arey_kehna_kya": ("Arey_kehna_kya_chahte_ho", 2.2),
    "abe_saale": ("abe-saale", 1.2),
}


def save(path: Path, x: np.ndarray):
    path.parent.mkdir(parents=True, exist_ok=True)
    x = np.clip(x, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def decode(path: Path) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "s16le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float32) / 32768


def clean_clip(x: np.ndarray, max_s: float, peak: float = 0.89, rms_target_db: float = -15.0) -> np.ndarray:
    thr = 0.03 * float(np.abs(x).max())
    nz = np.where(np.abs(x) > thr)[0]
    if len(nz):
        x = x[max(0, nz[0] - int(0.01 * SR)): nz[-1] + int(0.04 * SR)]
    n = int(max_s * SR)
    if len(x) > n:
        x = x[:n].copy()
        fade = int(0.18 * SR)
        x[-fade:] *= np.linspace(1, 0, fade) ** 1.5
    else:
        x = x.copy()
        x[-int(0.01 * SR):] *= np.linspace(1, 0, int(0.01 * SR))
    x[: int(0.003 * SR)] *= np.linspace(0, 1, int(0.003 * SR))      # no click at the start
    # Normalise by AVERAGE loudness (speech clips are quiet next to a mastered song) and tame the
    # peaks with a soft limiter, then set the final peak.
    rms = float(np.sqrt(np.mean(x ** 2))) + 1e-9
    x = x * (10 ** (rms_target_db / 20) / rms)
    x = np.tanh(x / 0.8) * 0.8
    return x / (np.abs(x).max() + 1e-9) * peak


# ----------------------------------------------------------------------------- synthesis
def _t(sec):
    return np.arange(int(sec * SR)) / SR


def _bp(x, lo, hi, order=3):
    return sosfilt(butter(order, [lo, hi], btype="band", fs=SR, output="sos"), x)


def _lp(x, hz, order=3):
    return sosfilt(butter(order, hz, btype="low", fs=SR, output="sos"), x)


def _hp(x, hz, order=3):
    return sosfilt(butter(order, hz, btype="high", fs=SR, output="sos"), x)


def _reverb(x, sec=0.9, mix=0.25, seed=5):
    rng = np.random.default_rng(seed)
    n = int(sec * SR)
    ir = rng.standard_normal(n) * np.exp(-np.arange(n) / (0.22 * SR))
    ir = _lp(ir, 5000)
    wet = np.convolve(x, ir / np.abs(ir).sum() * 6, mode="full")[: len(x)]
    return x * (1 - mix) + wet * mix


def boom() -> np.ndarray:
    """Vine-boom style hit: pitch-dropping sub, a mid 'thud' and a short noise crack, saturated."""
    t = _t(1.8)
    f = 38 + 110 * np.exp(-t / 0.07)
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.55)
    body = np.sin(2 * np.pi * np.cumsum(70 + 220 * np.exp(-t / 0.035)) / SR) * np.exp(-t / 0.18)
    rng = np.random.default_rng(2)
    crack = _bp(rng.standard_normal(len(t)), 300, 3500) * np.exp(-t / 0.035)
    x = np.tanh(2.6 * (0.9 * sub + 0.7 * body + 0.5 * crack))
    x = _reverb(x, 0.8, 0.18)
    x[:int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))
    return x / np.abs(x).max() * 0.92


def airhorn() -> np.ndarray:
    """Classic 'da-da-da-DAAA': stacked horn voices (a major chord) through a formant-ish band filter."""
    total = 2.3
    t = _t(total)
    blasts = [(0.00, 0.20), (0.26, 0.46), (0.52, 0.72), (0.80, 2.05)]
    env = np.zeros_like(t)
    for a, b in blasts:
        i, j = int(a * SR), int(b * SR)
        seg = np.ones(j - i)
        a_n, r_n = int(0.012 * SR), int(0.06 * SR)
        seg[:a_n] = np.linspace(0, 1, a_n)
        seg[-r_n:] = np.linspace(1, 0, r_n)
        env[i:j] = seg
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.5 * t) * (t > 0.8)
    x = np.zeros_like(t)
    for f0, g in ((466.0, 1.0), (587.3, 0.8), (698.5, 0.7)):
        ph = np.cumsum(f0 * vib * (1 + 0.04 * np.exp(-t / 0.05))) / SR
        saw = 2 * (ph % 1) - 1
        sq = np.sign(np.sin(2 * np.pi * ph))
        x += g * (0.6 * saw + 0.4 * sq)
    x = _bp(x, 350, 4200) * env
    x = np.tanh(1.8 * x)
    x = _reverb(x, 0.6, 0.15)
    return x / np.abs(x).max() * 0.85


def riser() -> np.ndarray:
    """Build-up: filtered noise sweeping up with a rising tone."""
    sec = 1.3
    t = _t(sec)
    rng = np.random.default_rng(4)
    noise = rng.standard_normal(len(t))
    out = np.zeros_like(t)
    chunks = 24
    for k in range(chunks):
        a, b = int(k / chunks * len(t)), int((k + 1) / chunks * len(t))
        centre = 300 * (22 ** (k / chunks))
        out[a:b] = _bp(noise, centre * 0.7, min(centre * 1.4, 20000))[a:b]
    tone = np.sin(2 * np.pi * np.cumsum(200 * 12 ** (t / sec)) / SR) * 0.3
    x = (out * 0.8 + tone) * (t / sec) ** 1.6
    x[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))
    return x / np.abs(x).max() * 0.8


def bassdrop() -> np.ndarray:
    """0.7 s riser into a deep drop - the 'here comes #1' moment (drop lands at t = 0.7 s)."""
    pre = riser()[: int(0.7 * SR)] * 0.85
    t = _t(1.6)
    f = 32 + 140 * np.exp(-t / 0.16)
    drop = np.tanh(2.2 * np.sin(2 * np.pi * np.cumsum(f) / SR)) * np.exp(-t / 0.7)
    rng = np.random.default_rng(8)
    drop += 0.35 * _bp(rng.standard_normal(len(t)), 200, 5000) * np.exp(-t / 0.05)
    x = np.concatenate([pre, drop])
    return x / np.abs(x).max() * 0.92


def ding() -> np.ndarray:
    """Bright 'ta-da' chime."""
    t = _t(1.0)
    x = np.zeros_like(t)
    for f, g, d in ((880, 1, 0.5), (1320, 0.6, 0.4), (1760, 0.4, 0.3), (2640, 0.2, 0.2)):
        x += g * np.sin(2 * np.pi * f * t) * np.exp(-t / d)
    x2 = np.concatenate([np.zeros(int(0.09 * SR)), x[:-int(0.09 * SR)]]) * 0.8
    x = x + 1.1 * np.sin(2 * np.pi * 1174.7 * t) * np.exp(-t / 0.5) * 0 + x2
    return x / np.abs(x).max() * 0.7


def main(src_dirs: list[str]):
    srcs = {}
    for d in src_dirs:
        for p in Path(d).rglob("*"):
            if p.suffix.lower() in (".mp3", ".wav"):
                srcs.setdefault(p.stem, p)
    for name, (stem, max_s) in MEME.items():
        if stem not in srcs:
            print(f"  missing source for {name} ({stem})")
            continue
        clip = clean_clip(decode(srcs[stem]), max_s)
        save(OUT / "meme" / f"{name}.wav", clip)
        print(f"  meme/{name}.wav  {len(clip) / SR:.2f}s")
    for name, fn in (("boom", boom), ("airhorn", airhorn), ("riser", riser), ("bassdrop", bassdrop), ("ding", ding)):
        x = fn()
        save(OUT / "synth" / f"{name}.wav", x)
        print(f"  synth/{name}.wav {len(x) / SR:.2f}s")


if __name__ == "__main__":
    main(sys.argv[1:] or ["."])
