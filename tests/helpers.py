# Copyright (c) 2026 <Borhan>. All rights reserved. See LICENSE.
"""Shared test helpers (synthetic hand poses)."""

from handmouse.domain import LANDMARK_COUNT, HandPose, Landmark, Point

PALM = 0.3  # wrist-to-knuckle distance used by make_pose


def make_pose(index_gap: float = 1.0, pinky_gap: float = 1.0, palm: float = PALM) -> HandPose:
    """Build a pose whose pinch ratios equal the given gaps (in palm sizes)."""
    points = [Point(0.5, 0.5)] * LANDMARK_COUNT
    points[Landmark.WRIST] = Point(0.5, 0.5 + palm)
    points[Landmark.MIDDLE_MCP] = Point(0.5, 0.5)
    thumb = Point(0.4, 0.4)
    points[Landmark.THUMB_TIP] = thumb
    points[Landmark.INDEX_TIP] = Point(thumb.x + index_gap * palm, thumb.y)
    points[Landmark.PINKY_TIP] = Point(thumb.x, thumb.y + pinky_gap * palm)
    return HandPose(tuple(points), aspect_ratio=1.0)


def make_open_palm(dx: float = 0.0, dy: float = 0.0, palm: float = PALM) -> HandPose:
    """A hand with all fingers stretched out and the thumb away from the palm.

    The whole hand is shifted by (dx, dy), so several hands can be placed apart.
    """
    from handmouse.domain import Landmark as L

    points = [Point(0.5, 0.5)] * LANDMARK_COUNT
    wrist_y = 0.5 + palm
    points[L.WRIST] = Point(0.5, wrist_y)
    points[L.INDEX_MCP] = Point(0.44, 0.55)
    points[L.MIDDLE_MCP] = Point(0.5, wrist_y - palm)
    for pip, tip, x in ((L.INDEX_PIP, L.INDEX_TIP, 0.44), (L.MIDDLE_PIP, L.MIDDLE_TIP, 0.50),
                        (L.RING_PIP, L.RING_TIP, 0.56), (L.PINKY_PIP, L.PINKY_TIP, 0.62)):
        points[pip] = Point(x, wrist_y - 1.33 * palm)  # middle joint
        points[tip] = Point(x, wrist_y - 2.0 * palm)  # tip: twice the palm away from the wrist
    points[L.THUMB_TIP] = Point(0.25, 0.55)
    return HandPose(tuple(Point(p.x + dx, p.y + dy) for p in points), aspect_ratio=1.0)


def shifted(pose: HandPose, dx: float = 0.0, dy: float = 0.0) -> HandPose:
    """The same hand moved by (dx, dy) in the image."""
    return HandPose(tuple(Point(p.x + dx, p.y + dy) for p in pose.landmarks), pose.aspect_ratio)


def make_hand(extended=("index", "middle"), index_middle_gap=0.2, middle_ring_gap=0.2,
              palm: float = PALM, dx: float = 0.0, dy: float = 0.0) -> HandPose:
    """A hand with the named fingers stretched and the others curled.

    The gaps are the distances between neighbouring fingertips, in palm sizes.
    The thumb is held out to the side, away from the fingertips.
    """
    from handmouse.domain import Landmark as L

    wrist_y = 0.5 + palm
    points = [Point(0.5, 0.5)] * LANDMARK_COUNT
    points[L.WRIST] = Point(0.5, wrist_y)
    points[L.MIDDLE_MCP] = Point(0.5, wrist_y - palm)
    points[L.INDEX_MCP] = Point(0.45, wrist_y - 0.85 * palm)
    columns = {"middle": 0.5, "index": 0.5 - index_middle_gap * palm,
               "ring": 0.5 + middle_ring_gap * palm, "pinky": 0.5 + (middle_ring_gap + 0.2) * palm}
    joints = {"index": (L.INDEX_PIP, L.INDEX_TIP), "middle": (L.MIDDLE_PIP, L.MIDDLE_TIP),
              "ring": (L.RING_PIP, L.RING_TIP), "pinky": (L.PINKY_PIP, L.PINKY_TIP)}
    for name, (pip, tip) in joints.items():
        points[pip] = Point(columns[name], wrist_y - 1.33 * palm)
        points[tip] = Point(columns[name], wrist_y - (2.0 if name in extended else 0.9) * palm)
    points[L.THUMB_TIP] = Point(0.25, wrist_y - 0.8 * palm)
    return HandPose(tuple(Point(p.x + dx, p.y + dy) for p in points), aspect_ratio=1.0)
