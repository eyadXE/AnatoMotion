#!/usr/bin/env python3
"""Train the organ-card network and export it for `cv2.dnn`.

    python build_dataset.py          # once: synthesise train.npz / val.npz
    python train.py --epochs 25      # trains, reports, writes organ_cards.onnx

The notebook `organ_cards.ipynb` walks through exactly these steps with the
plots and the commentary. Everything mechanical lives here so that the notebook
can stay readable and so the same code is what actually produced the weights -
a notebook that quietly differs from the training script is how a report ends
up describing a model nobody shipped.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

from model import BACKGROUND, CLASSES, MEAN, SCALE, SIZE, CardLoss, CardNet, iou

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OUT = ROOT / "out"


# ---- data ---------------------------------------------------------------------


def load_split(name: str) -> TensorDataset:
    """One split, preprocessed exactly the way the service will preprocess frames.

    HWC uint8 BGR  ->  CHW float32, scaled to -1..1.

    The scaling constants are shared with `model.py` rather than written out
    again here: a training/serving skew in the normalisation is invisible in the
    metrics and fatal in the demo.
    """
    path = DATA / f"{name}.npz"
    if not path.exists():
        raise SystemExit(f"{path} is missing - run `python build_dataset.py` first.")
    blob = np.load(path)
    images = torch.from_numpy(blob["images"]).permute(0, 3, 1, 2).float()
    images = (images - MEAN) / SCALE
    return TensorDataset(images, torch.from_numpy(blob["labels"]), torch.from_numpy(blob["boxes"]))


# ---- one epoch ------------------------------------------------------------------


def train_one_epoch(model: nn.Module, loader: DataLoader, criterion, optimiser, device) -> dict:
    model.train()
    totals = {"loss": 0.0, "cls": 0.0, "box": 0.0, "n": 0}
    for images, labels, boxes in loader:
        images, labels, boxes = images.to(device), labels.to(device), boxes.to(device)
        optimiser.zero_grad(set_to_none=True)
        logits, predicted = model(images)
        loss, cls, box = criterion(logits, predicted, labels, boxes)
        loss.backward()
        optimiser.step()
        n = labels.size(0)
        totals["loss"] += float(loss.detach()) * n
        totals["cls"] += float(cls) * n
        totals["box"] += float(box) * n
        totals["n"] += n
    return {k: totals[k] / totals["n"] for k in ("loss", "cls", "box")}


@torch.no_grad()
def evaluate(model: nn.Module, loader: DataLoader, criterion, device) -> dict:
    """Loss, accuracy, and the box quality on the images that have a box."""
    model.eval()
    totals = {"loss": 0.0, "cls": 0.0, "box": 0.0, "n": 0, "correct": 0}
    ious: list[torch.Tensor] = []
    confusion = torch.zeros(len(CLASSES), len(CLASSES), dtype=torch.long)
    for images, labels, boxes in loader:
        images, labels, boxes = images.to(device), labels.to(device), boxes.to(device)
        logits, predicted = model(images)
        loss, cls, box = criterion(logits, predicted, labels, boxes)
        n = labels.size(0)
        totals["loss"] += float(loss) * n
        totals["cls"] += float(cls) * n
        totals["box"] += float(box) * n
        totals["n"] += n
        guess = logits.argmax(1)
        totals["correct"] += int((guess == labels).sum())
        for t, g in zip(labels.cpu(), guess.cpu()):
            confusion[t, g] += 1
        positive = labels != BACKGROUND
        if positive.any():
            ious.append(iou(predicted[positive], boxes[positive]).cpu())
    out = {k: totals[k] / totals["n"] for k in ("loss", "cls", "box")}
    out["accuracy"] = totals["correct"] / totals["n"]
    merged = torch.cat(ious) if ious else torch.zeros(1)
    out["iou"] = float(merged.mean())
    out["iou_at_50"] = float((merged >= 0.5).float().mean())
    out["confusion"] = confusion.tolist()
    return out


# ---- export ---------------------------------------------------------------------


def export_onnx(model: nn.Module, path: Path) -> Path:
    """Write the ONNX the service loads with `cv2.dnn.readNetFromONNX`.

    Opset 12 and a fixed batch of 1: OpenCV's importer is not the same thing as
    onnxruntime, and the safest export is the least adventurous one. The two
    outputs are named, so the service reads them by name rather than by the
    order the exporter happened to pick.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    model.eval().cpu()
    torch.onnx.export(
        model,
        torch.zeros(1, 3, SIZE, SIZE),
        str(path),
        input_names=["image"],
        output_names=["logits", "box"],
        opset_version=12,
        dynamo=False,
    )
    return path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--epochs", type=int, default=25)
    ap.add_argument("--batch", type=int, default=64)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", type=Path, default=OUT / "organ_cards.onnx")
    args = ap.parse_args()

    OUT.mkdir(parents=True, exist_ok=True)
    torch.manual_seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    train = DataLoader(load_split("train"), batch_size=args.batch, shuffle=True)
    val = DataLoader(load_split("val"), batch_size=args.batch)

    model = CardNet().to(device)
    criterion = CardLoss()
    optimiser = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-4)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(optimiser, T_max=args.epochs)

    params = sum(p.numel() for p in model.parameters())
    print(f"{params:,} parameters, {device}, {len(train.dataset)} train / {len(val.dataset)} val\n")

    history = []
    best = 0.0
    for epoch in range(1, args.epochs + 1):
        tr = train_one_epoch(model, train, criterion, optimiser, device)
        ev = evaluate(model, val, criterion, device)
        schedule.step()
        history.append({"epoch": epoch, "train": tr, "val": {k: v for k, v in ev.items() if k != "confusion"}})
        print(
            f"epoch {epoch:3d}  train {tr['loss']:.4f}  val {ev['loss']:.4f}"
            f"  acc {ev['accuracy'] * 100:5.1f}%  IoU {ev['iou']:.3f}"
        )
        if ev["accuracy"] >= best:
            best = ev["accuracy"]
            torch.save(model.state_dict(), OUT / "organ_cards.pt")

    (OUT / "history.json").write_text(json.dumps(history, indent=2) + "\n")
    model.load_state_dict(torch.load(OUT / "organ_cards.pt"))
    final = evaluate(model, val, criterion, device)
    (OUT / "metrics.json").write_text(
        json.dumps({"classes": CLASSES, "parameters": params, **final}, indent=2) + "\n"
    )
    export_onnx(model, args.out)
    print(f"\nbest accuracy {final['accuracy'] * 100:.1f}%, IoU {final['iou']:.3f}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
