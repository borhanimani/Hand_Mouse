# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Finds the hand model file on this computer (nothing is ever downloaded) and checks its checksum.

The model `hand_landmarker.task` is installed once, on purpose, by the person who builds or
sets up the application (see docs/MODEL_INSTALL.md). In the Windows .exe it is bundled inside.
If a file named `hand_landmarker.task.sha256` sits next to it, the model must match that SHA-256.
"""

from __future__ import annotations

import hashlib
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .config import Config
from .errors import TrackerError

logger = logging.getLogger(__name__)

MODEL_NAME = "hand_landmarker.task"
CHECKSUM_NAME = MODEL_NAME + ".sha256"
ENV_VARIABLE = "HANDMOUSE_MODEL"


@dataclass(frozen=True)
class ModelFile:
    path: Path
    sha256: str
    checksum_verified: bool  # True only if a .sha256 file existed and matched


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _search_locations(config: Config) -> List[Path]:
    places: List[Path] = []
    bundle = getattr(sys, "_MEIPASS", None)  # the folder a one-file .exe unpacks itself into
    if bundle:
        places.append(Path(bundle) / "models" / MODEL_NAME)
    if getattr(sys, "frozen", False):
        places.append(Path(sys.executable).resolve().parent / "models" / MODEL_NAME)
    places.append(Path(__file__).resolve().parent.parent / "models" / MODEL_NAME)
    places.append(Path.cwd() / "models" / MODEL_NAME)
    return places


def find_model(config: Config) -> Optional[ModelFile]:
    """The verified model file, or None if there is none. A wrong checksum is an error."""
    explicit = config.hand_model_path or os.environ.get(ENV_VARIABLE, "")
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise TrackerError(f"The hand model file was not found: {path}")
        return _check(path)
    for path in _search_locations(config):
        if path.is_file():
            return _check(path)
    return None


def _check(path: Path) -> ModelFile:
    actual = sha256_of(path)
    checksum_file = path.with_name(CHECKSUM_NAME)
    if not checksum_file.is_file():
        logger.warning("Hand model %s has no %s file: its integrity is NOT verified (SHA-256 %s).",
                       path.name, CHECKSUM_NAME, actual[:16])
        return ModelFile(path, actual, False)
    words = checksum_file.read_text(encoding="utf-8", errors="replace").split()
    expected = words[0].lower() if words else ""
    if expected != actual:
        raise TrackerError(f"The hand model file does not match its checksum ({CHECKSUM_NAME}). "
                           "Do not use it: download it again from the official source.")
    logger.info("Hand model verified (SHA-256 %s...).", actual[:16])
    return ModelFile(path, actual, True)
