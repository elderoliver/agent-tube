"""Tests for the technical properties of a resource file.

``media_service.probe_media`` feeds the Properties panel of the review step
(image size and format, video resolution/frame rate/codecs/bitrates, audio
sample rate/channels/bitrate) and ``GET /api/resources/{id}/properties`` serves
it to the UI on demand.

The fixtures are generated in a temporary folder with Pillow and ffmpeg, so no
project data is read or written.

Run with ``python -m unittest tests.test_resource_properties`` (pytest collects
it as well).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import database  # noqa: E402
from app.dal import resource_dal, template_dal  # noqa: E402
from app.errors import ApiError  # noqa: E402
from app.routers import templates as templates_router  # noqa: E402
from app.services import media_service, storage_service  # noqa: E402

NOW = "2026-01-01T00:00:00+00:00"
#: Bitrates are read from the container header, so allow for encoder rounding.
BITRATE_TOLERANCE_KBPS = 16


def _run_ffmpeg(*args: str) -> bool:
    """Run ffmpeg and report whether it produced its output file."""
    from moviepy.config import FFMPEG_BINARY, cross_platform_popen_params

    completed = subprocess.run(
        [FFMPEG_BINARY, "-y", *args],
        capture_output=True,
        **cross_platform_popen_params({}),
    )
    return completed.returncode == 0


class ProbeMediaTest(unittest.TestCase):
    """``probe_media`` reports the values the Properties panel shows."""

    @classmethod
    def setUpClass(cls) -> None:
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.fixtures = Path(tmp.name)

        from PIL import Image

        cls.png = cls.fixtures / "still.png"
        Image.new("RGB", (640, 480), (10, 20, 30)).save(cls.png)
        cls.jpeg = cls.fixtures / "still.jpg"
        Image.new("RGB", (1280, 720), (200, 20, 30)).save(cls.jpeg)

        # Video with an audio track, video without one, and two audio files.
        cls.clip = cls.fixtures / "clip.mp4"
        cls.silent = cls.fixtures / "silent.mp4"
        cls.wav = cls.fixtures / "tone.wav"
        cls.mp3 = cls.fixtures / "tone.mp3"
        cls.ffmpeg_ready = all(
            (
                _run_ffmpeg(
                    "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25:duration=1",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", str(cls.clip),
                ),
                _run_ffmpeg(
                    "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=1",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(cls.silent),
                ),
                _run_ffmpeg(
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-ac", "1", "-ar", "22050", str(cls.wav),
                ),
                _run_ffmpeg(
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                    "-ac", "2", "-ar", "48000", "-b:a", "128k", str(cls.mp3),
                ),
            )
        )

    def setUp(self) -> None:
        media_service._PROBE_CACHE.clear()

    def test_png_reports_its_pixel_size_and_format(self) -> None:
        properties = media_service.probe_media(self.png, "IMAGE")
        self.assertEqual(properties["kind"], "IMAGE")
        self.assertEqual(properties["width"], 640)
        self.assertEqual(properties["height"], 480)
        self.assertEqual(properties["format"], "PNG")
        self.assertEqual(properties["fileName"], "still.png")
        self.assertEqual(properties["fileSize"], self.png.stat().st_size)
        self.assertIsNone(properties["warning"])

    def test_jpeg_reports_jpeg_instead_of_the_extension(self) -> None:
        properties = media_service.probe_media(self.jpeg, "IMAGE")
        self.assertEqual((properties["width"], properties["height"]), (1280, 720))
        self.assertEqual(properties["format"], "JPEG")

    def test_the_kind_falls_back_to_the_extension(self) -> None:
        # The review step only knows the resource type; an untyped probe (a
        # poster, an uploaded file) still has to pick the right reader.
        self.assertEqual(media_service.media_kind(self.png), "IMAGE")
        self.assertEqual(media_service.media_kind(self.mp3), "AUDIO")
        self.assertEqual(media_service.media_kind(self.clip), "VIDEO")
        self.assertIsNone(media_service.media_kind(self.fixtures / "notes.txt"))
        self.assertEqual(media_service.probe_media(self.png)["kind"], "IMAGE")

    def test_missing_file_has_no_properties(self) -> None:
        self.assertIsNone(media_service.probe_media(self.fixtures / "gone.mp4", "VIDEO"))

    def test_broken_file_reports_a_warning_instead_of_raising(self) -> None:
        broken = self.fixtures / "broken.mp4"
        broken.write_bytes(b"not a video at all")
        # The real ffmpeg error is logged rather than shown to the user.
        with self.assertLogs("agenttube", level="WARNING"):
            properties = media_service.probe_media(broken, "VIDEO")
        self.assertEqual(properties["fileName"], "broken.mp4")
        self.assertEqual(properties["fileSize"], broken.stat().st_size)
        self.assertEqual(properties["warning"], media_service._PROBE_WARNING)
        self.assertIsNone(properties["width"])

    def test_video_reports_resolution_frame_rate_codecs_and_bitrates(self) -> None:
        self._require_ffmpeg()
        properties = media_service.probe_media(self.clip, "VIDEO")
        self.assertEqual(properties["kind"], "VIDEO")
        self.assertEqual((properties["width"], properties["height"]), (320, 240))
        self.assertAlmostEqual(properties["fps"], 25, delta=0.01)
        self.assertAlmostEqual(properties["duration"], 1, delta=0.5)
        self.assertEqual(properties["videoCodec"], "h264")
        self.assertGreater(properties["videoBitrateKbps"], 0)
        self.assertGreater(properties["bitrateKbps"], 0)
        self.assertTrue(properties["hasAudio"])
        self.assertEqual(properties["audioCodec"], "aac")
        self.assertGreater(properties["audioSampleRate"], 0)
        self.assertEqual(properties["audioChannels"], 1)
        self.assertIsNone(properties["warning"])

    def test_video_without_an_audio_track_is_marked_as_silent(self) -> None:
        self._require_ffmpeg()
        properties = media_service.probe_media(self.silent, "VIDEO")
        self.assertEqual((properties["width"], properties["height"]), (160, 120))
        self.assertAlmostEqual(properties["fps"], 10, delta=0.01)
        self.assertEqual(properties["videoCodec"], "h264")
        self.assertFalse(properties["hasAudio"])
        self.assertIsNone(properties["audioCodec"])
        self.assertIsNone(properties["audioChannels"])

    def test_wav_reports_pcm_sample_rate_and_channels(self) -> None:
        self._require_ffmpeg()
        properties = media_service.probe_media(self.wav, "AUDIO")
        self.assertEqual(properties["kind"], "AUDIO")
        self.assertEqual(properties["format"], "WAV")
        self.assertEqual(properties["audioCodec"], "pcm_s16le")
        self.assertEqual(properties["audioSampleRate"], 22050)
        self.assertEqual(properties["audioChannels"], 1)
        self.assertAlmostEqual(properties["duration"], 2, delta=0.5)
        # Audio files carry no picture, so no video values are reported.
        self.assertIsNone(properties["width"])
        self.assertIsNone(properties["videoCodec"])

    def test_mp3_reports_the_stream_bitrate_and_stereo_channels(self) -> None:
        self._require_ffmpeg()
        properties = media_service.probe_media(self.mp3, "AUDIO")
        self.assertEqual(properties["audioCodec"], "mp3")
        self.assertEqual(properties["audioSampleRate"], 48000)
        self.assertEqual(properties["audioChannels"], 2)
        self.assertAlmostEqual(
            properties["audioBitrateKbps"], 128, delta=BITRATE_TOLERANCE_KBPS
        )

    def _require_ffmpeg(self) -> None:
        if not self.ffmpeg_ready:
            self.skipTest("ffmpeg could not generate the media fixtures")


class ResourcePropertiesEndpointTest(unittest.TestCase):
    """``GET /api/resources/{id}/properties`` serves the probed values."""

    def setUp(self) -> None:
        media_service._PROBE_CACHE.clear()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.db_path = self.tmp / "test.db"
        self.assets_dir = self.tmp / "assets"
        self.projects_dir = self.tmp / "projects"
        patches = [
            mock.patch.object(database, "DATABASE_PATH", self.db_path),
            mock.patch.object(storage_service, "ASSETS_DIR", self.assets_dir),
            mock.patch.object(storage_service, "PROJECTS_DIR", self.projects_dir),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

        database.init_db()
        self.conn = database.connect()
        self.addCleanup(self.conn.close)

        self.template_id = template_dal.create(
            self.conn,
            {
                "project_id": None,
                "name": "Landscape Short",
                "duration": 4,
                "prompt": "",
                "transparency": 100,
            },
            NOW,
        )
        self.assets = storage_service.ASSETS_DIR / "templates" / str(self.template_id)
        self.assets.mkdir(parents=True, exist_ok=True)
        from PIL import Image

        self.image_path = self.assets / "still.png"
        Image.new("RGB", (720, 1280), (10, 20, 30)).save(self.image_path)

    def _create_resource(self, type_: str, file_path: str | None) -> int:
        resource_id = resource_dal.create(
            self.conn,
            self.template_id,
            type_,
            None,
            file_path,
            300,
            300,
            0,
            0,
            1,
            "00:01",
            NOW,
        )
        self.conn.commit()
        return resource_id

    def test_properties_endpoint_returns_the_image_values(self) -> None:
        resource_id = self._create_resource("IMAGE", str(self.image_path))
        payload = templates_router.get_resource_properties(resource_id, conn=self.conn)
        data = payload["data"]
        self.assertEqual(data["kind"], "IMAGE")
        self.assertEqual(data["width"], 720)
        self.assertEqual(data["height"], 1280)
        self.assertEqual(data["format"], "PNG")
        self.assertEqual(data["fileName"], "still.png")
        self.assertEqual(data["fileSize"], self.image_path.stat().st_size)
        self.assertIsNone(data["warning"])

    def test_properties_endpoint_uses_the_resource_type(self) -> None:
        # The resource type picks the reader: untyped files fall back to the
        # extension, so an AUDIO row never reports video values.
        resource_id = self._create_resource("AUDIO", str(self.image_path))
        data = templates_router.get_resource_properties(resource_id, conn=self.conn)["data"]
        self.assertEqual(data["kind"], "AUDIO")
        self.assertIsNone(data["videoCodec"])
        self.assertIsNone(data["fps"])

    def test_properties_endpoint_404s_for_remote_urls(self) -> None:
        resource_id = self._create_resource("IMAGE", "https://example.com/still.png")
        with self.assertRaises(ApiError) as caught:
            templates_router.get_resource_properties(resource_id, conn=self.conn)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, "RESOURCE_FILE_NOT_FOUND")

    def test_properties_endpoint_404s_when_the_file_is_gone(self) -> None:
        missing = self.assets / "gone.png"
        resource_id = self._create_resource("IMAGE", str(missing))
        with self.assertRaises(ApiError) as caught:
            templates_router.get_resource_properties(resource_id, conn=self.conn)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, "RESOURCE_FILE_NOT_FOUND")

    def test_properties_endpoint_404s_for_an_unknown_resource(self) -> None:
        with self.assertRaises(ApiError) as caught:
            templates_router.get_resource_properties(9999, conn=self.conn)
        self.assertEqual(caught.exception.status_code, 404)
        self.assertEqual(caught.exception.code, "RESOURCE_NOT_FOUND")


if __name__ == "__main__":
    unittest.main()
