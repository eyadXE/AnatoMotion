"""Context service: the signal vocabulary, its debouncing and its hysteresis."""

import pytest

from anatomotion_vision.services.context import ContextService

CFG = {
    "lighting": {"dark_below": 55, "dim_below": 75, "margin": 6, "hold_s": 2.0},
    "tracking": {"steady_hold_s": 1.5, "unsteady_hold_s": 1.0, "lost_hold_s": 0.6},
    "presence": {"away_after_s": 20.0, "back_after_s": 0.2},
}


@pytest.fixture
def ctx():
    return ContextService(CFG)


def feed(ctx, seconds, *, step=0.1, start=0.0, **signals):
    """Feed the same reading for `seconds`, as the pipeline would at ~10-30 Hz."""
    t = start
    while t <= start + seconds + 1e-9:
        ctx.observe(now=t, wall_hour=14, **signals)
        t += step
    return t


# ---- time of day -----------------------------------------------------------


@pytest.mark.parametrize(
    "hour,expected",
    [(7, "morning"), (11, "morning"), (12, "afternoon"), (17, "afternoon"),
     (18, "evening"), (21, "evening"), (22, "night"), (2, "night")],
)
def test_time_of_day_bands(ctx, hour, expected):
    assert ctx.time_of_day(hour) == expected


def test_the_hour_reaches_the_snapshot(ctx):
    ctx.observe(now=0.0, wall_hour=20, luminance=100, pointer_present=True)
    assert ctx.snapshot().timeOfDay == "evening"
    assert ctx.snapshot().hour == 20


# ---- lighting ----------------------------------------------------------------


