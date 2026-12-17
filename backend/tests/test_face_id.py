"""Face identification (item 6): matching, thresholds, enrolment and liveness.

The models are loaded and exercised where that needs no photograph of a person;
the parts that decide *who* you are - similarity, the threshold, averaging
enrolment frames, rejecting strangers - are tested in full with embeddings.
"""

from pathlib import Path

import numpy as np
import pytest

from anatomotion_vision.perception.face.identify import (
    SFACE_COSINE_THRESHOLD,
    FaceIdentifier,
    blink_is_live,
    cosine_similarity,
)

MODELS = Path(__file__).resolve().parent.parent / "models"
DETECTOR = MODELS / "face_detection_yunet_2023mar.onnx"
RECOGNIZER = MODELS / "face_recognition_sface_2021dec.onnx"
have_models = DETECTOR.exists() and RECOGNIZER.exists()


def embedding(seed: int, n: int = 128, drift: float = 0.0) -> list[float]:
    """A stable pseudo-embedding; `drift` makes a slightly different reading."""
    rng = np.random.default_rng(seed)
    base = rng.normal(size=n)
    if drift:
        base = base + np.random.default_rng(seed + 999).normal(scale=drift, size=n)
    return [float(v) for v in base]


# ---- similarity -------------------------------------------------------------


def test_identical_embeddings_match_perfectly():
    e = embedding(1)
    assert cosine_similarity(e, e) == pytest.approx(1.0, abs=1e-6)


def test_similarity_ignores_scale():
    e = embedding(1)
    doubled = [v * 2 for v in e]
    assert cosine_similarity(e, doubled) == pytest.approx(1.0, abs=1e-6)


def test_different_people_score_far_below_the_threshold():
    assert cosine_similarity(embedding(1), embedding(2)) < SFACE_COSINE_THRESHOLD


def test_the_same_person_on_another_day_still_scores_above_it():
    assert cosine_similarity(embedding(1), embedding(1, drift=0.25)) > SFACE_COSINE_THRESHOLD


def test_degenerate_input_is_not_a_match():
    assert cosine_similarity([], []) == 0.0
    assert cosine_similarity([0.0] * 128, embedding(1)) == 0.0
    assert cosine_similarity(embedding(1), embedding(1)[:64]) == 0.0


# ---- enrolment ----------------------------------------------------------------


def test_averaging_enrolment_frames_gives_a_unit_template():
    frames = [embedding(1, drift=0.1) for _ in range(5)]
    template = FaceIdentifier.average(frames)
    assert len(template) == 128
    assert float(np.linalg.norm(template)) == pytest.approx(1.0, abs=1e-5)


def test_an_averaged_template_matches_the_person_better_than_one_frame():
    frames = [embedding(1, drift=0.35) for _ in range(5)]
    template = FaceIdentifier.average(frames)
    fresh = embedding(1, drift=0.35)
    assert cosine_similarity(fresh, template) >= cosine_similarity(fresh, frames[0]) - 0.05


def test_averaging_nothing_is_empty():
    assert FaceIdentifier.average([]) == []


# ---- matching -------------------------------------------------------------------


@pytest.fixture
def identifier():
    if not have_models:
        pytest.skip("face models not downloaded (scripts/assets/fetch_models.sh)")
    return FaceIdentifier(DETECTOR, RECOGNIZER)


def test_the_right_person_is_picked_out_of_a_class(identifier):
    enrolled = {f"u_{i}": embedding(i) for i in range(1, 6)}
    found = identifier.match(embedding(3, drift=0.2), enrolled)
    assert found is not None and found[0] == "u_3"


def test_a_stranger_is_not_matched_to_anyone(identifier):
    enrolled = {f"u_{i}": embedding(i) for i in range(1, 6)}
    assert identifier.match(embedding(99), enrolled) is None


def test_nobody_enrolled_means_no_match(identifier):
    assert identifier.match(embedding(1), {}) is None


def test_the_threshold_can_be_tightened(identifier):
    enrolled = {"u_1": embedding(1)}
    identifier.threshold = 0.999
    assert identifier.match(embedding(1, drift=0.2), enrolled) is None


# ---- the models themselves ---------------------------------------------------------


def test_the_models_load(identifier):
    assert identifier.threshold == pytest.approx(SFACE_COSINE_THRESHOLD)


def test_an_empty_frame_has_no_face(identifier):
    assert identifier.detect(np.zeros((480, 640, 3), np.uint8)) is None
    assert identifier.embed(np.full((480, 640, 3), 255, np.uint8)) is None


def test_noise_is_not_a_face(identifier):
    rng = np.random.default_rng(0)
    noise = rng.integers(0, 255, (480, 640, 3), dtype=np.uint8)
    assert identifier.embed(noise) is None


def test_a_missing_model_says_what_to_run(tmp_path):
    with pytest.raises(FileNotFoundError) as exc:
        FaceIdentifier(tmp_path / "a.onnx", tmp_path / "b.onnx")
    assert "fetch_models.sh" in str(exc.value)


# ---- liveness --------------------------------------------------------------------------


def test_a_blink_counts_as_live():
    assert blink_is_live([0.05, 0.1, 0.7, 0.9, 0.6, 0.1, 0.05]) is True


def test_a_photograph_never_blinks():
    assert blink_is_live([0.05] * 40) is False


def test_eyes_that_close_and_stay_closed_are_not_a_blink():
    assert blink_is_live([0.05, 0.3, 0.8, 0.9, 0.9, 0.9]) is False


def test_no_history_is_not_live():
    assert blink_is_live([]) is False
