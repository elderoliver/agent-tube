"""Regression tests for resource-level effects (``tblResourceEffects``).

Two guarantees are covered:

* the pre-edit flow copies the library template resource's effects to the
  project-scoped resource created by ``persist_generated_templates``;
* the renderer applies them, including duration-dependent effects on image
  resources that carry no duration of their own.

Run with ``python -m unittest tests.test_resource_effects`` (pytest collects it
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

from app import database  # noqa: E402
from app.dal import (  # noqa: E402
    effect_dal,
    project_dal,
    project_template_dal,
    resource_dal,
    template_dal,
)
from app.services import moviepy_service, pre_edit_service, storage_service  # noqa: E402

NOW = "2026-01-01T00:00:00+00:00"


class ResourceEffectPropagationTest(unittest.TestCase):
    """Library template resource effects reach the generated project resource."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)

        db_patch = mock.patch.object(database, "DATABASE_PATH", self.tmp_path / "test.db")
        db_patch.start()
        self.addCleanup(db_patch.stop)
        database.init_db()

        conn = database.connect()
        self.addCleanup(conn.close)
        self.conn = conn

        self.project_id = project_dal.create(conn, "Resource effects", NOW)
        conn.execute(
            "UPDATE tblProject SET folder_path = ? WHERE id = ?",
            (str(self.tmp_path / "projects" / str(self.project_id)), self.project_id),
        )

        # Library template with one image resource carrying two effects.
        self.source_template_id = template_dal.create(
            conn,
            {
                "project_id": None,
                "name": "Person finder",
                "duration": 4,
                "prompt": "",
                "transparency": 100,
            },
            NOW,
        )
        self.source_resource_id = resource_dal.create(
            conn,
            self.source_template_id,
            "IMAGE",
            None,
            str(self.tmp_path / "source.png"),
            200,
            200,
            10,
            20,
            0,
            "00:00",
            NOW,
        )
        effect_dal.insert(
            conn, "resource", self.source_resource_id, "EFFECT_ZOOM", ["1.0", "1.4", "6"], NOW
        )
        effect_dal.insert(
            conn, "resource", self.source_resource_id, "EFFECT_FADE_OUT", ["0.5"], NOW
        )
        project_template_dal.create(conn, self.project_id, self.source_template_id, 0, NOW)
        conn.commit()

    def _generated_resources(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT r.* FROM tblTemplateResource r "
            "JOIN tblTemplate t ON t.id = r.template_id "
            "WHERE t.project_id = ? ORDER BY r.id ASC",
            (self.project_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def test_selected_template_resources_carry_their_effects(self) -> None:
        templates = pre_edit_service._load_selected_templates(self.conn, self.project_id)
        self.assertEqual(len(templates), 1)
        resource = templates[0]["resources"][0]
        self.assertEqual(
            [effect["effect_name"] for effect in resource["effects"]],
            ["EFFECT_ZOOM", "EFFECT_FADE_OUT"],
        )

    def test_persisted_template_resource_copies_effects(self) -> None:
        templates = pre_edit_service._load_selected_templates(self.conn, self.project_id)
        items = [
            {
                "templateId": self.source_template_id,
                "resources": [{"type": "IMAGE", "action": None, "timeIni": "00:03"}],
                "effects": [],
            }
        ]

        saved = pre_edit_service.persist_generated_templates(
            self.conn, self.project_id, items, templates
        )
        self.conn.commit()

        self.assertEqual(len(saved), 1)
        self.assertEqual(
            saved[0]["resources"][0]["effects"],
            [
                {"effectName": "EFFECT_ZOOM", "parameters": ["1.0", "1.4", "6"]},
                {"effectName": "EFFECT_FADE_OUT", "parameters": ["0.5"]},
            ],
        )

        generated = self._generated_resources()
        self.assertEqual(len(generated), 1)
        self.assertEqual(generated[0]["time_ini"], "00:03")
        copied = effect_dal.list_by(self.conn, "resource", generated[0]["id"])
        self.assertEqual(
            [
                (
                    effect["effect_name"],
                    effect["parameter_1"],
                    effect["parameter_2"],
                    effect["parameter_3"],
                )
                for effect in copied
            ],
            [("EFFECT_ZOOM", "1.0", "1.4", "6"), ("EFFECT_FADE_OUT", "0.5", None, None)],
        )

    def test_repersisting_replaces_generated_effects(self) -> None:
        templates = pre_edit_service._load_selected_templates(self.conn, self.project_id)
        items = [
            {
                "templateId": self.source_template_id,
                "resources": [{"type": "IMAGE", "action": None, "timeIni": "00:00"}],
                "effects": [],
            }
        ]

        pre_edit_service.persist_generated_templates(self.conn, self.project_id, items, templates)
        pre_edit_service.persist_generated_templates(self.conn, self.project_id, items, templates)
        self.conn.commit()

        generated = self._generated_resources()
        self.assertEqual(len(generated), 1)
        copied = effect_dal.list_by(self.conn, "resource", generated[0]["id"])
        self.assertEqual(len(copied), 2)
        total = self.conn.execute("SELECT COUNT(*) FROM tblResourceEffects").fetchone()[0]
        # Two rows on the source resource + two rows on the generated resource.
        self.assertEqual(total, 4)



class ResourceEffectRenderTest(unittest.TestCase):
    """The renderer applies resource effects, also on duration-less images."""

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

        assets = self.tmp_path / "projects" / "7" / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        self.image_path = assets / "overlay.png"
        self._write_png(self.image_path)

    @staticmethod
    def _write_png(path: Path) -> None:
        import numpy as np
        from PIL import Image

        Image.fromarray(np.full((120, 120, 3), 128, dtype="uint8")).save(path)

    def test_image_resource_applies_zoom_and_fade_out(self) -> None:
        resource = {
            "id": 1,
            "type": "IMAGE",
            "file_path": str(self.image_path),
            "time_ini": "00:00",
            "effects": [
                {
                    "effect_name": "EFFECT_ZOOM",
                    "parameter_1": "1.0",
                    "parameter_2": "1.4",
                    "parameter_3": "6",
                },
                {"effect_name": "EFFECT_FADE_OUT", "parameter_1": "0.5"},
            ],
        }
        template = {"id": 1, "duration": 4, "transparency": 100}
        timeline = {"duration": 4.0, "size": (320, 240), "cuts": []}

        clip, meta = moviepy_service._build_resource_clip(
            resource, template, timeline, lambda clip: clip
        )
        self.addCleanup(clip.close)

        self.assertIn("EFFECT_ZOOM", meta["chips"])
        self.assertIn("EFFECT_FADE_OUT", meta["chips"])
        self.assertEqual(meta["notes"], [])
        self.assertAlmostEqual(meta["start"], 0.0)
        # No position configured: the 120x120 image is centred on the 320x240 canvas.
        self.assertEqual(meta["detail"], "From 00:00 to 00:04 at (100, 60)")


if __name__ == "__main__":
    unittest.main()
