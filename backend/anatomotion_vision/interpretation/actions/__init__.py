"""Action recognition with the $1 unistroke recognizer (Phase IV item 5)."""

from .dollar import DollarRecognizer, Result, Template, resample
from .strokes import StrokeWatcher

__all__ = ["DollarRecognizer", "Result", "Template", "StrokeWatcher", "resample"]
