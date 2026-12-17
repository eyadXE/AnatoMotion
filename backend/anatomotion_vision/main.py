"""Entry point: load config, build the pipeline, start the WS/HTTP server."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from aiohttp import web

from .accounts import ProfileStore, QuestionBank, SessionStore, UserStore
from .accounts.assignments import AssignmentStore
from .accounts.seed import seed_demo_data
from .config import load_config
from .interpretation.frame_source import FrameSource, IdleFrameSource
from .logging.session_log import SessionLog
from .transport.http_api import AccountsApi
from .transport.ws_server import VisionServer

BACKEND_ROOT = Path(__file__).resolve().parent.parent


def build_accounts(config: dict, root: Path, source: FrameSource) -> AccountsApi:
    """Wire the JSON-backed account stores and seed the demo data once."""
    cfg = config.get("accounts", {})
    data_dir = root / cfg.get("dir", "data")
    users = UserStore(
        data_dir / "users.json",
        teacher_code=cfg.get("teacher_code"),
        max_attempts=cfg.get("max_attempts", 5),
        lock_s=cfg.get("lock_s", 60.0),
        min_password=cfg.get("min_password", 4),
    )
    profiles = ProfileStore(data_dir / "profiles")
    assignments = AssignmentStore(data_dir / "assignments.json")
    questions = QuestionBank(data_dir / "questions.json")
    if cfg.get("seed_demo", True):
        seed_demo_data(users, profiles, assignments)
    face_cfg = config.get("face", {}).get("identify", {})
    return AccountsApi(
        users,
        profiles,
        assignments,
        SessionStore(cfg.get("token_ttl_s", 12 * 3600)),
        source,
        questions=questions,
        avatars_dir=data_dir / "avatars",
        require_blink=face_cfg.get("require_blink", True),
    )


def cli() -> None:
    parser = argparse.ArgumentParser(prog="anatomotion-vision")
    parser.add_argument("--config", type=Path, help="YAML file merged over config/default.yaml")
    parser.add_argument("--dev", action="store_true", help="verbose logging + access log")
    parser.add_argument("--no-camera", action="store_true", help="run without camera/models (idle source)")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.dev else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    config = load_config(args.config)

    source: FrameSource
    if args.no_camera:
        source = IdleFrameSource()
    else:
        from .pipeline import LivePipeline  # heavy imports (OpenCV, MediaPipe) only when needed

        source = LivePipeline(config, root=BACKEND_ROOT)
    server = VisionServer(
        config,
        source,
        SessionLog(BACKEND_ROOT / config.get("logging", {}).get("dir", "logs")),
        build_accounts(config, BACKEND_ROOT, source),
        defer_source=True,
    )
    host, port = config["server"]["host"], config["server"]["port"]
    # Access log only with --dev: /health is polled every 2 s.
    access_log = logging.getLogger("aiohttp.access") if args.dev else None
    # open MJPEG /preview streams never end on their own, so don't wait aiohttp's default 60 s for them
    web.run_app(server.build_app(), host=host, port=port, print=None, access_log=access_log, shutdown_timeout=2.0)


if __name__ == "__main__":
    cli()
