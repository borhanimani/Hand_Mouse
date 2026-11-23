# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""How far away the hand is, judged only from how big the palm looks in the image."""

from __future__ import annotations


def distance_factor(palm_size: float, near: float, far: float) -> float:
    """0.0 = hand close to the camera (palm >= near), 1.0 = far away (palm <= far)."""
    return max(0.0, min(1.0, (near - palm_size) / (near - far)))
