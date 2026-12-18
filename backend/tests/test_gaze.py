"""Gaze (item 8): features, the fitted mapping, smoothing and regions."""

import numpy as np
import pytest

from anatomotion_vision.interpretation.gaze import (
    GazeCalibration,
    GazeEstimator,
    N_FEATURES,
    REGIONS,
    fit_mapping,
    gaze_features,
    region_at,
)

# Landmark indices the features read.
L_IRIS, R_IRIS = 468, 473
L_OUT, L_IN, R_IN, R_OUT = 33, 133, 362, 263
L_TOP, L_BOT, R_TOP, R_BOT = 159, 145, 386, 374
NOSE = 1


def face(iris_u=0.5, iris_v=0.5, head_x=0.0, head_y=0.0, scale=1.0):
    """A synthetic face mesh with the iris placed where we want it.

    `iris_u` is 0 at the inner corner and 1 at the outer one; `iris_v` likewise
    from the top lid to the bottom.
    """
    lm = np.zeros((478, 3), dtype=np.float32)
    # Left eye spans x 0.35..0.45, right eye 0.55..0.65 (inner corners inside).
    lm[L_IN] = (0.45 * scale, 0.50, 0)
    lm[L_OUT] = (0.35 * scale, 0.50, 0)
    lm[L_TOP] = (0.40 * scale, 0.47, 0)
    lm[L_BOT] = (0.40 * scale, 0.53, 0)
    lm[R_IN] = (0.55 * scale, 0.50, 0)
    lm[R_OUT] = (0.65 * scale, 0.50, 0)
    lm[R_TOP] = (0.60 * scale, 0.47, 0)
    lm[R_BOT] = (0.60 * scale, 0.53, 0)
    lm[L_IRIS] = (lm[L_IN][0] + iris_u * (lm[L_OUT][0] - lm[L_IN][0]),
                  lm[L_TOP][1] + iris_v * (lm[L_BOT][1] - lm[L_TOP][1]), 0)
    lm[R_IRIS] = (lm[R_IN][0] + iris_u * (lm[R_OUT][0] - lm[R_IN][0]),
                  lm[R_TOP][1] + iris_v * (lm[R_BOT][1] - lm[R_TOP][1]), 0)
    eye_mid_x = (lm[L_OUT][0] + lm[R_OUT][0]) / 2
    eye_mid_y = (lm[L_OUT][1] + lm[R_OUT][1]) / 2
    span = abs(lm[R_OUT][0] - lm[L_OUT][0])
    lm[NOSE] = (eye_mid_x + head_x * span, eye_mid_y + head_y * span, 0)
    return lm


# ---- features ---------------------------------------------------------------


def test_features_have_the_expected_shape_and_bias():
    f = gaze_features(face())
    assert f.shape == (N_FEATURES,)
    assert f[-1] == 1.0, "the last term is the bias"


def test_the_iris_position_drives_the_first_four_numbers():
    left = gaze_features(face(iris_u=0.2))
    right = gaze_features(face(iris_u=0.8))
    assert left[0] < right[0] and left[2] < right[2]

    up = gaze_features(face(iris_v=0.2))
    down = gaze_features(face(iris_v=0.8))
    assert up[1] < down[1] and up[3] < down[3]


def test_head_turn_is_carried_separately_from_the_eyes():
    straight = gaze_features(face())
    turned = gaze_features(face(head_x=0.3))
    assert straight[0] == pytest.approx(turned[0]), "the eyes did not move"
    assert turned[4] > straight[4], "but the head did"


def test_features_do_not_depend_on_how_big_the_face_is():
    near = gaze_features(face(iris_u=0.7, scale=1.0))
    far = gaze_features(face(iris_u=0.7, scale=0.5))
    assert np.allclose(near[:4], far[:4], atol=1e-5)


def test_an_unusable_mesh_gives_no_features():
    assert gaze_features(None) is None
    assert gaze_features(np.zeros((100, 3))) is None       # no iris landmarks
    assert gaze_features(np.zeros((478, 3))) is None       # every point identical


# ---- the mapping -----------------------------------------------------------------


def nine_point_samples(noise=0.0, seed=3):
    """Calibration samples from a known linear relationship."""
    rng = np.random.default_rng(seed)
    samples = []
    for sx in (0.1, 0.5, 0.9):
        for sy in (0.1, 0.5, 0.9):
            f = gaze_features(face(iris_u=sx, iris_v=sy))
            if noise:
                f = f + np.concatenate([rng.normal(0, noise, N_FEATURES - 1), [0.0]])
            samples.append((f, (sx, sy)))
    return samples


