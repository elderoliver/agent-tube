"""Regression tests for the standard resource position presets.

The UI offers standard sizes and positions
(``frontend/src/app/core/models/format.ts``). A preset is stored as plain pixel
offsets, so it must land exactly where the renderer places the overlay:

* ``_fit_size`` scales the media into the resource box (never bigger than the
  canvas) and keeps both dimensions even;
* ``_resolve_axis`` turns a position value into a clamped pixel offset, with
  ``center`` (and empty values) using an integer division.

These tests pin those rules to the offsets the presets compute, so a change in
the renderer that would silently desync the picker from the result fails here.

Run with ``python -m unittest tests.test_resource_position_presets`` (pytest
collects it as well).
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.services import moviepy_service  # noqa: E402

# (x keyword, y keyword) each anchored preset maps to; ``None`` is the centre.
CENTERED_PRESETS = {
    "center": (None, None),
    "top-left": ("left", "top"),
    "top-center": (None, "top"),
    "top-right": ("right", "top"),
    "middle-left": ("left", None),
    "middle-right": ("right", None),
    "bottom-left": ("left", "bottom"),
    "bottom-center": (None, "bottom"),
    "bottom-right": ("right", "bottom"),
}


def _overlay_size(
    canvas: tuple[int, int], natural: tuple[int, int], target: tuple[int, int]
) -> tuple[int, int]:
    """Mirror the renderer: fit ``natural`` into the resource box inside the canvas."""
    box_w = min(canvas[0], target[0]) if target[0] else min(canvas[0], natural[0])
    box_h = min(canvas[1], target[1]) if target[1] else min(canvas[1], natural[1])
    return moviepy_service._fit_size(natural, box_w, box_h)


class PositionPresetOffsetsTest(unittest.TestCase):
    """Preset offsets must equal the offsets the renderer calculates."""

    def test_presets_match_renderer_offsets(self) -> None:
        canvas = (1920, 1080)
        overlay = _overlay_size(canvas, (800, 600), (640, 480))
        self.assertEqual(overlay, (640, 480))
        expected = {
            "center": (640, 300),
            "top-left": (0, 0),
            "top-center": (640, 0),
            "top-right": (1280, 0),
            "middle-left": (0, 300),
            "middle-right": (1280, 300),
            "bottom-left": (0, 600),
            "bottom-center": (640, 600),
            "bottom-right": (1280, 600),
        }
        for name, keywords in CENTERED_PRESETS.items():
            with self.subTest(preset=name):
                x = moviepy_service._resolve_axis(keywords[0], canvas[0], overlay[0], "x")
                y = moviepy_service._resolve_axis(keywords[1], canvas[1], overlay[1], "y")
                self.assertEqual((x, y), expected[name])

    def test_center_uses_integer_division(self) -> None:
        # Odd free space must floor, otherwise the value the picker stores would
        # differ from the offset the renderer calculates for the same overlay.
        self.assertEqual(moviepy_service._resolve_axis(None, 101, 100, "x"), 0)
        self.assertEqual(moviepy_service._resolve_axis("center", 1921, 1920, "x"), 0)
        self.assertEqual(moviepy_service._resolve_axis(None, 1920, 639, "x"), 640)

    def test_media_fit_rounds_to_even(self) -> None:
        # 3000x1000 inside a 500x500 box: the height lands on 167 -> 166.
        self.assertEqual(_overlay_size((1280, 720), (3000, 1000), (500, 500)), (500, 166))

    def test_oversized_resource_is_clamped_to_the_canvas(self) -> None:
        # A Full HD resource on a small canvas is shrunk to the canvas, so every
        # preset offset collapses to 0 instead of leaving the frame.
        canvas = (640, 360)
        overlay = _overlay_size(canvas, (1920, 1080), (1920, 1080))
        self.assertEqual(overlay, (640, 360))
        for name, keywords in CENTERED_PRESETS.items():
            with self.subTest(preset=name):
                x = moviepy_service._resolve_axis(keywords[0], canvas[0], overlay[0], "x")
                y = moviepy_service._resolve_axis(keywords[1], canvas[1], overlay[1], "y")
                self.assertEqual((x, y), (0, 0))

    def test_offsets_never_leave_the_canvas(self) -> None:
        canvas = (1280, 720)
        for natural in ((3000, 1000), (101, 77), (640, 480)):
            for target in ((0, 0), (500, 500), (1920, 1080)):
                overlay = _overlay_size(canvas, natural, target)
                limit_x = max(0, canvas[0] - overlay[0])
                limit_y = max(0, canvas[1] - overlay[1])
                for name, keywords in CENTERED_PRESETS.items():
                    with self.subTest(natural=natural, target=target, preset=name):
                        x = moviepy_service._resolve_axis(keywords[0], canvas[0], overlay[0], "x")
                        y = moviepy_service._resolve_axis(keywords[1], canvas[1], overlay[1], "y")
                        self.assertGreaterEqual(x, 0)
                        self.assertGreaterEqual(y, 0)
                        self.assertLessEqual(x, limit_x)
                        self.assertLessEqual(y, limit_y)

    def test_padded_presets_resolve_to_plain_pixels(self) -> None:
        # The padded presets inset by max(16, 5% of the axis) clamped to the free
        # space, and are stored as a plain number the renderer clamps again.
        self.assertEqual(moviepy_service._resolve_axis(96, 1920, 640, "x"), 96)
        self.assertEqual(moviepy_service._resolve_axis(0, 64, 64, "x"), 0)
        self.assertEqual(moviepy_service._resolve_axis(5000, 1920, 640, "x"), 1280)
        self.assertEqual(moviepy_service._resolve_axis(-40, 1920, 640, "x"), 0)


if __name__ == "__main__":
    unittest.main()

