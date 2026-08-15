from pathlib import Path

import cv2
import numpy as np


ROOT = Path(__file__).resolve().parents[3]
INPUT_DIR = ROOT / "doc" / "PCB"
OUTPUT_DIR = ROOT / "easyeda" / "TD4-v1.3-REPLICA" / "reference"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

WIDTH_PX = 3000
HEIGHT_PX = 2000
DESTINATION = np.float32(
    [[0, 0], [WIDTH_PX - 1, 0], [WIDTH_PX - 1, HEIGHT_PX - 1], [0, HEIGHT_PX - 1]]
)

REFERENCES = {
    "top": {
        "file": INPUT_DIR / "top.JPG",
        "corners": np.float32([[556, 573], [3486, 565], [3903, 2574], [234, 2658]]),
        "mirror": False,
    },
    "bottom": {
        "file": INPUT_DIR / "bottom.JPG",
        "corners": np.float32([[523, 469], [3544, 436], [3915, 2561], [149, 2548]]),
        "mirror": True,
    },
}


for name, reference in REFERENCES.items():
    image = cv2.imread(str(reference["file"]), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"无法读取参考照片：{reference['file']}")
    matrix = cv2.getPerspectiveTransform(reference["corners"], DESTINATION)
    rectified = cv2.warpPerspective(image, matrix, (WIDTH_PX, HEIGHT_PX), flags=cv2.INTER_CUBIC)
    if reference["mirror"]:
        rectified = cv2.flip(rectified, 1)
    target = OUTPUT_DIR / f"td4-{name}-rectified.png"
    if not cv2.imwrite(str(target), rectified):
        raise RuntimeError(f"无法保存校正图像：{target}")
    print(f"{name}: {target} ({WIDTH_PX}x{HEIGHT_PX}, 20 px/mm)")
