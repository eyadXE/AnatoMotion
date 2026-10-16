"""Entry point: load config, build the pipeline, start the WS/HTTP server."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from aiohttp import web

from .config import load_config
from .interpretation.frame_source import IdleFrameSource
from .transport.ws_server import VisionServer


def cli() -> None:
    parser = argparse.ArgumentParser(prog="anatomotion-vision")
    parser.add_argument("--config", type=Path, help="YAML file merged over config/default.yaml")
    parser.add_argument("--dev", action="store_true", help="verbose logging")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.dev else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )
    config = load_config(args.config)

    # M1/M2 swap IdleFrameSource for the capture -> perception -> interpretation pipeline.
    server = VisionServer(config, IdleFrameSource())
    host, port = config["server"]["host"], config["server"]["port"]
    # Access log only with --dev: /health is polled every 2 s.
    access_log = logging.getLogger("aiohttp.access") if args.dev else None
    web.run_app(server.build_app(), host=host, port=port, print=None, access_log=access_log)


if __name__ == "__main__":
    cli()
