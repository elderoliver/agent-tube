"""Regression tests for the ``EFFECT_RESIZE`` scale effect.

``EFFECT_RESIZE`` scales the clip itself (frames and mask) from a start scale
to an end scale over the clip duration (unlike ``EFFECT_ZOOM``, which scales the
content inside a fixed frame): 1.0 -> 1.2 makes the image 20% bigger, 1.0 ->
0.8 makes it 20% smaller, and a 6 s resource animates across those 6 s. The
tests cover:

* the catalog entry and its parameter validation;
* the MoviePy engine on image clips (with mask), on video clips (with audio)
  and on a real video file;
* ``scale_proportionally`` (used to fit a growing/shrinking clip into a box);
* the renderer path for an IMAGE resource (centred growth and box fitting) and
  ``_fit_clip_to_canvas`` for a time-varying base video.

Run with ``python -m unittest tests.test_resize_effect`` (pytest collects it
as well).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.effects.list_effects import get_effect, resolve_parameters  # noqa: E402
from app.effects.moviepy_effects import (  # noqa: E402
    apply_effect,
    scale_proportionally,
    size_at,
)
from app.services import moviepy_service, storage_service  # noqa: E402


def _image_clip(width: int, height: int, duration: float = 1.0):
    """Return a solid RGBA ImageClip (so it carries an alpha mask)."""
    import numpy as np
    from moviepy import ImageClip

    frame = np.full((height, width, 4), 128, dtype="uint8")
    return ImageClip(frame, transparent=True).with_duration(duration)


def _frame_size(clip, t: float) -> tuple[int, int]:
    """Return the ``(width, height)`` of the frame rendered at time ``t``."""
    height, width = clip.get_frame(t).shape[:2]
    return width, height


class ResizeEffectCatalogTest(unittest.TestCase):
    """Catalog definition and parameter validation for ``EFFECT_RESIZE``."""

    def test_catalog_entry(self) -> None:
        effect = get_effect("EFFECT_RESIZE")
        self.assertIsNotNone(effect)
        self.assertEqual(effect["label"], "Resize")
        self.assertEqual(effect["category"], "visual")
        self.assertEqual(effect["target"], "video")
        self.assertEqual(
            [(param["key"], param["default"], param.get("min")) for param in effect["parameters"]],
            [("start_scale", "1.0", 0.01), ("end_scale", "1.2", 0.01), ("duration", "0", 0)],
        )

    def test_defaults_grow_the_clip_across_its_whole_duration(self) -> None:
        self.assertEqual(resolve_parameters("EFFECT_RESIZE", []), ["1.0", "1.2", "0"])
        self.assertEqual(resolve_parameters("EFFECT_RESIZE", ["", "", ""]), ["1.0", "1.2", "0"])

    def test_explicit_scales_are_accepted(self) -> None:
        self.assertEqual(resolve_parameters("EFFECT_RESIZE", ["1.0", "0.8", "6"]), ["1.0", "0.8", "6"])
        self.assertEqual(resolve_parameters("EFFECT_RESIZE", ["0.5", "1.5"]), ["0.5", "1.5", "0"])

    def test_invalid_values_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            resolve_parameters("EFFECT_RESIZE", ["0", "1.2"])
        with self.assertRaises(ValueError):
            resolve_parameters("EFFECT_RESIZE", ["-1", "1.2"])
        with self.assertRaises(ValueError):
            resolve_parameters("EFFECT_RESIZE", ["big", "1.2"])
        with self.assertRaises(ValueError):
            resolve_parameters("EFFECT_RESIZE", ["1.0", "1.2", "-2"])


class ResizeEffectEngineTest(unittest.TestCase):
    """``apply_effect`` scales the clip itself from a start to an end scale."""

    def test_scales_across_the_whole_clip_by_default(self) -> None:
        source = _image_clip(120, 60, duration=6)
        self.addCleanup(source.close)

        result = apply_effect(source, "EFFECT_RESIZE", ["1.0", "1.2", "0"])
        self.addCleanup(result.close)

        # The clip size is the t=0 size; every frame carries its own size.
        self.assertEqual(tuple(result.size), (120, 60))
        self.assertEqual(_frame_size(result, 0), (120, 60))
        self.assertEqual(_frame_size(result, 3), (132, 66))
        self.assertEqual(_frame_size(result, 6), (144, 72))
        # The mask follows the frames, and the size function matches them.
        self.assertIsNotNone(result.mask)
        self.assertEqual(result.mask.get_frame(6).shape[:2], (72, 144))
        self.assertEqual(size_at(result)(0), (120, 60))
        self.assertEqual(size_at(result)(6), (144, 72))
        # The input clip is never mutated (MoviePy with_* semantics).
        self.assertEqual(tuple(source.size), (120, 60))

    def test_shrinks_the_clip(self) -> None:
        source = _image_clip(120, 60, duration=6)
        self.addCleanup(source.close)

        result = apply_effect(source, "EFFECT_RESIZE", ["1.0", "0.8", "0"])
        self.addCleanup(result.close)

        self.assertEqual(_frame_size(result, 0), (120, 60))
        self.assertEqual(_frame_size(result, 6), (96, 48))

    def test_custom_duration_holds_the_end_scale(self) -> None:
        source = _image_clip(120, 60, duration=6)
        self.addCleanup(source.close)

        result = apply_effect(source, "EFFECT_RESIZE", ["1.0", "2.0", "2"])
        self.addCleanup(result.close)

        self.assertEqual(_frame_size(result, 0), (120, 60))
        self.assertEqual(_frame_size(result, 1), (180, 90))
        self.assertEqual(_frame_size(result, 2), (240, 120))
        self.assertEqual(_frame_size(result, 5), (240, 120))

    def test_zoom_keeps_the_frame_size_while_resize_grows_it(self) -> None:
        source = _image_clip(120, 60)
        self.addCleanup(source.close)

        zoomed = apply_effect(source, "EFFECT_ZOOM", ["1.0", "1.4", "6"])
        self.addCleanup(zoomed.close)
        resized = apply_effect(source, "EFFECT_RESIZE", ["1.0", "1.4", "0"])
        self.addCleanup(resized.close)

        self.assertIsNone(size_at(zoomed))
        self.assertEqual(_frame_size(zoomed, 0), (120, 60))
        self.assertEqual(_frame_size(zoomed, 1), (120, 60))
        self.assertEqual(_frame_size(resized, 1), (168, 84))

    def test_video_clip_keeps_audio_and_duration(self) -> None:
        import numpy as np
        from moviepy import AudioClip, ColorClip

        video = ColorClip(size=(120, 80), color=(255, 0, 0), duration=1).with_audio(
            AudioClip(lambda t: np.zeros((np.size(t), 2)), duration=1, fps=44100)
        )
        self.addCleanup(video.close)

        result = apply_effect(video, "EFFECT_RESIZE", ["0.5", "1.0", "0"])
        self.addCleanup(result.close)

        self.assertEqual(_frame_size(result, 0), (60, 40))
        self.assertEqual(_frame_size(result, 1), (120, 80))
        self.assertIsNotNone(result.audio)
        self.assertAlmostEqual(result.duration, 1.0, places=3)

    def test_real_video_file_is_scaled(self) -> None:
        from moviepy import ColorClip, VideoFileClip

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / "source.mp4"
        ColorClip(size=(64, 48), color=(0, 128, 255), duration=0.5).write_videofile(
            str(path), fps=10, logger=None
        )

        source = VideoFileClip(str(path))
        self.addCleanup(source.close)
        result = apply_effect(source, "EFFECT_RESIZE", ["0.5", "1.0", "0"])
        self.addCleanup(result.close)

        self.assertEqual(_frame_size(result, 0), (32, 24))
        self.assertEqual(_frame_size(result, 0.5), (64, 48))
        self.assertAlmostEqual(result.duration, 0.5, places=2)

    def test_scale_proportionally_keeps_the_animation(self) -> None:
        source = _image_clip(120, 60, duration=6)
        self.addCleanup(source.close)
        grown = apply_effect(source, "EFFECT_RESIZE", ["1.0", "1.2", "0"])

        result = scale_proportionally(grown, 0.5)
        self.addCleanup(result.close)

        # 50% of every frame: 120x60 -> 60x30 and 144x72 -> 72x36 at t=6.
        self.assertEqual(_frame_size(result, 0), (60, 30))
        self.assertEqual(_frame_size(result, 6), (72, 36))
        self.assertEqual(size_at(result)(6), (72, 36))
        self.assertEqual(result.mask.get_frame(6).shape[:2], (36, 72))


class ResizeEffectResourceRenderTest(unittest.TestCase):
    """An IMAGE resource effect resizes the resource before compositing."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)

        assets_patch = mock.patch.object(storage_service, "ASSETS_DIR", self.tmp_path / "assets")
        assets_patch.start()
        self.addCleanup(assets_patch.stop)
        projects_patch = mock.patch.object(
            storage_service, "PROJECTS_DIR", self.tmp_path / "projects"
        )
        projects_patch.start()
        self.addCleanup(projects_patch.stop)

        assets = self.tmp_path / "projects" / "8" / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        self.image_path = assets / "overlay.png"
        self._write_png(self.image_path)

    @staticmethod
    def _write_png(path: Path) -> None:
        import numpy as np
        from PIL import Image

        Image.fromarray(np.full((120, 120, 3), 128, dtype="uint8")).save(path)

    def _resource(self, **extra) -> dict:
        resource = {
            "id": 2,
            "type": "IMAGE",
            "file_path": str(self.image_path),
            "time_ini": "00:00",
            "effects": [
                {
                    "effect_name": "EFFECT_RESIZE",
                    "parameter_1": "1.0",
                    "parameter_2": "1.5",
                    "parameter_3": "0",
                }
            ],
        }
        resource.update(extra)
        return resource

    def test_image_resource_scales_over_its_duration(self) -> None:
        template = {"id": 1, "duration": 4, "transparency": 100}
        timeline = {"duration": 4.0, "size": (320, 240), "cuts": []}

        clip, meta = moviepy_service._build_resource_clip(
            self._resource(), template, timeline, lambda clip: clip
        )
        self.addCleanup(clip.close)

        self.assertIn("EFFECT_RESIZE", meta["chips"])
        self.assertIn("120x120", meta["chips"])
        self.assertEqual(meta["notes"], [])
        # 120x120 at t=0 growing to 180x180 at the end of the 4 s resource.
        self.assertEqual(tuple(clip.size), (120, 120))
        self.assertEqual(_frame_size(clip, 0), (120, 120))
        self.assertEqual(_frame_size(clip, 4), (180, 180))
        # The clip stays centred on the canvas while it grows.
        self.assertEqual(clip.pos(0), (100, 60))
        self.assertEqual(clip.pos(4), (70, 30))
        self.assertEqual(meta["detail"], "From 00:00 to 00:04 at (100, 60)")

    def test_explicit_resource_size_fits_the_box_then_scales_from_its_centre(self) -> None:
        template = {"id": 1, "duration": 4, "transparency": 100}
        timeline = {"duration": 4.0, "size": (320, 240), "cuts": []}

        clip, meta = moviepy_service._build_resource_clip(
            self._resource(size_x=60, size_y=60), template, timeline, lambda clip: clip
        )
        self.addCleanup(clip.close)

        # The 120x120 image is fitted into the 60x60 box (50%) and then scaled
        # 1.0 -> 1.5, so the frames end at 90x90 instead of 180x180.
        self.assertIn("60x60", meta["chips"])
        self.assertEqual(_frame_size(clip, 0), (60, 60))
        self.assertEqual(_frame_size(clip, 4), (90, 90))
        self.assertEqual(size_at(clip)(4), (90, 90))
        # 60x60 centred on the 320x240 canvas, still centred at 90x90.
        self.assertEqual(clip.pos(0), (130, 90))
        self.assertEqual(clip.pos(4), (115, 75))
        self.assertEqual(meta["detail"], "From 00:00 to 00:04 at (130, 90)")

    def test_fit_clip_to_canvas_keeps_a_growing_base_video_animating(self) -> None:
        source = _image_clip(120, 60, duration=2)
        self.addCleanup(source.close)
        growing = apply_effect(source, "EFFECT_RESIZE", ["1.0", "2.0", "0"])
        self.addCleanup(growing.close)

        fitted = moviepy_service._fit_clip_to_canvas(growing, 200, 100, 2.0, lambda clip: clip)
        self.addCleanup(fitted.close)

        # Growth past the canvas is cropped instead of changing the frame size.
        self.assertEqual(tuple(fitted.size), (200, 100))
        self.assertEqual(fitted.get_frame(0).shape, (100, 200, 3))
        self.assertEqual(fitted.get_frame(2).shape, (100, 200, 3))
        self.assertEqual(fitted.duration, 2.0)


if __name__ == "__main__":
    unittest.main()
