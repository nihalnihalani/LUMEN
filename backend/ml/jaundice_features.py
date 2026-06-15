"""
Calibration-card colour feature extraction for neonatal jaundice grading.

The LUMEN jaundice images are 512x512 photos of a printed colour-reference card with
a rectangular window cut out over the infant's skin. We exploit the card the way
smartphone transcutaneous-bilirubinometry pipelines do (BiliCam / Picterus style):

  1. White-balance the whole frame using the bright near-neutral patches on the card.
  2. Pull the central skin window, keep skin-like pixels, and summarise their colour
     (white-balanced RGB, CIE-Lab a*/b*, chroma, yellowness ratios, spread).

These ~30 features feed a gradient-boosted classifier that runs in well under a
millisecond on-device and is ensembled with the Qwen3-VL-4B + LUMEN-Q vision pass.

Used by train_jaundice_gbm.py (training) and evaluate_gguf_runtime.py (ensemble eval).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

# Feature names, in a fixed order, so training and inference agree.
FEATURE_NAMES = [
    # white-balance gains actually applied (illuminant proxy)
    "wb_gain_r", "wb_gain_g", "wb_gain_b", "wb_n_white_frac",
    # skin region size / how confident the crop is
    "skin_pixel_frac",
    # white-balanced skin RGB summaries
    "skin_r_mean", "skin_g_mean", "skin_b_mean",
    "skin_r_med", "skin_g_med", "skin_b_med",
    "skin_r_p10", "skin_r_p90", "skin_b_p10", "skin_b_p90",
    "skin_r_std", "skin_g_std", "skin_b_std",
    # derived yellowness / colour-opponent features
    "rb_diff", "gb_diff", "rg_diff", "yellow_idx",          # (R-B), (G-B), (R-G), ((R+G)/2 - B)
    "r_over_b", "g_over_b", "rg_over_b",                     # ratios
    # CIE-Lab of the mean skin colour (b* is the blue<->yellow axis)
    "lab_L", "lab_a", "lab_b",
    # HSV of the mean skin colour
    "hsv_h", "hsv_s", "hsv_v",
    # chroma / saturation summaries
    "chroma_mean", "chroma_std",
]


def _srgb_to_lab(rgb: np.ndarray) -> tuple[float, float, float]:
    """rgb in 0..255 -> CIE-Lab (D65)."""
    c = np.clip(rgb, 0, 255) / 255.0
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    m = np.array([
        [0.4124564, 0.3575761, 0.1804375],
        [0.2126729, 0.7151522, 0.0721750],
        [0.0193339, 0.1191920, 0.9503041],
    ])
    xyz = m @ c
    xyz = xyz / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    L = 116.0 * f[1] - 16.0
    a = 500.0 * (f[0] - f[1])
    b = 200.0 * (f[1] - f[2])
    return float(L), float(a), float(b)


def _rgb_to_hsv(rgb: np.ndarray) -> tuple[float, float, float]:
    r, g, b = np.clip(rgb, 0, 255) / 255.0
    mx, mn = max(r, g, b), min(r, g, b)
    d = mx - mn
    if d == 0:
        h = 0.0
    elif mx == r:
        h = (60 * ((g - b) / d) + 360) % 360
    elif mx == g:
        h = (60 * ((b - r) / d) + 120) % 360
    else:
        h = (60 * ((r - g) / d) + 240) % 360
    s = 0.0 if mx == 0 else d / mx
    return float(h), float(s), float(mx)


def _white_balance(img: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Scale channels so the bright near-neutral card pixels become white.

    Returns (corrected_image_float, gains[3], white_pixel_fraction).
    """
    mx = img.max(axis=2)
    mn = img.min(axis=2)
    # bright + low-saturation pixels = the white card border / white patches
    mask = (mn > 170) & ((mx - mn) < 28)
    frac = float(mask.mean())
    if frac < 0.005:  # not enough white reference -> fall back to gray-world
        means = img.reshape(-1, 3).mean(axis=0)
    else:
        means = img[mask].mean(axis=0)
    means = np.maximum(means, 1.0)
    gains = means.mean() / means        # equalise channels, keep overall brightness
    corrected = np.clip(img * gains, 0, 255)
    return corrected, gains.astype(np.float32), frac


