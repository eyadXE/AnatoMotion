# Item 3 — Display an AR object (2 marks)

> **What the brief asks:** *"Display AR Object."*

**Status: built.** The anchor is the **organ card** — the same card that opens
a module. Pose recovery, the geometric gate that finds the card's corners, and
the smoothing are tested without a webcam.

> **What changed after testing on real hardware.** This used to try an ArUco
> marker, then the card, then the open palm. Three ways to fail is not three
> ways to succeed: the palm pose is inherently rough and wobbled badly, the
> marker is a second object to carry, and the organ silently changing which of
> the three it was following made a bad pose impossible to diagnose. The marker
> and palm providers are gone. See §6.

---

> **How it opens now.** The organ stands still to the left in the camera
> picture, leaving the middle to the person's face, and is turned and zoomed with the ordinary gestures. Following the card,
> which most of this document describes, is a choice: the **▣ Card** button.
> A hand holding a card is never still, and in use the organ shook with it.

## 1. What it does

Hold an **organ card** up to the camera — printed from `training/cards/`, or
just shown on a phone screen — and **the organ appears sitting on it, at life
size**, on the live camera image. Turn the card and the heart turns with it.

The card is the same object that opens a module (item 2), which is the point:
one physical thing, two jobs. Show the heart card on the start menu and the
heart module opens; show it in the AR view and you are holding a heart.

In the lecture scenario this is the moment Dr. Hani holds up a card and the
class, watching the projector, sees a heart in his hand at its real 12 cm.
Physically turning an object to rotate it is the most direct mapping in the
whole app (Norman).

---

## 2. The one architectural decision

AR needs the camera image *behind* a 3D object. The backend owns the webcam
(OpenCV has it open for hand and pen tracking) and the browser owns the
renderer. Three ways to resolve that:

| Option | Verdict |
|---|---|
| **A.** Composite in Python — render the organ into the frame server-side | ✗ A second 3D renderer, the GLB models loaded twice, heavy new dependencies |
| **B.** Backend streams **clean video + anchor pose**; the browser composites | ✅ Reuses the renderer, the models and the WebSocket that already exist |
| **C.** Browser opens the camera with `getUserMedia` | ✗ A V4L2 device will not serve two processes, and we would lose hand and pen tracking |

**B.** Two additions, both idle until the AR view is switched on: a clean MJPEG
endpoint (`/camera`, 960×540 at 24 fps, nothing drawn on it — unlike the small
debug `/preview`), and an `anchor` field on the frame message.

```
camera ─┬─► hands + pen ──────────────► gestures, pointer (unchanged)
        ├─► ArUco / palm ──► anchor ──► WebSocket ──┐
        └─► clean JPEG ────────────────► /camera ───┤
                                                     ▼
                                       browser: video behind, organ on top
```

---

## 3. Two anchor providers, one interface

> **History.** This section describes the marker and palm anchors, which were
> removed. What runs today is in *What the card anchor does that the marker did
> not*, below, and in *Holding, sizing and swapping the organ*.

Same pattern the pen uses (colour detector / YOLO detector behind one
interface):

**Marker — the primary.** An ArUco square of **known real size**. Its four
corners in the image, matched to the four corners of a square of that size in
the world, are enough for `solvePnP` to recover a true 6-degree-of-freedom
pose. `IPPE_SQUARE` is the solver made for exactly this case — four coplanar
points on a square — and is both faster and better conditioned than the general
iterative one.

```python
ok, rvec, tvec = cv2.solvePnP(
    self.object_points, image_points, intrinsics.matrix, intrinsics.distortion,
    flags=cv2.SOLVEPNP_IPPE_SQUARE,
)
```

Because the size is known, the pose comes out **in metres**, which is what makes
life size possible.

Tuned for the way it will actually be used — a marker on a phone screen, which
is glossy and backlit:

```python
params.adaptiveThreshWinSizeMin = 3
params.adaptiveThreshWinSizeMax = 43     # a wider sweep than the default
params.adaptiveThreshWinSizeStep = 8
params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
```

**Palm — the fallback.** Rougher, but needs no printout, and reuses the hand
landmarks already computed:

* **Where:** the palm's width in the image against a typical real palm (~8.5 cm)
  gives distance by the pinhole relation `z = f · W / w`; the palm centre then
  back-projects to a 3D point.
