"""Regression tests for matching generated resources to the source template.

The editing agent may apply the resources of a template more than once (for
example one IMAGE + PROMPT_IMAGE pair per person found in the video). Each
entry has to be matched to a source resource of the same type so a repeated
entry keeps the source ``file_path``, size, position, sort order and effects
instead of being generated empty (``file_path = NULL``).

Run with ``python -m unittest tests.test_generated_resource_matching`` (pytest
collects it as well).
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.parse import urlparse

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
from app.services import pre_edit_service, serpapi_service, storage_service  # noqa: E402

NOW = "2026-01-01T00:00:00+00:00"


class GeneratedResourceMatchingTest(unittest.TestCase):
    """Repeated resource entries keep the static configuration of the source."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)

        db_patch = mock.patch.object(database, "DATABASE_PATH", self.tmp_path / "test.db")
        db_patch.start()
        self.addCleanup(db_patch.stop)
        assets_patch = mock.patch.object(storage_service, "ASSETS_DIR", self.tmp_path / "assets")
        assets_patch.start()
        self.addCleanup(assets_patch.stop)
        projects_patch = mock.patch.object(
            storage_service, "PROJECTS_DIR", self.tmp_path / "projects"
        )
        projects_patch.start()
        self.addCleanup(projects_patch.stop)
        database.init_db()

        conn = database.connect()
        self.addCleanup(conn.close)
        self.conn = conn

        self.project_id = project_dal.create(conn, "Generated resources", NOW)
        conn.execute(
            "UPDATE tblProject SET folder_path = ? WHERE id = ?",
            (str(self.tmp_path / "projects" / str(self.project_id)), self.project_id),
        )

        # Library template with one uploaded image and one prompt image, like
        # the "find people in the video" template of the catalog.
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
        self.image_path = self._library_upload(self.source_template_id, "source.png")
        self.image_resource_id = resource_dal.create(
            conn,
            self.source_template_id,
            "IMAGE",
            None,
            self.image_path,
            300,
            300,
            10,
            20,
            1,
            "00:00",
            NOW,
        )
        effect_dal.insert(
            conn, "resource", self.image_resource_id, "EFFECT_FADE_OUT", ["0.5"], NOW
        )
        resource_dal.create(
            conn,
            self.source_template_id,
            "PROMPT_IMAGE",
            "search prompt",
            None,
            200,
            200,
            0,
            0,
            2,
            "00:00",
            NOW,
        )
        project_template_dal.create(conn, self.project_id, self.source_template_id, 0, NOW)
        conn.commit()

    def _library_upload(self, template_id: int, name: str) -> str:
        path = storage_service.ASSETS_DIR / "templates" / str(template_id) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"png")
        return str(path)

    def _patch_serpapi(self) -> None:
        search = mock.patch.object(
            serpapi_service,
            "search_media",
            side_effect=lambda *args, **kwargs: ["https://cdn.example.com/cat-1.png"],
        )
        search.start()
        self.addCleanup(search.stop)

        def fake_download(url: str, destination, kind: str | None = None) -> str:
            directory = Path(destination)
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / Path(urlparse(url).path).name
            path.write_bytes(b"png")
            return str(path)

        download = mock.patch.object(serpapi_service, "download", side_effect=fake_download)
        download.start()
        self.addCleanup(download.stop)

    def _persist(self, entries: list[dict]) -> list[dict]:
        templates = pre_edit_service._load_selected_templates(self.conn, self.project_id)
        items = [{"templateId": self.source_template_id, "resources": entries, "effects": []}]
        saved = pre_edit_service.persist_generated_templates(
            self.conn, self.project_id, items, templates
        )
        self.conn.commit()
        return saved[0]["resources"]

    def _generated_resources(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT r.* FROM tblTemplateResource r "
            "JOIN tblTemplate t ON t.id = r.template_id "
            "WHERE t.project_id = ? ORDER BY r.id ASC",
            (self.project_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def _repeated_entries(self) -> list[dict]:
        """The agent applies the template resources twice (two people found)."""
        return [
            {"type": "IMAGE", "action": None, "timeIni": "00:10"},
            {"type": "PROMPT_IMAGE", "action": "first person", "timeIni": "00:10"},
            {"type": "IMAGE", "action": None, "timeIni": "00:30"},
            {"type": "PROMPT_IMAGE", "action": "second person", "timeIni": "00:30"},
        ]

    def test_repeated_entries_keep_the_source_image_file_path(self) -> None:
        self._patch_serpapi()
        resources = self._persist(self._repeated_entries())

        self.assertEqual(
            [resource["type"] for resource in resources],
            ["IMAGE", "PROMPT_IMAGE", "IMAGE", "PROMPT_IMAGE"],
        )
        generated = self._generated_resources()
        self.assertEqual(len(generated), 4)
        for row in generated:
            if row["type"] == "IMAGE":
                self.assertEqual(row["file_path"], self.image_path)
                self.assertEqual((row["size_x"], row["size_y"]), (300, 300))
                self.assertEqual((row["position_x"], row["position_y"]), (10, 20))
            else:
                self.assertIsNotNone(row["file_path"])
                self.assertEqual(Path(row["file_path"]).name, "cat-1.png")
                self.assertEqual((row["size_x"], row["size_y"]), (200, 200))
                self.assertEqual((row["position_x"], row["position_y"]), (0, 0))
            self.assertEqual(row["sort_order"], 1 if row["type"] == "IMAGE" else 2)
        self.assertEqual(
            [row["time_ini"] for row in generated], ["00:10", "00:10", "00:30", "00:30"]
        )

    def test_repeated_entries_copy_the_source_resource_effects(self) -> None:
        self._patch_serpapi()
        self._persist(self._repeated_entries())

        images = [row for row in self._generated_resources() if row["type"] == "IMAGE"]
        self.assertEqual(len(images), 2)
        for row in images:
            effects = effect_dal.list_by(self.conn, "resource", row["id"])
            self.assertEqual(
                [(effect["effect_name"], effect["parameter_1"]) for effect in effects],
                [("EFFECT_FADE_OUT", "0.5")],
            )

    def test_repeated_entries_cycle_through_the_source_resources_of_a_type(self) -> None:
        second_upload = self._library_upload(self.source_template_id, "second.png")
        resource_dal.create(
            self.conn,
            self.source_template_id,
            "IMAGE",
            None,
            second_upload,
            320,
            320,
            0,
            0,
            3,
            "00:00",
            NOW,
        )
        self.conn.commit()

        self._persist(
            [
                {"type": "IMAGE", "action": None, "timeIni": "00:10"},
                {"type": "IMAGE", "action": None, "timeIni": "00:20"},
                {"type": "IMAGE", "action": None, "timeIni": "00:30"},
            ]
        )

        generated = self._generated_resources()
        self.assertEqual(
            [row["file_path"] for row in generated],
            [self.image_path, second_upload, self.image_path],
        )

    def test_entry_without_source_resource_of_its_type_stays_empty(self) -> None:
        resources = self._persist([{"type": "AUDIO", "action": None, "timeIni": "00:05"}])

        self.assertEqual(len(resources), 1)
        self.assertIsNone(resources[0]["filePath"])
        generated = self._generated_resources()
        self.assertEqual(len(generated), 1)
        self.assertEqual(generated[0]["type"], "AUDIO")
        self.assertIsNone(generated[0]["file_path"])


if __name__ == "__main__":
    unittest.main()
