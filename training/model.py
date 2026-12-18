"""The organ-card network: one small CNN that classifies **and** locates.

Trained from scratch - no pretrained backbone, no fine-tuning. The whole point
of the comparison in the report is that a purpose-built 250 000-parameter
network, trained on data we generated ourselves, is enough for this job, and
that it runs inside the existing `cv2.dnn` runtime with no new dependency at
all. A pretrained ResNet would make the training section meaningless.

## Shape

    112 x 112 x 3
      -> 5 x [Conv 3x3, BatchNorm, ReLU, MaxPool 2]      112 -> 3
      -> flatten -> Linear 128 -> ReLU -> Dropout
      -> head A: 7 logits   (6 organs + background)
      -> head B: 4 numbers  (cx, cy, w, h), through a sigmoid

Two heads on one trunk, because the two questions share almost all their
evidence: whatever tells you *that* this is the kidney card also tells you
*where* it is. Training them together is what "classify + locate" means here,
and it is why the box head needs so few parameters of its own.

## Why the box is a sigmoid

The box is in fractions of the image, so every valid answer is in 0..1. Saying
that in the architecture rather than hoping the regression learns it means the
model cannot waste capacity discovering the edges of the image, and cannot emit
a box off the side of the frame.

## Why MaxPool and not stride

Nothing principled - MaxPool kept the code the plainest to read, and at this
size the difference is lost in the noise between runs.
"""

from __future__ import annotations

import torch
from torch import nn

#: Input side, in pixels. Must match `build_dataset.SIZE` and the ONNX export.
SIZE = 112
ORGANS = ["heart", "brain", "lungs", "liver", "kidney", "arm"]
CLASSES = [*ORGANS, "background"]
BACKGROUND = len(ORGANS)

#: Images are fed as **BGR**, the order OpenCV reads and the order the dataset
#: was built in, scaled to -1..1. `cv2.dnn.blobFromImage(img, 1/127.5, (112,112),
#: (127.5,)*3, swapRB=False)` produces exactly this, which is how the service
#: avoids a second preprocessing path that could silently disagree.
MEAN = 127.5
SCALE = 127.5


def block(cin: int, cout: int) -> nn.Sequential:
    return nn.Sequential(
        nn.Conv2d(cin, cout, 3, padding=1, bias=False),
        nn.BatchNorm2d(cout),
        nn.ReLU(inplace=True),
        nn.MaxPool2d(2),
    )


class CardNet(nn.Module):
    def __init__(self, num_classes: int = len(CLASSES), width: tuple[int, ...] = (16, 32, 48, 64, 96)) -> None:
        super().__init__()
        chans = (3, *width)
        self.trunk = nn.Sequential(*[block(chans[i], chans[i + 1]) for i in range(len(width))])
        side = SIZE
        for _ in width:
            side //= 2
        self.flat = width[-1] * side * side
        self.neck = nn.Sequential(
            nn.Flatten(),
            nn.Linear(self.flat, 128),
            nn.ReLU(inplace=True),
            nn.Dropout(0.25),
        )
        self.classify = nn.Linear(128, num_classes)
        self.locate = nn.Linear(128, 4)

    def forward(self, x: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor]:
        features = self.neck(self.trunk(x))
        return self.classify(features), torch.sigmoid(self.locate(features))


class CardLoss(nn.Module):
    """Cross-entropy for *what*, smooth L1 for *where*.

    The box loss is applied **only to images that contain a card**. A background
    image has no box, and asking the network to predict one would teach it to
    emit something plausible for empty frames - exactly the behaviour that makes
    a detector open a module when nobody held anything up.
    """

    def __init__(self, box_weight: float = 5.0) -> None:
        super().__init__()
        self.box_weight = box_weight
        self.ce = nn.CrossEntropyLoss()
        self.l1 = nn.SmoothL1Loss(reduction="none")

    def forward(self, logits, boxes, labels, target_boxes):
        cls = self.ce(logits, labels)
        positive = (labels != BACKGROUND).float().unsqueeze(1)
        count = positive.sum().clamp(min=1.0)
        box = (self.l1(boxes, target_boxes) * positive).sum() / (count * 4)
        return cls + self.box_weight * box, cls.detach(), box.detach()


def iou(a: torch.Tensor, b: torch.Tensor) -> torch.Tensor:
    """Intersection over union for (cx, cy, w, h) boxes, row by row."""

    def corners(t: torch.Tensor) -> tuple[torch.Tensor, ...]:
        cx, cy, w, h = t.unbind(-1)
        return cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2

    ax0, ay0, ax1, ay1 = corners(a)
    bx0, by0, bx1, by1 = corners(b)
    ix = (torch.minimum(ax1, bx1) - torch.maximum(ax0, bx0)).clamp(min=0)
    iy = (torch.minimum(ay1, by1) - torch.maximum(ay0, by0)).clamp(min=0)
    inter = ix * iy
    union = (ax1 - ax0) * (ay1 - ay0) + (bx1 - bx0) * (by1 - by0) - inter
    return inter / union.clamp(min=1e-9)
