"""L3 message builders and parsing for protocol v1 (SPEC §6.2).

Every message carries `"v": 1`. Builders turn L2 state into plain dicts;
the server serializes them.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict
from typing import Any

from ..interpretation.frame_source import FrameState, ServiceStatus
from ..interpretation.gestures.base import GestureEvent

PROTOCOL_VERSION = 1

# Frontend -> backend message types the server understands.
CLIENT_TYPES = frozenset({"settings", "calibrate", "context", "log"})


class ProtocolError(ValueError):
    """A client message that is not valid protocol v1."""


def now() -> float:
    return round(time.monotonic(), 3)


def frame_message(state: FrameState) -> dict[str, Any]:
    return {
        "v": PROTOCOL_VERSION,
        "type": "frame",
        "ts": now(),
        "pointer": asdict(state.pointer) if state.pointer else None,
        "ndh": asdict(state.ndh),
        "tracking": {
            "pen": state.pen,
            "hand": state.hand,
            "fps": state.fps,
            "latencyMs": state.latency_ms,
        },
        # Phase IV item 3: present only while the AR view is on.
        "anchor": (
            {
                "source": state.anchor.source,
                "id": state.anchor.id,
                "position": [round(v, 5) for v in state.anchor.position],
                "quaternion": [round(v, 5) for v in state.anchor.quaternion],
                "sizeM": round(state.anchor.size_m, 4),
                "conf": round(state.anchor.conf, 3),
                "organ": state.anchor.organ,
            }
            if state.anchor
            else None
        ),
        "zoomDelta": state.zoom_delta,
        "rotateDelta": {"dx": state.rotate_delta[0], "dy": state.rotate_delta[1]},
        "scrollDelta": state.scroll_delta,
    }


def gesture_message(event: GestureEvent) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "v": PROTOCOL_VERSION,
        "type": "gesture",
        "ts": round(event.ts, 3),
        "name": event.name,
        "phase": event.phase,
    }
    if event.progress is not None:
        msg["progress"] = event.progress
    return msg


def calibration_message(step: str, status: str, detail: str = "", **extra: Any) -> dict[str, Any]:
    """A reply to a `calibrate` message.

    `extra` carries whatever the step needs: `corner` for the interaction box,
    `weights` for the fitted gaze mapping (Phase IV item 8).
    """
    return {"v": PROTOCOL_VERSION, "type": "calibration", "step": step, "status": status, "detail": detail, **extra}


def card_message(found: Any) -> dict[str, Any]:
    """An organ card recognised by the CNN (Phase IV item 2: the object route).

    The counterpart of `gesture_message` for the other half of the comparison:
    the gesture route reports a `hand_pump`, the object route reports this, and
    the frontend times both to the same destination.
    """
    return {
        "v": PROTOCOL_VERSION,
        "type": "card",
        "ts": round(found.ts, 3),
        "organ": found.organ,
        "conf": round(found.conf, 3),
        "box": [round(v, 4) for v in found.box],
    }


def action_message(event: Any) -> dict[str, Any]:
    """A stroke recognised by the $1 recognizer (Phase IV item 5).

    `source` says which trajectory drew it: `pen` is the tracked **object**,
    `hand` is the **skeleton**. The rubric asks for both.
    """
    return {
        "v": PROTOCOL_VERSION,
        "type": "action",
        "ts": round(event.ts, 3),
        "name": event.name,
        "source": event.source,
        "score": event.score,
        # False: a near miss, reported so the app can say what to change.
        "accepted": getattr(event, "accepted", True),
    }


def face_message(state: dict[str, Any]) -> dict[str, Any]:
    """Expression and gaze (Phase IV items 7 and 8).

    Separate from `awareness` because the gaze point moves continuously, while
    `awareness` is only sent when a signal changes.
    """
    return {"v": PROTOCOL_VERSION, "type": "face", "ts": now(), **state}


def awareness_message(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Context snapshot (Phase IV item 2).

    Named `awareness`, not `context`: `context` is already the *client to
    server* message carrying the active screen and its gesture bindings.
    """
    return {"v": PROTOCOL_VERSION, "type": "awareness", "ts": now(), **snapshot}


def status_message(status: ServiceStatus) -> dict[str, Any]:
    return {
        "v": PROTOCOL_VERSION,
        "type": "status",
        "camera": status.camera,
        "models": {"hands": status.hands, "pen": status.pen},
        "lighting": status.lighting,
    }


def parse_client_message(raw: str) -> dict[str, Any]:
    try:
        msg = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProtocolError(f"invalid JSON: {exc.msg}") from exc
    if not isinstance(msg, dict):
        raise ProtocolError("message must be a JSON object")
    if msg.get("v") != PROTOCOL_VERSION:
        raise ProtocolError(f"unsupported protocol version: {msg.get('v')!r}")
    if msg.get("type") not in CLIENT_TYPES:
        raise ProtocolError(f"unknown message type: {msg.get('type')!r}")
    return msg