* **Which way:** the wrist, the index knuckle and the little-finger knuckle are
  not collinear, so they define a plane. Their cross product is the palm's
  normal, and Gram-Schmidt turns it into an orthonormal basis — a rotation
  matrix.

It is honestly less accurate: the depth rests on an assumed hand size and the
normal is noisy because the three landmarks are close together. Its `conf` is
fixed lower than a marker's so the UI can say so.

---

## 4. The two things that break AR implementations

### Coordinate conventions

OpenCV: +X right, **+Y down**, +Z into the scene. three.js: +X right, **+Y up**,
**+Z towards the viewer**. Getting this wrong is the classic way an overlay ends
up mirrored or upside-down. It is done **once**, as a matrix premultiply rather
than by hand-flipping quaternion components:

```ts
export const CV_TO_THREE = new THREE.Matrix4().makeScale(1, -1, -1);

export function anchorMatrix(anchor, modelSizeM, out) {
  const scale = Math.max(1e-4, modelSizeM / 2);     // models span 2 units
  out.compose(position, quaternion, new THREE.Vector3(scale, scale, scale));
  return out.premultiply(CV_TO_THREE);              // p_three = F · M · p_obj
}
```

Five unit tests pin it: a marker 0.6 m in front comes out at z = **−0.6**; left
stays left; "below the camera" stays below; the determinant stays **positive**
(a negative one would mean a reflection — a left ventricle on the right); and
turning the card 30° comes out as 30°.

There is a second trap inside that: the marker's own frame has +Y up while the
camera's has +Y down, so a marker facing the camera carries a **180° flip about
X**. That is normal, it is what OpenCV's own ArUco code produces, and there is a
test asserting it so nobody later "fixes" it.

### Field of view

The virtual camera must see the world the way the real one does, or the organ
slides off the marker towards the edges of the frame. The config gives a
**horizontal** field of view; three.js wants a **vertical** one:

```ts
export function verticalFov(horizontalFovDeg: number, aspect: number): number {
  const half = THREE.MathUtils.degToRad(horizontalFovDeg) / 2;
  return THREE.MathUtils.radToDeg(2 * Math.atan(Math.tan(half) / Math.max(aspect, 1e-6)));
}
```

`ar.fov_deg` (backend) and `CAMERA_FOV_DEG` (frontend) must match. A proper
chessboard calibration would be more accurate, but for an object floating on a
marker the error is far below what anyone can see — and asking a student to
calibrate their webcam before a lecture is not a design.

---

## 5. Life size

Every model is normalised to a unit-radius sphere when it loads, so it spans
**2 units**. `organs.json` now carries each organ's real longest dimension:

```jsonc
{ "id": "heart", "realSizeM": 0.12 }   // lungs 0.26, liver 0.21, brain 0.16, kidney 0.11
```

so the scale is `realSizeM / 2`. Seeing a heart at its true size in someone's
hand teaches something a tidy fit-to-card does not.

---

## 6. Honest limitations

* **The stream lags the poses.** MJPEG through an `<img>` arrives a little after
  the WebSocket pose, so the organ can appear to float slightly ahead of the
  card. Keeping the stream small and the quality modest holds it down. Stated,
  not hidden.
* **Palm depth rests on an assumed hand size**, so a child's hand or a very
  large one will read as further or nearer than it is.
* **No occlusion.** A hand in front of the organ does not hide it; the organ is
  drawn over everything.

---

## 7. How to test it

```bash
cd backend  && uv run pytest tests/test_anchor.py -v    # 28 tests
cd frontend && npm test -- useAnchor                    # 12 tests
cd frontend && npx playwright test ar                   # 2 tests
```

The backend tests are a **round trip with no webcam**: put a marker at a pose we
chose, render what the camera would see with `projectPoints`, then detect and
solve — and check we get our pose back. Distance comes back within 5 % at 0.35,
0.6 and 1.0 m; a marker to the side comes back to the side; a card turned 15°,
30° or 45° comes back turned by that much; someone else's marker id is ignored;
an empty or noisy frame is not an error; a closer marker is trusted more.

Writing that renderer caught a real bug in the test itself — the first version
rendered the marker **vertically mirrored**, because the marker frame's +Y is up
while the camera's is down, and a mirrored ArUco marker is not a valid marker at
all. Exactly the class of mistake these conventions cause.

