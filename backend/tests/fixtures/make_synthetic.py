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

    # ---- G4 palm hold -------------------------------------------------------
    Script().hold(40, open_).write(
        OUT / "g4_palm_hold.jsonl", [["palm_hold", "end"]], "open palm still for 1.33 s fires once")

    Script().move(45, open_, (0.5, 0.7)).write(
        OUT / "g4_palm_drifting.jsonl", [], "open palm drifting slowly never completes the hold")

    flicker = Script()
    flicker.hold(12, open_).hold(2, Hand("open", handedness="right")).hold(26, open_)
    flicker.write(OUT / "g4_palm_hold_label_flicker.jsonl", [["palm_hold", "end"]],
                  "2-frame handedness flip doesn't swap hands or break the hold")

    # ---- G5 swipe -----------------------------------------------------------
    Script().hold(5, Hand("open", (0.3, 0.7))).move(9, Hand("open", (0.3, 0.7)), (0.7, 0.7)) \
        .hold(5, Hand("open", (0.7, 0.7))).write(
        OUT / "g5_swipe_right.jsonl", [["swipe_right", "end"]], "40 % of width in 300 ms")

    Script().move(60, Hand("open", (0.3, 0.7)), (0.7, 0.7)).write(
        OUT / "g5_swipe_slow.jsonl", [], "same travel over 2 s is not a swipe")

    Script().hold(5, Hand("open", (0.7, 0.7))).move(9, Hand("open", (0.7, 0.7)), (0.3, 0.7)).write(
        OUT / "g5_swipe_left.jsonl", [], "leftward swipe is not Back")

    # ---- G6 thumbs up -------------------------------------------------------
    Script().hold(5, open_).hold(20, thumbs).hold(5, open_).write(
        OUT / "g6_thumbs_up.jsonl", [["thumbs_up", "end"]],
        "thumbs-up 0.66 s fires once and is never read as a grab")

    Script().hold(5, open_).hold(6, thumbs).hold(5, open_).write(
        OUT / "g6_thumbs_up_brief.jsonl", [], "200 ms thumbs-up (< 400 ms) does not confirm")

    # ---- context / handedness -----------------------------------------------
    Script(bindings=["pinch_tap", "grab"]).hold(40, open_).write(
        OUT / "ctx_palm_hold_not_bound.jsonl", [],
        "palm hold outside the active bindings is ignored", phases=("start", "end"))

    dh_fist = Hand("fist", (0.7, 0.7), handedness="right")
    two = Script()
    two.hold(40, Hand("open"), dh_fist)
    two.write(OUT / "two_hands_dh_fist_ignored.jsonl", [["palm_hold", "start"], ["palm_hold", "end"]],
              "a fist on the dominant (pen) hand never rotates; NDH palm hold still fires",
              phases=SE + ("cancel",))

    Script(dominant="left").hold(40, Hand("open", (0.6, 0.7), handedness="right")).write(
        OUT / "left_dominant_palm_hold.jsonl", [["palm_hold", "end"]],
        "dominant = left: the right hand is the NDH")


if __name__ == "__main__":
    build()
    print(f"wrote {len(list(OUT.glob('*.jsonl')))} fixtures to {OUT}")
