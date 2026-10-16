"""Minimal V4L2 control access for settings OpenCV doesn't expose (Linux only)."""

from __future__ import annotations

import fcntl
import os
import struct

VIDIOC_G_CTRL = 0xC008561B
VIDIOC_S_CTRL = 0xC008561C
# Lets auto exposure lengthen frames (lower fps) in dim light when 1.
CID_EXPOSURE_AUTO_PRIORITY = 0x009A0903


def get_ctrl(index: int, cid: int) -> int | None:
    try:
        fd = os.open(f"/dev/video{index}", os.O_RDWR)
    except OSError:
        return None
    try:
        res = fcntl.ioctl(fd, VIDIOC_G_CTRL, struct.pack("Ii", cid, 0))
        return struct.unpack("Ii", res)[1]
    except OSError:
        return None
    finally:
        os.close(fd)


def set_ctrl(index: int, cid: int, value: int) -> bool:
    try:
        fd = os.open(f"/dev/video{index}", os.O_RDWR)
    except OSError:
        return False
    try:
        fcntl.ioctl(fd, VIDIOC_S_CTRL, struct.pack("Ii", cid, value))
        return True
    except OSError:
        return False
    finally:
        os.close(fd)
