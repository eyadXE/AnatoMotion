"""The six stroke templates, generated rather than hand-typed.

Generating them from parametric curves keeps them exact, reproducible and easy
to re-tune, and the file stays readable. Coordinates are in a 0..1 box with y
pointing **down**, matching screen and camera coordinates.

======================  ======================  ==================================
Stroke                  Drawn with              Bound to (default)
======================  ======================  ==================================
``circle``              the pen (object)        reset the view
``check``               the pen (object)        submit / confirm
``cross``               the pen (object)        clear the selection
``question``            the pen (object)        show help
``sweep_right``         the hand (skeleton)     back
``sweep_left``          the hand (skeleton)     next part
======================  ======================  ==================================

The two sweeps are **not** rotation invariant: a sweep right and a sweep left
are the same shape, and only their direction separates them (see `dollar.py`).
"""

from __future__ import annotations

import math

from .dollar import Point, Template


def _arc(cx: float, cy: float, r: float, start_deg: float, end_deg: float, n: int = 28) -> list[Point]:
    return [
        (
            cx + r * math.cos(math.radians(start_deg + (end_deg - start_deg) * i / (n - 1))),
            cy + r * math.sin(math.radians(start_deg + (end_deg - start_deg) * i / (n - 1))),
        )
        for i in range(n)
    ]


def _line(a: Point, b: Point, n: int = 12) -> list[Point]:
    return [(a[0] + (b[0] - a[0]) * i / (n - 1), a[1] + (b[1] - a[1]) * i / (n - 1)) for i in range(n)]


def _polyline(points: list[Point], per_segment: int = 12) -> list[Point]:
    out: list[Point] = []
    for i in range(1, len(points)):
        seg = _line(points[i - 1], points[i], per_segment)
        out.extend(seg if i == 1 else seg[1:])
    return out


#: A closed circle, drawn clockwise from the top.
CIRCLE: list[Point] = _arc(0.5, 0.5, 0.5, -90, 270, 40)

#: A tick: short stroke down-right, then a long one up-right.
CHECK: list[Point] = _polyline([(0.0, 0.45), (0.30, 0.95), (1.0, 0.0)], 16)

#: An X in one stroke: down the first diagonal, across, down the second.
CROSS: list[Point] = _polyline([(0.0, 0.0), (1.0, 1.0), (1.0, 0.0), (0.0, 1.0)], 14)

#: A question mark without the dot: a hook over the top, then a short tail.
QUESTION: list[Point] = _arc(0.5, 0.33, 0.33, 180, -40, 26) + _line((0.5, 0.62), (0.5, 1.0), 10)

#: A straight sweep. Direction carries the meaning, so rotation is not normalised.
SWEEP_RIGHT: list[Point] = _line((0.0, 0.5), (1.0, 0.5), 24)
SWEEP_LEFT: list[Point] = _line((1.0, 0.5), (0.0, 0.5), 24)


def pen_templates() -> list[Template]:
    """Strokes drawn with the tracked **object** (the pen tip)."""
    return [
        Template("circle", CIRCLE),
        Template("check", CHECK),
        Template("cross", CROSS),
        Template("question", QUESTION),
    ]


def hand_templates() -> list[Template]:
    """Strokes drawn with the **skeleton** (the non-dominant wrist)."""
    return [
        Template("sweep_right", SWEEP_RIGHT, rotation_invariant=False),
        Template("sweep_left", SWEEP_LEFT, rotation_invariant=False),
    ]


ALL_NAMES = [t.name for t in pen_templates() + hand_templates()]
