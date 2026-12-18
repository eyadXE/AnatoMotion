"""The camera maths behind the AR anchor (Phase IV item 3).

The anchor itself is the **organ card**, and it lives in
:mod:`anatomotion_vision.perception.cards` with the detector that finds it.
What is left here is the part that is not specific to any one target: the
pinhole camera, the pose type, and the two conversions that are easy to get
subtly wrong - a rotation matrix to a quaternion, and the reflection that
accounts for the camera image being mirrored.
"""

from .base import AnchorPose, Intrinsics, mirror_pose_x, rotation_to_quaternion

__all__ = ["AnchorPose", "Intrinsics", "mirror_pose_x", "rotation_to_quaternion"]