def _skin_pixels(corrected: np.ndarray) -> tuple[np.ndarray, float]:
    """Pull skin-like pixels from the central window of the (white-balanced) frame."""
    h, w, _ = corrected.shape
    # generous central crop -- the cut-out window sits in the middle of the card
    y0, y1 = int(h * 0.27), int(h * 0.73)
    x0, x1 = int(w * 0.27), int(w * 0.73)
    crop = corrected[y0:y1, x0:x1].reshape(-1, 3)
    r, g, b = crop[:, 0], crop[:, 1], crop[:, 2]
    mx = crop.max(axis=1)
    mn = crop.min(axis=1)
    # skin: warm (R highest), not the white card edge, not a dark shadow, not a
    # saturated primary patch leaking in.
    skin = (
        (r >= g) & (g >= b - 8) &          # warm-ish ordering (jaundice keeps R,G high)
        (r > 60) & (mx < 250) & (mn < 245) &
        (mx > 40) &
        ((mx - mn) < 130)                  # exclude vivid red/blue/green/magenta patches
    )
    frac = float(skin.mean())
    if frac < 0.05:
        # window misaligned -> fall back to the median-bright half of the crop
        bright = mx > np.median(mx)
        return crop[bright], frac
    return crop[skin], frac


def extract_features(image) -> np.ndarray:
    """Return a 1-D float32 feature vector (len == len(FEATURE_NAMES)) for one image.

    `image` may be a file path, raw image bytes, or a PIL Image.
    """
    if isinstance(image, Image.Image):
        pil = image
    elif isinstance(image, (bytes, bytearray)):
        import io
        pil = Image.open(io.BytesIO(image))
    else:
        pil = Image.open(image)
    img = np.asarray(pil.convert("RGB"), dtype=np.float32)
    corrected, gains, white_frac = _white_balance(img)
    skin, skin_frac = _skin_pixels(corrected)
    if skin.shape[0] == 0:
        skin = corrected.reshape(-1, 3)

    r, g, b = skin[:, 0], skin[:, 1], skin[:, 2]
    r_mean, g_mean, b_mean = float(r.mean()), float(g.mean()), float(b.mean())
    mean_rgb = np.array([r_mean, g_mean, b_mean])
    lab_L, lab_a, lab_b = _srgb_to_lab(mean_rgb)
    hsv_h, hsv_s, hsv_v = _rgb_to_hsv(mean_rgb)
    chroma = np.sqrt((r - g) ** 2 + (g - b) ** 2 + (b - r) ** 2)

    feats = {
        "wb_gain_r": float(gains[0]), "wb_gain_g": float(gains[1]), "wb_gain_b": float(gains[2]),
        "wb_n_white_frac": white_frac,
        "skin_pixel_frac": skin_frac,
        "skin_r_mean": r_mean, "skin_g_mean": g_mean, "skin_b_mean": b_mean,
        "skin_r_med": float(np.median(r)), "skin_g_med": float(np.median(g)), "skin_b_med": float(np.median(b)),
        "skin_r_p10": float(np.percentile(r, 10)), "skin_r_p90": float(np.percentile(r, 90)),
        "skin_b_p10": float(np.percentile(b, 10)), "skin_b_p90": float(np.percentile(b, 90)),
        "skin_r_std": float(r.std()), "skin_g_std": float(g.std()), "skin_b_std": float(b.std()),
        "rb_diff": r_mean - b_mean, "gb_diff": g_mean - b_mean, "rg_diff": r_mean - g_mean,
        "yellow_idx": (r_mean + g_mean) / 2.0 - b_mean,
        "r_over_b": r_mean / max(b_mean, 1.0), "g_over_b": g_mean / max(b_mean, 1.0),
        "rg_over_b": (r_mean + g_mean) / 2.0 / max(b_mean, 1.0),
        "lab_L": lab_L, "lab_a": lab_a, "lab_b": lab_b,
        "hsv_h": hsv_h, "hsv_s": hsv_s, "hsv_v": hsv_v,
        "chroma_mean": float(chroma.mean()), "chroma_std": float(chroma.std()),
    }
    return np.array([feats[name] for name in FEATURE_NAMES], dtype=np.float32)
