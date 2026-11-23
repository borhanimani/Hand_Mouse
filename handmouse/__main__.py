# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Command-line entry point: python -m handmouse"""

from __future__ import annotations

import argparse
import dataclasses
import faulthandler
import logging
import sys
from typing import List, Optional

from . import __version__, offline_guard
from .config import Config
from .elevation import ELEVATION_HINT, running_as_windows_admin
from .errors import EmergencyStop, HandMouseError
from .factory import create_app

logger = logging.getLogger("handmouse")


def parse_args(argv: Optional[List[str]]) -> argparse.Namespace:
    defaults = Config()
    parser = argparse.ArgumentParser(prog="handmouse", description="Control the mouse with your hand.")
    parser.add_argument("--camera", type=int, default=defaults.camera_index, help="camera index (default: %(default)s)")
    parser.add_argument("--reach", type=float, default=defaults.reach_palms,
                        help="hand movement needed to cross the screen, in palm widths; smaller = faster pointer (default: %(default)s)")
    parser.add_argument("--margin", type=float, default=defaults.active_margin,
                        help="distance kept from the camera image edges, 0-0.5 (default: %(default)s)")
    parser.add_argument("--no-preview", action="store_true", help="run without the preview window")
    parser.add_argument("--no-overlay", action="store_true", help="turn off all on-screen graphics (pointer ring and lock messages)")
    parser.add_argument("--no-lock", action="store_true", help="skip the open-palm activation: the first hand seen controls the mouse")
    parser.add_argument("--no-postures", action="store_true",
                        help="turn off scroll, zoom and window-switch gestures (only point, click and drag)")
    parser.add_argument("--autostart-camera", action="store_true",
                        help="start the camera at once (otherwise it stays off until you start it)")
    parser.add_argument("--no-panel", action="store_true", help="do not show the control panel window")
    parser.add_argument("--model", default="", help="path to the hand_landmarker.task model file")
    parser.add_argument("--no-log", action="store_true", help="turn off diagnostic messages (errors are still shown)")
    parser.add_argument("--start-paused", action="store_true", help="start with mouse control paused")
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser.parse_args(argv)


def build_config(args: argparse.Namespace) -> Config:
    return dataclasses.replace(
        Config(),
        camera_index=args.camera,
        reach_palms=args.reach,
        active_margin=args.margin,
        show_preview=not args.no_preview,
        show_pointer_overlay=not args.no_overlay,
        require_hand_lock=not args.no_lock,
        enable_postures=not args.no_postures,
        autostart_camera=args.autostart_camera,
        show_control_panel=not args.no_panel,
        hand_model_path=args.model,
        start_paused=args.start_paused,
    )


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    offline_guard.install()  # first of all: from here on, nothing in this process can use the network
    logging.basicConfig(
        level=logging.ERROR if args.no_log else logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    if sys.stderr is not None:  # None in a windowed (no console) build
        faulthandler.enable()  # if a native library ever crashes, print where, instead of vanishing silently
    admin = running_as_windows_admin()
    if admin is False:
        logger.info(ELEVATION_HINT)
    elif admin:
        logger.warning("HandMouse is running as administrator. That is only needed to control administrator "
                       "windows; for everything else, run it as a normal user.")
    try:
        app = create_app(build_config(args))
        app.run()
        if app.camera_released is False or (app.shutdown_report is not None and not app.shutdown_report.ok):
            logger.error("The program ended, but not everything was released cleanly (see above).")
            return 3
    except EmergencyStop as exc:
        logger.warning("Emergency stop: %s", exc)
    except HandMouseError as exc:
        logger.error("%s", exc)
        return 1
    except KeyboardInterrupt:
        logger.info("Interrupted by user.")
    except Exception:
        logger.exception("Unexpected error. The mouse buttons were released and the camera closed.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