## 8. Demo script

1. Open `docs/ar-marker.png` on a phone (or print it), and measure the black
   square. Put that measurement in `ar.marker_mm` — it is what sets life size.
2. Run the app, open an organ, press **◳ AR view**.
3. Hold the phone up to the webcam: the heart appears on the card, at life size.
4. Turn the card: the heart turns with it.
5. Take the card away and hold up an open palm: the organ reappears above your
   hand, from the fallback.
6. Press **◳** again to go back to the ordinary 3D view.


---

## 6. What the card anchor does that the marker did not

### The four corners come from the colour gate the detector already runs

The classifier names the card, so the gate knows which hue to look for; it masks
that hue, closes the ring (the white panel would otherwise split the coloured
band in two), fits a quadrilateral to the convex hull, and checks the shape is
convex and plausible. Those corners verify the classification **and** are what
`solvePnP` needs — the check pays for itself twice.

```python
ok, rvec, tvec = cv2.solvePnP(
    object_points, quad, intrinsics.matrix, intrinsics.distortion,
    flags=cv2.SOLVEPNP_IPPE,   # the planar solver: the card is flat
)
```

`SOLVEPNP_IPPE` is the planar solver. The card is flat, and saying so is both
faster and far more stable than the general four-point case.

### The pose is smoothed, and the smoothing knows noise from movement

```python
moved = math.dist(previous.position, pose.position)
if moved > self.cfg.jump_m:
    self._pose = pose       # a real movement: do not drag the organ behind it
    return pose
```

Corners that shift a pixel or two between frames are a visible wobble by the
time they reach a model held at arm's length. That is noise and it is filtered.
A move bigger than `jump_m` in one frame is a card being moved, and the filter
restarts rather than lagging. A missed frame — usually motion blur — coasts for
`coast_s` instead of blinking the organ out of existence.

The rotation is smoothed as a quaternion **with the hemisphere fixed first**:
`q` and `-q` are the same rotation, and interpolating from one towards the
other makes the organ tumble through the identity between two poses that are
nearly equal.

### The mirror: a thing that looks like it should matter, and does not

The service mirrors the camera image, because an interface where moving your
hand right moves the cursor left is unusable. A mirrored image is a
**left-handed** view of the world and `solvePnP` assumes a right-handed one, so
the principled thing is to un-mirror the corners, solve, and reflect the answer
back.

It was implemented, and then measured: for a *planar* target with consistently
ordered corners **the two operations cancel exactly**. Same position, same
rotation, to within a thousandth. The parameter and the test stay to record
that, because the next person to see a mirrored organ will reach for the same
idea.

Which leaves the honest position: if the organ comes out mirrored on a
particular webcam, the cause is downstream of the solver, and the viewer has a
**⇋ Flip** button rather than a cleverer solver. Which way round the organ
should sit depends on the camera and how it is mounted; the maths cannot know
that, and the difference is obvious the moment you see it.

### Limitations

* **One card at a time**, and no tracking between frames beyond the smoothing.
* **A card under ~10 % of the frame width is ignored** — too small to find
  corners in reliably, and not a deliberate "look at this" either.
* **The card's real height is a configured number** (`cards.quad.card_height_m`,
  12 cm — about a phone held up). Life size is only life size if that is right:
  measure it if you print the cards at another scale.
* **The camera is assumed to be a pinhole** at the configured field of view.
  A chessboard calibration would be more accurate; for an organ floating on a
  card the error is far below what anyone can see, and asking a student to
  calibrate their webcam before a lecture is not a design.

### Holding, sizing and swapping the organ

* **The card decides the organ**, whichever module is open. The organ is only
  drawn once the model for *that* card has loaded, so the wrong organ never
  appears on a card.
* **▣ Card** switches between following the card and standing still. Pin is gone:
  standing still is what it was for.
* **⊕ ⊖** resize from ¼ to 4 times life size while following the card.
* The service only searches for a card while one is being followed
  (`settings.arCard`); otherwise it just sends the video.
* A swapped organ is measured *before* it joins the scene. Measured inside the
  AR holder, which is already shrunk onto the card, it came out with the wrong
  size and place. `e2e/ar.spec.ts` covers all of this in a browser.
