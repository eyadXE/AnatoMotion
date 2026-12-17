#!/usr/bin/env python
"""Train the YOLO pen detector and export it for the app (Phase IV item 4).

Training needs Ultralytics and PyTorch; **the app does not**. Inference runs on
`cv2.dnn`, which reads the exported ONNX file directly, so nothing but OpenCV is
needed to *use* the model. Install the training tools in their own environment:

    # once, on the machine with the GPU (GTX 1050 Ti = Pascal = cu126 wheels)
    uv pip install "torch==2.14.0" "torchvision==0.29.0" --index-url https://download.pytorch.org/whl/cu126
    uv pip install ultralytics

Then:

    cd backend
    uv run python tools/train_pen.py --data datasets/pen/data.yaml --epochs 80

`data.yaml` is what Roboflow exports next to the images::

    path: datasets/pen
    train: train/images
    val: valid/images
    names: { 0: pen }

The script trains, reports mAP50, exports ONNX at the app's input size and
copies it to `models/pen_yolo.onnx`, which is where `pen.yolo.model` looks.

Targets from SPEC §7.2: **mAP50 ≥ 0.85** on the validation split, and inference
at 416 px within the frame budget. If 4 GB of VRAM runs out, drop `--batch` to 4.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True, help="dataset YAML (Roboflow YOLOv8 export)")
    parser.add_argument("--model", default="yolo11n.pt", help="starting weights (yolo11n.pt or yolov8n.pt)")
    parser.add_argument("--epochs", type=int, default=80)
    parser.add_argument("--batch", type=int, default=8)
    parser.add_argument("--train-imgsz", type=int, default=640, help="training resolution")
    parser.add_argument("--imgsz", type=int, default=416, help="export resolution; must match pen.yolo.imgsz")
    parser.add_argument("--device", default="0", help="GPU index, or 'cpu'")
    parser.add_argument("--out", type=Path, default=BACKEND_ROOT / "models" / "pen_yolo.onnx")
    args = parser.parse_args()

    try:
        from ultralytics import YOLO
    except ImportError:
        sys.exit(
            "ultralytics is not installed. It is only needed for training:\n"
            "  uv pip install ultralytics\n"
            "The app itself runs the exported .onnx through OpenCV and needs neither."
        )

    if not args.data.exists():
        sys.exit(f"dataset file not found: {args.data}")

    model = YOLO(args.model)
    model.train(
        data=str(args.data),
        epochs=args.epochs,
        batch=args.batch,
        imgsz=args.train_imgsz,
        device=args.device,
        workers=4,
        # Pascal cards are very slow at FP16: train and export in FP32.
        half=False,
        project=str(BACKEND_ROOT / "runs"),
        name="pen",
        exist_ok=True,
    )

    metrics = model.val(data=str(args.data), imgsz=args.train_imgsz, device=args.device)
    try:
        map50 = float(metrics.box.map50)
        print(f"\nmAP50 = {map50:.3f} (target >= 0.85)")
        if map50 < 0.85:
            print("Below target. More frames of the hard cases usually helps most:")
            print("  dim light, motion blur, the pen half-hidden, cluttered backgrounds.")
    except AttributeError:
        pass

    exported = Path(model.export(format="onnx", imgsz=args.imgsz, opset=12, simplify=True, half=False))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(exported, args.out)
    print(f"\nexported {exported}\ncopied to {args.out}")
    print(f"Set pen.yolo.imgsz: {args.imgsz} in config/default.yaml if you changed it.")


if __name__ == "__main__":
    main()
