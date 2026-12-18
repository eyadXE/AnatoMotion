"""Counting on one hand: hold up 1, 2, 3 or 4 fingers to pick that option.

Pointing at a small target in the air and holding still is the slowest thing in
the whole interface, and in a quiz it is pure overhead: the student has already
decided, and the pointing is a tax on saying so. Counting is how people answer
"which one?" away from a computer, it needs no aim at all, and the four answers
are four shapes rather than four positions - so a shaky pointer cannot pick the
wrong one.

## The shapes

================  ==================================================
``fingers_1``     index only
``fingers_2``     index + middle
``fingers_3``     index + middle + ring
``fingers_4``     all four, **thumb folded in**
================  ==================================================

The thumb must be folded for every count. That is how people count on one hand,
and it is what keeps "four" from being the same shape as a hand resting open in
the frame - which is the single most common accidental pose there is.

Each count is a *held* pose, like the thumbs-up, for the same reason: a hand
passing through "two fingers" on its way somewhere else must not answer a
question. The hold is reported as progress so the student can see the answer
being accepted, and sees it in time to pull out.
"""

from __future__ import annotations

from collections.abc import Callable

from ..features import HandFeatures

#: How many options counting can address. Four is the number of choices a
#: multiple-choice question has here, and the number of fingers on a hand.
COUNTS = (1, 2, 3, 4)


def finger_pose(count: int) -> Callable[[HandFeatures], bool]:
    """A predicate for "exactly `count` fingers up, thumb folded".

    Both halves matter. Without "exactly", a four-finger hand would also read
    as one, two and three at once; without the thumb condition, an open hand
    resting in frame would answer question four.
    """

    def pose(f: HandFeatures) -> bool:
        if f.thumb_extended:
            return False
        extended = list(f.extended)
        # The fingers are ordered index, middle, ring, pinky - and that is the
        # order people raise them, so a count is a prefix of that list.
        if sum(extended) != count:
            return False
        if extended[:count] != [True] * count:
            return False
        # Everything not raised has to be properly curled, not drifting halfway.
        return all(f.curled[i] for i in range(count, 4))

    return pose
