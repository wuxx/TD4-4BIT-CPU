from pathlib import Path

import cv2
import numpy as np
from skimage.filters import sato


ROOT = Path(__file__).resolve().parents[3]
REFERENCE_DIR = ROOT / "easyeda" / "TD4-v1.3-REPLICA" / "reference"


def build_mask(name: str) -> None:
    source = REFERENCE_DIR / f"td4-{name}-registered.png"
    image = cv2.imread(str(source), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取：{source}")
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    lightness = lab[:, :, 0]
    background = cv2.morphologyEx(
        lightness,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (25, 25)),
    )
    darkness = cv2.subtract(background, lightness)
    darkness = cv2.GaussianBlur(darkness, (3, 3), 0)
    heatmap = cv2.applyColorMap(cv2.normalize(darkness, None, 0, 255, cv2.NORM_MINMAX), cv2.COLORMAP_TURBO)
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{name}-copper-darkness.png"), heatmap)
    panels = []
    for threshold in (5, 8, 11, 14, 17, 20):
        mask = np.where(darkness >= threshold, 255, 0).astype(np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
        canvas = cv2.cvtColor(mask, cv2.COLOR_GRAY2BGR)
        cv2.putText(
            canvas,
            f"threshold={threshold}",
            (30, 65),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.5,
            (0, 0, 255),
            3,
            cv2.LINE_AA,
        )
        panels.append(cv2.resize(canvas, (1500, 1000), interpolation=cv2.INTER_AREA))
    montage = np.vstack([np.hstack(panels[:3]), np.hstack(panels[3:])])
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{name}-copper-mask-montage.png"), montage)
    normalized = cv2.normalize(lightness, None, 0.0, 1.0, cv2.NORM_MINMAX).astype(np.float32)
    ridge = sato(normalized, sigmas=(1, 2, 3), black_ridges=True)
    ridge = np.nan_to_num(ridge, nan=0.0, posinf=0.0, neginf=0.0)
    ridge_u8 = cv2.normalize(ridge, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{name}-sato-ridge.png"), ridge_u8)
    ridge_panels = []
    for percentile in (82, 86, 90, 93, 96, 98):
        level = float(np.percentile(ridge, percentile))
        ridge_mask = np.where(ridge >= level, 255, 0).astype(np.uint8)
        canvas = cv2.cvtColor(ridge_mask, cv2.COLOR_GRAY2BGR)
        cv2.putText(
            canvas,
            f"percentile={percentile}",
            (30, 65),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.5,
            (0, 0, 255),
            3,
            cv2.LINE_AA,
        )
        ridge_panels.append(cv2.resize(canvas, (1500, 1000), interpolation=cv2.INTER_AREA))
    ridge_montage = np.vstack([np.hstack(ridge_panels[:3]), np.hstack(ridge_panels[3:])])
    cv2.imwrite(str(REFERENCE_DIR / f"td4-{name}-sato-montage.png"), ridge_montage)


for side in ("top", "bottom"):
    build_mask(side)