def test_the_fit_reproduces_the_points_it_was_given():
    samples = nine_point_samples()
    cal = GazeCalibration.from_samples(samples)
    assert cal.ready
    for features, target in samples:
        got = cal.predict(features)
        assert got[0] == pytest.approx(target[0], abs=0.05)
        assert got[1] == pytest.approx(target[1], abs=0.05)


def test_it_generalises_to_a_point_it_never_saw():
    cal = GazeCalibration.from_samples(nine_point_samples())
    got = cal.predict(gaze_features(face(iris_u=0.3, iris_v=0.7)))
    assert got[0] == pytest.approx(0.3, abs=0.12)
    assert got[1] == pytest.approx(0.7, abs=0.12)


def test_noisy_calibration_still_fits_roughly():
    cal = GazeCalibration.from_samples(nine_point_samples(noise=0.02))
    got = cal.predict(gaze_features(face(iris_u=0.5, iris_v=0.5)))
    assert got[0] == pytest.approx(0.5, abs=0.2)


def test_looking_away_is_reported_outside_the_screen():
    """R5: the quiz monitor needs to see attention leave, so the estimate is
    allowed out of 0..1 - it used to be clamped, which hid exactly that."""
    from anatomotion_vision.interpretation.gaze import on_screen, region_at

    cal = GazeCalibration.from_samples(nine_point_samples())
    point = cal.predict(gaze_features(face(iris_u=3.0, iris_v=-2.0)))
    assert not on_screen(point)
    assert region_at(point) is None


def test_the_prediction_is_still_capped():
    # A linear fit extrapolating to x = 40 is noise, not a measurement.
    cal = GazeCalibration.from_samples(nine_point_samples())
    x, y = cal.predict(gaze_features(face(iris_u=90.0, iris_v=-90.0)))
    assert -1.0 <= x <= 2.0 and -1.0 <= y <= 2.0


def test_a_gaze_inside_the_screen_is_on_screen():
    from anatomotion_vision.interpretation.gaze import on_screen

    assert on_screen((0.5, 0.5))
    assert on_screen((0.0, 1.0))
    assert not on_screen(None)
    assert not on_screen((1.2, 0.5))


def test_ridge_keeps_the_fit_finite_with_too_few_points():
    # Five points for seven unknowns: plain least squares is singular here, and
    # the ridge term is what stops it blowing up.
    samples = nine_point_samples()[:5]
    weights = fit_mapping([f for f, _ in samples], [t for _, t in samples], ridge=1e-3)
    assert np.all(np.isfinite(weights))


def test_an_uncalibrated_mapping_predicts_nothing():
    assert GazeCalibration().predict(gaze_features(face())) is None
    assert GazeCalibration([[1, 2]]).ready is False


def test_mismatched_samples_are_refused():
    with pytest.raises(ValueError):
        fit_mapping([gaze_features(face())], [(0.1, 0.1), (0.2, 0.2)])


# ---- the estimator ------------------------------------------------------------------


@pytest.fixture
def estimator():
    e = GazeEstimator({"smoothing": 0.5})
    e.set_calibration(GazeCalibration.from_samples(nine_point_samples()).weights)
    return e


def test_the_estimator_needs_a_calibration_first():
    blank = GazeEstimator()
    assert blank.calibrated is False
    assert blank.update(face()) is None


def test_smoothing_eases_towards_a_new_point(estimator):
    estimator.update(face(iris_u=0.1, iris_v=0.1))
    first = estimator.update(face(iris_u=0.9, iris_v=0.9))
    second = estimator.update(face(iris_u=0.9, iris_v=0.9))
    assert first[0] < second[0], "it should still be moving towards the new point"
    for _ in range(20):
        settled = estimator.update(face(iris_u=0.9, iris_v=0.9))
    assert settled[0] == pytest.approx(0.9, abs=0.06)


def test_losing_the_face_clears_the_point(estimator):
    estimator.update(face())
    assert estimator.update(None) is None


# ---- regions ---------------------------------------------------------------------------


def test_regions_cover_the_screen_without_overlapping():
    for name, (x0, y0, x1, y1) in REGIONS.items():
        assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1, name
    assert region_at((0.3, 0.5)) == "model"
    assert region_at((0.8, 0.5)) == "panel"
    assert region_at((0.5, 0.05)) == "topbar"
    assert region_at((0.5, 0.95)) == "legend"


def test_no_gaze_means_no_region():
    assert region_at(None) is None
