"""Face perception: one pipeline, three features.

Items 6, 7 and 8 all need the camera looking at a face, so the work is done
**once** and read three ways:

* :class:`~.identify.FaceIdentifier` - who you are (item 6), and the blink that
  proves you are a person and not a photo;
* the blendshapes from :class:`~.landmarks.FaceTracker` - your expression
  (item 7);
* the iris landmarks from the same tracker - where you are looking (item 8).

That sharing is why the three items together cost barely more than one.
"""

from .identify import FaceIdentifier, cosine_similarity
from .landmarks import FaceObservation, FaceTracker

__all__ = ["FaceIdentifier", "FaceObservation", "FaceTracker", "cosine_similarity"]
