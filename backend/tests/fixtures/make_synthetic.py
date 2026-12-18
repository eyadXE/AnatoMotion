"""Regenerate tests/fixtures/synthetic/*.jsonl.

    cd backend && uv run python tests/fixtures/make_synthetic.py

Each scenario states which gestures must fire (and, by omission, which must
not). The NDH is the left hand unless noted (dominant = right).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from synth import Hand, Script  # noqa: E402

OUT = Path(__file__).resolve().parent / "synthetic"
SE = ("start", "end")
EC = ("end", "cancel")


def build() -> None:
    open_ = Hand("open")
    pinch = Hand("pinch")
    fist = Hand("fist")
    thumbs = Hand("thumbs_up")

    # ---- G1 / G2 pinch ------------------------------------------------------
    Script().hold(10, open_).hold(6, pinch).hold(10, open_).write(
        OUT / "g1_pinch_tap.jsonl", [["pinch_tap", "end"]], "200 ms still pinch = tap")

    Script().hold(10, open_).move(6, pinch, (0.45, 0.7)).hold(10, Hand("open", (0.45, 0.7))).write(
        OUT / "g1_pinch_tap_moving.jsonl", [], "tap with 10 % hand travel is not a tap")

    Script().hold(10, open_).hold(1, pinch).hold(10, open_).write(
        OUT / "g1_pinch_too_short.jsonl", [], "a single-frame pinch (33 ms) is noise, not a tap")

    Script().hold(5, open_).hold(3, pinch).move(27, pinch, (0.35, 0.7), 0.24).hold(5, open_).write(
        OUT / "g2_pinch_hold_zoom_in.jsonl", [["pinch_hold", "end"]],
        "1 s pinch, hand grows toward camera: hold (never a tap), zoom > 0")

    Script().hold(5, open_).hold(3, pinch).move(27, pinch, (0.35, 0.55)).hold(5, open_).write(
        OUT / "g2_pinch_hold_scroll.jsonl", [["pinch_hold", "end"]],
        "1 s pinch, hand moves up: scroll > 0")

    Script().hold(10, open_).hold(4, pinch).empty(5).hold(5, open_).write(
        OUT / "g1_hand_lost_mid_pinch.jsonl", [["pinch_tap", "cancel"]],
        "hand disappears mid-pinch: cancel, nothing fires", phases=EC,
        gestures=["pinch_tap", "pinch_hold"])

    # ---- G3 grab ------------------------------------------------------------
    Script().hold(5, open_).hold(6, fist).move(30, fist, (0.55, 0.7)).hold(5, open_).write(
        OUT / "g3_grab_rotate.jsonl", [["grab", "start"], ["grab", "end"]],
        "steady fist then move right: rotate dx > 0, never a pinch", phases=SE,
        gestures=["grab", "pinch_tap", "pinch_hold"])

    Script().hold(5, open_).hold(3, fist).hold(10, open_).write(
        OUT / "g3_fist_brief.jsonl", [], "100 ms fist (< 150 ms) does not start a grab", phases=SE,
        gestures=["grab", "pinch_tap", "pinch_hold"])

    # ---- the menu: a held thumbs-up ----------------------------------------
    # This replaced a one-second open-palm hold. An open palm is also the
    # resting shape of a hand that is simply in frame, so the menu opened on
    # its own; the fixtures below are the ones that used to prove the palm hold
    # and now prove that an open palm fires nothing at all.
    Script().hold(5, open_).hold(30, thumbs).hold(5, open_).write(
        OUT / "g6_thumbs_up.jsonl", [["thumbs_up", "end"]],
        "thumbs-up held 1 s fires once and is never read as a grab")

    Script().hold(5, open_).hold(15, thumbs).hold(5, open_).write(
        OUT / "g6_thumbs_up_brief.jsonl", [], "500 ms thumbs-up (< 700 ms) does not open the menu")

    Script().hold(60, open_).write(
        OUT / "g6_open_palm_does_nothing.jsonl", [],
        "an open palm held for two seconds is not a gesture any more")

    # The hold is only 0.4 s, so the drift has to be brisk to beat it: slower
    # than this and the gesture legitimately completes before moving far.
    Script().move(45, thumbs, (0.8, 0.7)).write(
        OUT / "g6_thumbs_drifting.jsonl", [], "a thumbs-up that is moving never completes the hold")

    flicker = Script()
    flicker.hold(6, thumbs).hold(2, Hand("thumbs_up", handedness="right")).hold(20, thumbs)
    flicker.write(OUT / "g6_thumbs_label_flicker.jsonl", [["thumbs_up", "end"]],
                  "2-frame handedness flip doesn't swap hands or break the hold")

    Script().hold(5, open_).move(9, Hand("open", (0.3, 0.7)), (0.7, 0.7)).write(
        OUT / "g5_swipe_right_retired.jsonl", [],
        "a fast rightward sweep of an open hand is no longer a gesture")

    # ---- context / handedness -----------------------------------------------
    Script(bindings=["pinch_tap", "grab"]).hold(40, thumbs).write(
        OUT / "ctx_thumbs_not_bound.jsonl", [],
        "a thumbs-up outside the active bindings is ignored", phases=("start", "end"))

    dh_fist = Hand("fist", (0.7, 0.7), handedness="right")
    two = Script()
    two.hold(40, Hand("thumbs_up"), dh_fist)
    two.write(OUT / "two_hands_dh_fist_ignored.jsonl", [["thumbs_up", "start"], ["thumbs_up", "end"]],
              "a fist on the dominant (pen) hand never rotates; the NDH thumbs-up still fires",
              phases=SE + ("cancel",))

    Script(dominant="left").hold(40, Hand("thumbs_up", (0.6, 0.7), handedness="right")).write(
        OUT / "left_dominant_thumbs_up.jsonl", [["thumbs_up", "end"]],
        "dominant = left: the right hand is the NDH")


if __name__ == "__main__":
    build()
    print(f"wrote {len(list(OUT.glob('*.jsonl')))} fixtures to {OUT}")