def test_a_dim_room_is_reported_after_it_holds(ctx):
    feed(ctx, 1.0, luminance=65, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().lighting == "ok", "must not react to a brief dip"
    feed(ctx, 2.5, start=1.0, luminance=65, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().lighting == "dim"


def test_a_dark_room_is_reported_separately_from_dim(ctx):
    feed(ctx, 3.0, luminance=30, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().lighting == "dark"


def test_a_flicker_never_changes_the_level(ctx):
    t = 0.0
    for i in range(60):  # alternate bright/dark every frame for 2 s
        ctx.observe(now=t, wall_hour=14, luminance=30 if i % 2 else 120, pointer_present=True)
        t += 0.033
    assert ctx.snapshot().lighting == "ok"


def test_hysteresis_stops_oscillation_on_the_threshold(ctx):
    feed(ctx, 3.0, luminance=50, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().lighting == "dark"
    # Just above dark_below is still dark: it has to clearly climb past the margin.
    feed(ctx, 3.0, start=3.0, luminance=58, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().lighting == "dark"
    feed(ctx, 3.0, start=6.0, luminance=90, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().lighting == "ok"


# ---- tracking ---------------------------------------------------------------------


def test_good_tracking_reads_steady(ctx):
    feed(ctx, 2.0, luminance=120, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().tracking == "steady"


def test_low_confidence_reads_unsteady(ctx):
    feed(ctx, 2.0, luminance=120, pen="ok", hand="ok", pointer_present=True)
    feed(ctx, 1.5, start=2.0, luminance=120, pen="low", hand="ok", pointer_present=True)
    assert ctx.snapshot().tracking == "unsteady"


def test_nothing_in_view_reads_lost(ctx):
    feed(ctx, 2.0, luminance=120, pen="ok", hand="ok", pointer_present=True)
    feed(ctx, 1.0, start=2.0, luminance=120, pen="lost", hand="lost", pointer_present=False)
    assert ctx.snapshot().tracking == "lost"


def test_one_bad_frame_does_not_make_tracking_unsteady(ctx):
    feed(ctx, 2.0, luminance=120, pen="ok", hand="ok", pointer_present=True)
    ctx.observe(now=2.1, wall_hour=14, luminance=120, pen="low", hand="ok", pointer_present=True)
    feed(ctx, 2.0, start=2.2, luminance=120, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().tracking == "steady"


# ---- presence ------------------------------------------------------------------------


def test_the_user_is_away_only_after_the_full_timeout(ctx):
    feed(ctx, 1.0, luminance=120, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().presence == "present"

    feed(ctx, 15.0, start=1.0, step=0.5, luminance=120, pen="lost", hand="lost", pointer_present=False)
    assert ctx.snapshot().presence == "present", "putting the pen down for 15 s is not leaving"

    feed(ctx, 10.0, start=16.0, step=0.5, luminance=120, pen="lost", hand="lost", pointer_present=False)
    assert ctx.snapshot().presence == "away"


def test_coming_back_is_immediate(ctx):
    feed(ctx, 25.0, step=0.5, luminance=120, pen="lost", hand="lost", pointer_present=False)
    assert ctx.snapshot().presence == "away"
    feed(ctx, 0.5, start=25.5, step=0.1, luminance=120, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().presence == "present"


# ---- session length and change reporting -------------------------------------------------


def test_session_minutes_tick_once_a_minute_not_every_frame(ctx):
    ctx.observe(now=0.0, wall_hour=14, luminance=120, pen="ok", hand="ok", pointer_present=True)
    changes = sum(
        ctx.observe(now=t / 10, wall_hour=14, luminance=120, pen="ok", hand="ok", pointer_present=True)
        for t in range(1, 900)  # 90 s at 10 Hz
    )
    # "present", "steady" and one minute boundary - not 899 updates
    assert changes <= 3
    assert ctx.snapshot().sessionMinutes == 1.0


def test_reset_starts_a_fresh_session(ctx):
    feed(ctx, 3.0, luminance=120, pen="ok", hand="ok", pointer_present=True)
    assert ctx.snapshot().tracking == "steady"
    ctx.reset()
    assert ctx.snapshot().tracking == "lost"
    assert ctx.snapshot().sessionMinutes == 0.0


def test_disabled_service_publishes_nothing(ctx):
    off = ContextService({**CFG, "enabled": False})
    assert off.observe(now=0.0, luminance=10, pen="ok", hand="ok", pointer_present=True) is False
    assert off.snapshot().lighting == "ok"


# ---- on the wire ------------------------------------------------------------------------------

import json  # noqa: E402

from anatomotion_vision.config import load_config  # noqa: E402
from anatomotion_vision.interpretation.frame_source import IdleFrameSource  # noqa: E402
from anatomotion_vision.transport.ws_server import VisionServer  # noqa: E402


class AwareSource(IdleFrameSource):
    """An idle source that also reports a context snapshot we can change."""

    def __init__(self):
        self.snapshot = {"timeOfDay": "evening", "hour": 20, "lighting": "dim",
                         "tracking": "steady", "presence": "present", "sessionMinutes": 0.0}

    def awareness(self):
        return self.snapshot


@pytest.fixture
async def aware_client(aiohttp_client):
    source = AwareSource()
    server = VisionServer(load_config(), source)
    client = await aiohttp_client(server.build_app())
    return client, source


async def test_awareness_is_sent_once_on_connect(aware_client):
    client, _ = aware_client
    async with client.ws_connect("/ws") as ws:
        kinds = []
        for _ in range(2):
            kinds.append(json.loads((await ws.receive()).data)["type"])
        assert kinds == ["status", "awareness"]


async def test_awareness_is_resent_only_when_it_changes(aware_client):
    client, source = aware_client
    async with client.ws_connect("/ws") as ws:
        await ws.receive()  # status
        first = json.loads((await ws.receive()).data)
        assert first["lighting"] == "dim" and first["v"] == 1

        seen = []
        for _ in range(8):
            msg = json.loads((await ws.receive()).data)
            seen.append(msg["type"])
        assert "awareness" not in seen, "an unchanged context must not be re-sent"

        source.snapshot = {**source.snapshot, "lighting": "dark"}
        for _ in range(12):
            msg = json.loads((await ws.receive()).data)
            if msg["type"] == "awareness":
                assert msg["lighting"] == "dark"
                break
        else:
            pytest.fail("the changed context was never published")


class FaceSource(AwareSource):
    """Also reports a face state (items 7 and 8)."""

    def __init__(self):
        super().__init__()
        self.face = {"present": True, "expression": "engaged", "confidence": 0.1,
                     "perclos": 0.0, "gaze": None, "gazeCalibrated": False}

    def face_state(self):
        return self.face


@pytest.fixture
async def face_client(aiohttp_client):
    source = FaceSource()
    server = VisionServer(load_config(), source)
    client = await aiohttp_client(server.build_app())
    return client, source


async def test_a_page_joining_a_session_learns_the_face_state_at_once(face_client):
    # Found live: both awareness and face are change-only messages, and the
    # broadcaster keeps comparing even with nobody connected - so a page that
    # joins mid-session would otherwise never learn the current state.
    client, _ = face_client
    async with client.ws_connect("/ws") as ws:
        kinds = [json.loads((await ws.receive()).data)["type"] for _ in range(3)]
    assert kinds == ["status", "awareness", "face"]


async def test_an_unchanged_face_is_repeated_slowly_not_with_every_frame(face_client):
    # A slow heartbeat, because the quiz times an absence from these messages
    # (see test_transport.py) - but nothing like the thirty-a-second of `frame`.
    client, source = face_client
    async with client.ws_connect("/ws") as ws:
        for _ in range(3):
            await ws.receive()  # status, awareness, face
        seen = [json.loads((await ws.receive()).data)["type"] for _ in range(20)]
        assert seen.count("face") <= seen.count("frame") / 3

        source.face = {**source.face, "expression": "confused"}
        for _ in range(12):
            msg = json.loads((await ws.receive()).data)
            if msg["type"] == "face":
                assert msg["expression"] == "confused"
                break
        else:
            pytest.fail("the changed expression was never published")


def test_reading_with_both_hands_down_is_not_stepping_away():
    # Seen in a real session: the app paused itself four times in ten minutes
    # on a student who was sitting in front of it, because no pen was in view.
    ctx = ContextService()
    ctx.observe(now=0.0, wall_hour=12, pointer_present=True)
    for i in range(1, 601):
        ctx.observe(now=i * 0.1, wall_hour=12, pointer_present=False, face_present=True)
    assert ctx.snapshot().presence == "present"
    for i in range(601, 1001):
        ctx.observe(now=i * 0.1, wall_hour=12, pointer_present=False, face_present=False)
    assert ctx.snapshot().presence == "away"
