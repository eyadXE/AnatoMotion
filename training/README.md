# `training/` — the organ-card CNN

The object route to a module (Phase IV item 2): a student holds an organ card up
to the camera and the app opens **that module**, in one step, where the gesture
route takes two.

Everything here is separate from the service on purpose. The service runs the
exported ONNX through `cv2.dnn`, which it already uses for the pen detector, so
**PyTorch is never a runtime dependency** — it only lives in this folder.

| file | what it does |
|---|---|
| `make_cards.py` | draws the six cards into `cards/` (plus `sheet.png` to print) |
| `build_dataset.py` | synthesises ~5 100 simulated photographs of them |
| `model.py` | the network: one trunk, a classify head and a locate head |
| `train.py` | the training loop, metrics and ONNX export, as a CLI |
| `organ_cards.ipynb` | the same thing with the commentary and the plots |
| `check_live.py` | points a real webcam at a real card — the test that can fail |
| `out/` | the trained model, the metrics, and the figures |

## Run it

```bash
cd training
uv sync                            # CPU PyTorch; ~1.6 GB of venv
uv run python make_cards.py
uv run python build_dataset.py
uv run jupyter lab organ_cards.ipynb
```

or, without the notebook:

```bash
uv run python train.py --epochs 20
```

Either way the last step writes `out/organ_cards.onnx`; the notebook also copies
it into `backend/models/`, which is where the service looks for it.

`training/data/` is **not** committed — 158 MB, and `build_dataset.py`
reproduces it exactly from a fixed seed. `out/organ_cards.onnx` **is** committed
(861 KB), so the object route works from a clone with no training run.

## The result, and how to read it

| | |
|---|---|
| Parameters | 214,459 |
| Validation accuracy | 99.3 % |
| Mean IoU | 0.63 |
| Training | ~5 min, laptop CPU |

The validation set came from the same generator as the training set. That 99.3 %
says the model learned the generator; it does **not** say the object route works
in a room. `check_live.py` is the only thing here that can tell you that.

The full argument, the limitations, and the code walk-through are in
[`../docs/requirements/09-organ-cards.md`](../docs/requirements/09-organ-cards.md).

## The cards

`cards/` holds one PNG per organ and a contact sheet. Show one on a phone or
print the sheet. They are designed rather than photographed, for the same reason
an ArUco marker is: a wide band of one saturated colour (the cue that survives
blur), a white panel inside it (a hard edge against any wall), and the organ
picture on that white.
