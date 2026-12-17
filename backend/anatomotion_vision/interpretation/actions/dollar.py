"""The $1 unistroke recognizer.

Wobbrock, Wilson & Li, *Gestures without libraries, toolkits or training: a $1
recognizer for user interface prototypes*, UIST 2007.

The idea is that a drawn shape can be matched to a stored template by plain
geometry, with no training and no machine learning. Four normalisation steps
make two strokes comparable however fast, however big and (optionally) however
rotated they were drawn:

1. **Resample** the path to a fixed number of evenly spaced points, which
   removes any difference in drawing speed or sampling rate.
2. **Rotate** so the line from the centroid to the first point lies along 0°
   (the "indicative angle"), which removes rotation.
3. **Scale** to a reference square, which removes size.
4. **Translate** the centroid to the origin, which removes position.

Matching is then just the average distance between corresponding points, with a
small search over residual rotation to absorb the error the indicative-angle
step leaves behind. The search is a **golden section search**, as in the paper:
the distance-versus-angle curve has a single minimum in the ±45° window, so
golden section finds it in about ten evaluations instead of sweeping.

**One deliberate departure from the paper.** Step 2 makes recognition rotation
invariant, which is wrong for gestures whose *direction is their meaning* - a
sweep to the right and a sweep to the left are the same shape. Each template
therefore carries `rotation_invariant`; when it is False the indicative-angle
rotation is skipped, and only the small ±45° search applies. The paper raises
exactly this case in its discussion of rotation invariance.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

Point = tuple[float, float]

# Paper defaults.
N_POINTS = 64
SQUARE_SIZE = 250.0
ANGLE_RANGE = math.radians(45.0)
ANGLE_PRECISION = math.radians(2.0)
PHI = 0.5 * (-1.0 + math.sqrt(5.0))  # golden ratio
# Longest possible distance between two points inside the reference square,
# used to turn a distance into a 0..1 score.
HALF_DIAGONAL = 0.5 * math.sqrt(SQUARE_SIZE**2 + SQUARE_SIZE**2)


# ---- geometry helpers ---------------------------------------------------------


def path_length(points: list[Point]) -> float:
    return sum(math.dist(points[i - 1], points[i]) for i in range(1, len(points)))


def resample(points: list[Point], n: int = N_POINTS) -> list[Point]:
    """Even spacing along the path, `n` points, first and last preserved."""
    if len(points) < 2:
        return list(points)
    interval = path_length(points) / (n - 1)
    if interval <= 0:
        return [points[0]] * n
    out = [points[0]]
    acc = 0.0
    src = list(points)
    i = 1
    while i < len(src):
        prev, cur = src[i - 1], src[i]
        d = math.dist(prev, cur)
        if acc + d >= interval:
            t = (interval - acc) / d if d else 0.0
            new = (prev[0] + t * (cur[0] - prev[0]), prev[1] + t * (cur[1] - prev[1]))
            out.append(new)
            src.insert(i, new)  # continue from the point we just added
            acc = 0.0
        else:
            acc += d
        i += 1
    while len(out) < n:  # floating-point shortfall on the last step
        out.append(src[-1])
    return out[:n]


def centroid(points: list[Point]) -> Point:
    n = len(points)
    return (sum(p[0] for p in points) / n, sum(p[1] for p in points) / n)


def indicative_angle(points: list[Point]) -> float:
    c = centroid(points)
    return math.atan2(c[1] - points[0][1], c[0] - points[0][0])


def rotate_by(points: list[Point], radians: float) -> list[Point]:
    c = centroid(points)
    cos, sin = math.cos(radians), math.sin(radians)
    return [
        (
            (p[0] - c[0]) * cos - (p[1] - c[1]) * sin + c[0],
            (p[0] - c[0]) * sin + (p[1] - c[1]) * cos + c[1],
        )
        for p in points
    ]


#: Below this width-to-height ratio a gesture counts as one-dimensional.
THIN_RATIO = 0.30


def scale_to_square(points: list[Point], size: float = SQUARE_SIZE) -> list[Point]:
    """Scale the bounding box to the reference square.

    **One-dimensional gestures are scaled uniformly instead.** Stretching a
    nearly straight stroke to a square would magnify the hand tremor across its
    thin axis - a 2 % wobble on a 100 % long sweep becomes a 50 % wobble - and
    the stroke stops looking like a line. The $1 paper raises exactly this case;
    the fix is to keep the aspect ratio when the bounding box is thin. Templates
    and candidates both pass through here, so they stay comparable.
    """
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    width = max(xs) - min(xs)
    height = max(ys) - min(ys)
    longest = max(width, height)
    if longest <= 1e-9:
        return list(points)
    if min(width, height) / longest < THIN_RATIO:
        factor = size / longest
        return [(p[0] * factor, p[1] * factor) for p in points]
    return [(p[0] * size / width, p[1] * size / height) for p in points]


def translate_to_origin(points: list[Point]) -> list[Point]:
    c = centroid(points)
    return [(p[0] - c[0], p[1] - c[1]) for p in points]


def path_distance(a: list[Point], b: list[Point]) -> float:
    """Average distance between corresponding points."""
    return sum(math.dist(p, q) for p, q in zip(a, b)) / len(a)


def distance_at_angle(points: list[Point], template: list[Point], radians: float) -> float:
    return path_distance(rotate_by(points, radians), template)


def distance_at_best_angle(points: list[Point], template: list[Point]) -> float:
    """Golden section search for the rotation that fits best, in ±45°."""
    lo, hi = -ANGLE_RANGE, ANGLE_RANGE
    x1 = PHI * lo + (1 - PHI) * hi
    f1 = distance_at_angle(points, template, x1)
    x2 = (1 - PHI) * lo + PHI * hi
    f2 = distance_at_angle(points, template, x2)
    while abs(hi - lo) > ANGLE_PRECISION:
        if f1 < f2:
            hi, x2, f2 = x2, x1, f1
            x1 = PHI * lo + (1 - PHI) * hi
            f1 = distance_at_angle(points, template, x1)
        else:
            lo, x1, f1 = x1, x2, f2
            x2 = (1 - PHI) * lo + PHI * hi
            f2 = distance_at_angle(points, template, x2)
    return min(f1, f2)


def normalize(points: list[Point], rotation_invariant: bool = True) -> list[Point]:
    """The four preprocessing steps, in order."""
    pts = resample(points)
    if rotation_invariant:
        pts = rotate_by(pts, -indicative_angle(pts))
    pts = scale_to_square(pts)
    return translate_to_origin(pts)


# ---- recognizer ------------------------------------------------------------------


@dataclass
class Template:
    name: str
    points: list[Point]
    #: False for gestures whose direction *is* their meaning (a sweep right vs left).
    rotation_invariant: bool = True
    normalized: list[Point] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.normalized:
            self.normalized = normalize(self.points, self.rotation_invariant)


@dataclass(frozen=True)
class Result:
    name: str
    #: 0..1, where 1 is a perfect match. Compare against a threshold.
    score: float


class DollarRecognizer:
    def __init__(self, templates: list[Template] | None = None) -> None:
        self.templates: list[Template] = list(templates or [])

    def add(self, template: Template) -> None:
        self.templates.append(template)

    def recognize(self, points: list[Point]) -> Result | None:
        """Best-matching template for a drawn path, or None if there are none."""
        if len(points) < 2 or not self.templates:
            return None
        # Rotation-invariant and direction-sensitive templates need differently
        # normalised candidates, so prepare both once rather than per template.
        candidates = {
            True: normalize(points, rotation_invariant=True),
            False: normalize(points, rotation_invariant=False),
        }
        best_name, best_distance = None, math.inf
        for template in self.templates:
            d = distance_at_best_angle(candidates[template.rotation_invariant], template.normalized)
            if d < best_distance:
                best_name, best_distance = template.name, d
        if best_name is None:
            return None
        return Result(best_name, max(0.0, 1.0 - best_distance / HALF_DIAGONAL))
