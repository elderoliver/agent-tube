"""Regression tests for editing/removing generated items in the review step.

Three guarantees are covered:

* ``read_suggestion`` rebuilds the served ``templates`` from the project-scoped
  ``tblTemplate`` rows, so editing a prompt, removing a resource/template or
  removing an effect in the editing step persists for the suggestion and the
  renderer;
* ``refresh_prompt_resource`` downloads the next SerpAPI result for the
  resource's prompt, records it in the project's SerpAPI history and removes
  the previously downloaded file from the project's ``assets`` folder;
* editing a prompt drops the media downloaded for the previous prompt and the
  history of the results already used, so the search for the new prompt starts
  again at its best result (the review step searches the edited prompt right
  away instead of showing "no result was found").

Run with ``python -m unittest tests.test_pre_edit_review_edits`` (pytest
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
from app.models.transcript import TranscriptRead  # noqa: E402
from app.routers import templates as templates_router  # noqa: E402
from app.services import pre_edit_service, serpapi_service, storage_service  # noqa: E402

NOW = "2026-01-01T00:00:00+00:00"
TRANSCRIPT_GENERATED_AT = "2026-01-01T00:00:05+00:00"
SEARCH_URLS = [
    "https://cdn.example.com/cat-1.png",
    "https://cdn.example.com/cat-2.png",
    "https://cdn.example.com/cat-3.png",
]


class PreEditReviewEditTest(unittest.TestCase):
    """Edits made in the review step are served from the database rows."""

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

        self.project_id = project_dal.create(conn, "Review edits", NOW)
        conn.execute(
            "UPDATE tblProject SET folder_path = ? WHERE id = ?",
            (str(self.tmp_path / "projects" / str(self.project_id)), self.project_id),
        )

        # Library template with one prompt image and one uploaded image resource.
        self.source_template_id = template_dal.create(
            conn,
            {
                "project_id": None,
                "name": "Cat finder",
                "duration": 4,
                "prompt": "",
                "transparency": 100,
            },
            NOW,
        )

        uploaded = (
            storage_service.ASSETS_DIR
            / "templates"
            / str(self.source_template_id)
            / "source.png"
        )
        uploaded.parent.mkdir(parents=True, exist_ok=True)
        uploaded.write_bytes(b"png")
        self.prompt_resource_id = resource_dal.create(
            conn,
            self.source_template_id,
            "PROMPT_IMAGE",
            None,
            None,
            200,
            200,
            10,
            20,
            0,
            "00:00",
            NOW,
        )
        self.image_resource_id = resource_dal.create(
            conn,
            self.source_template_id,
            "IMAGE",
            None,
            str(uploaded),
            300,
            300,
            0,
            0,
            1,
            "00:01",
            NOW,
        )
        self.source_effect_id = effect_dal.insert(
            conn, "resource", self.image_resource_id, "EFFECT_FADE_OUT", ["0.5"], NOW
        )
        self.template_effect_id = effect_dal.insert(
            conn, "template", self.source_template_id, "EFFECT_ZOOM", ["1.0", "1.2", "5"], NOW
        )
        project_template_dal.create(conn, self.project_id, self.source_template_id, 0, NOW)
        conn.commit()

    def _patch_serpapi(self, urls: list[str]) -> None:
        search = mock.patch.object(
            serpapi_service, "search_media", side_effect=lambda *args, **kwargs: list(urls)
        )
        search.start()
        self.addCleanup(search.stop)

        def fake_download(url: str, destination, kind: str | None = None) -> str:
            directory = Path(destination)
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / Path(urlparse(url).path).name
            path.write_bytes(url.encode("utf-8"))
            return str(path)

        download = mock.patch.object(serpapi_service, "download", side_effect=fake_download)
        download.start()
        self.addCleanup(download.stop)

    def _persist(self, action: str = "cat dancing") -> None:
        templates = pre_edit_service._load_selected_templates(self.conn, self.project_id)
        items = [
            {
                "templateId": self.source_template_id,
                "resources": [
                    {"type": "PROMPT_IMAGE", "action": action, "timeIni": "00:00"},
                    {"type": "IMAGE", "action": None, "timeIni": "00:01"},
                ],
                "effects": [
                    {"effectName": "EFFECT_ZOOM", "parameters": ["1.0", "1.2", "5"]},
                ],
            }
        ]
        saved = pre_edit_service.persist_generated_templates(
            self.conn, self.project_id, items, templates
        )
        self.conn.commit()
        self.saved = saved

    def _edit_resource(self, resource_id: int, **fields) -> dict:
        """Call the update endpoint with the form defaults FastAPI would pass."""
        params: dict = {
            "type": None,
            "prompt": None,
            "url": None,
            "size_x": None,
            "size_y": None,
            "position_x": None,
            "position_y": None,
            "sort_order": None,
            "time_ini": None,
            "file": None,
        }
        params.update(fields)
        return templates_router.update_resource(resource_id, conn=self.conn, **params)

    def _suggestion(self) -> dict:
        transcript = TranscriptRead(
            video="source.mp4",
            model="base",
            language="en",
            generated_at=TRANSCRIPT_GENERATED_AT,
        )
        pre_edit_service._write_suggestion(
            self.project_id,
            agentId=1,
            agentName="Agent",
            apiVendor="openai",
            model="gpt",
            effort="",
            content="[]",
            templates=self.saved,
            generatedAt=NOW,
            transcriptGeneratedAt=TRANSCRIPT_GENERATED_AT,
        )
        suggestion = pre_edit_service.read_suggestion(self.project_id, transcript, self.conn)
        self.assertIsNotNone(suggestion)
        return suggestion

    def _generated_template_id(self) -> int:
        rows = template_dal.list_by_project(self.conn, self.project_id)
        self.assertEqual(len(rows), 1)
        return int(rows[0]["id"])

    def _generated_resources(self, type_: str) -> list[dict]:
        template_id = self._generated_template_id()
        return [
            row
            for row in resource_dal.list_by_template(self.conn, template_id)
            if row["type"] == type_
        ]

    def test_refresh_rotates_serpapi_results_and_removes_previous_file(self) -> None:
        self._patch_serpapi(SEARCH_URLS)
        self._persist()
        resource_id = int(self._generated_resources("PROMPT_IMAGE")[0]["id"])
        assets = storage_service.assets_dir(self.project_id)

        first = resource_dal.get_by_id(self.conn, resource_id)["file_path"]
        self.assertEqual(Path(first).name, "cat-1.png")
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            [SEARCH_URLS[0]],
        )

        for expected_url, expected_name in (
            (SEARCH_URLS[1], "cat-2.png"),
            (SEARCH_URLS[2], "cat-3.png"),
            (SEARCH_URLS[0], "cat-1.png"),
        ):
            previous = resource_dal.get_by_id(self.conn, resource_id)["file_path"]
            updated = pre_edit_service.refresh_prompt_resource(self.conn, resource_id)
            self.conn.commit()

            self.assertEqual(Path(updated["file_path"]).name, expected_name)
            self.assertEqual(Path(updated["file_path"]).parent, assets)
            self.assertFalse(Path(previous).exists())
            self.assertTrue(Path(updated["file_path"]).exists())
            self.assertIn(
                expected_url,
                pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            )

        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            SEARCH_URLS,
        )

    def test_refresh_resolves_a_prompt_that_failed_during_generation(self) -> None:
        self._patch_serpapi([])
        self._persist()

        resource_id = int(self._generated_resources("PROMPT_IMAGE")[0]["id"])
        row = resource_dal.get_by_id(self.conn, resource_id)
        self.assertIsNone(row["file_path"])
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            [],
        )

        self._patch_serpapi(SEARCH_URLS)
        updated = pre_edit_service.refresh_prompt_resource(self.conn, resource_id)
        self.assertEqual(Path(updated["file_path"]).name, "cat-1.png")

    def test_editing_a_prompt_searches_it_from_the_best_result_again(self) -> None:
        self._patch_serpapi(SEARCH_URLS)
        self._persist()

        resource_id = int(self._generated_resources("PROMPT_IMAGE")[0]["id"])
        pre_edit_service.refresh_prompt_resource(self.conn, resource_id)
        self.conn.commit()
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            SEARCH_URLS[:2],
        )

        # Editing another field keeps the history of the searched prompt.
        self._edit_resource(resource_id, size_x="240")
        self.conn.commit()
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            SEARCH_URLS[:2],
        )

        # A new prompt is a new search: the previous download is dropped and the
        # results used for the old prompt no longer count as used.
        previous = Path(resource_dal.get_by_id(self.conn, resource_id)["file_path"])
        self._edit_resource(resource_id, prompt="dogs running")
        self.conn.commit()

        row = resource_dal.get_by_id(self.conn, resource_id)
        self.assertEqual(row["prompt"], "dogs running")
        self.assertIsNone(row["file_path"])
        self.assertFalse(previous.exists())
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            [],
        )

        # The search for the new prompt therefore starts at the best result.
        updated = pre_edit_service.refresh_prompt_resource(self.conn, resource_id)
        self.conn.commit()
        self.assertEqual(Path(updated["file_path"]).name, "cat-1.png")
        self.assertEqual(updated["prompt"], "dogs running")

    def test_editing_an_unrelated_prompt_of_the_library_keeps_the_resource_history(self) -> None:
        self._patch_serpapi(SEARCH_URLS)
        self._persist()

        # The library resource is not a generated project copy, so it owns no
        # SerpAPI history and editing it never touches the project history.
        prompt_entry = self._generated_resources("PROMPT_IMAGE")[0]
        self._edit_resource(int(self.image_resource_id), prompt="library prompt")
        self.conn.commit()
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, int(prompt_entry["id"])),
            [SEARCH_URLS[0]],
        )

    def test_deleting_a_generated_resource_removes_its_asset_and_serpapi_history(self) -> None:
        self._patch_serpapi(SEARCH_URLS)
        self._persist()

        resource_id = int(self._generated_resources("PROMPT_IMAGE")[0]["id"])
        self.assertTrue(
            Path(resource_dal.get_by_id(self.conn, resource_id)["file_path"]).exists()
        )
        pre_edit_service.refresh_prompt_resource(self.conn, resource_id)
        self.conn.commit()
        current = Path(resource_dal.get_by_id(self.conn, resource_id)["file_path"])
        self.assertTrue(current.exists())
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            SEARCH_URLS[:2],
        )

        templates_router.delete_resource(resource_id, conn=self.conn)
        self.conn.commit()

        self.assertIsNone(resource_dal.get_by_id(self.conn, resource_id))
        self.assertFalse(current.exists())
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, resource_id),
            [],
        )

    def test_deleting_a_generated_template_keeps_the_shared_library_upload(self) -> None:
        self._patch_serpapi(SEARCH_URLS)
        self._persist()

        template_id = self._generated_template_id()
        prompt_row = self._generated_resources("PROMPT_IMAGE")[0]
        image_row = self._generated_resources("IMAGE")[0]
        library_upload = Path(image_row["file_path"])
        downloaded = Path(prompt_row["file_path"])

        self.assertTrue(library_upload.exists())
        self.assertTrue(library_upload.is_relative_to(storage_service.ASSETS_DIR))
        self.assertTrue(downloaded.exists())

        templates_router.delete_template(template_id, conn=self.conn)
        self.conn.commit()

        self.assertIsNone(template_dal.get_by_id(self.conn, template_id))
        self.assertIsNone(resource_dal.get_by_id(self.conn, int(prompt_row["id"])))
        self.assertFalse(downloaded.exists())
        self.assertTrue(library_upload.exists())
        self.assertEqual(
            pre_edit_service.used_serpapi_urls(self.project_id, int(prompt_row["id"])),
            [],
        )

    def test_suggestion_is_rebuilt_from_the_generated_template_rows(self) -> None:
        self._patch_serpapi(SEARCH_URLS)
        self._persist()

        template_id = self._generated_template_id()
        prompt_row = self._generated_resources("PROMPT_IMAGE")[0]
        image_row = self._generated_resources("IMAGE")[0]

        template = self._suggestion()["templates"][0]
        self.assertEqual(template["id"], template_id)
        self.assertEqual(template["templateId"], self.source_template_id)
        self.assertEqual(template["templateName"], "Cat finder")
        self.assertEqual(
            [effect["effectName"] for effect in template["effects"]], ["EFFECT_ZOOM"]
        )
        self.assertTrue(all(effect["id"] for effect in template["effects"]))

        by_id = {resource["id"]: resource for resource in template["resources"]}
        prompt_entry = by_id[int(prompt_row["id"])]
        self.assertEqual(prompt_entry["prompt"], "cat dancing")
        self.assertEqual(prompt_entry["action"], "cat dancing")
        self.assertEqual(prompt_entry["sizeX"], 200)
        self.assertEqual(prompt_entry["sizeY"], 200)
        self.assertEqual(prompt_entry["positionX"], 10)
        self.assertEqual(prompt_entry["positionY"], 20)
        self.assertEqual(prompt_entry["sortOrder"], 0)
        self.assertIsNone(prompt_entry["warning"])
        self.assertEqual(Path(prompt_entry["filePath"]).name, "cat-1.png")

        image_entry = by_id[int(image_row["id"])]
        self.assertEqual(
            [
                (effect["effectName"], effect["parameters"])
                for effect in image_entry["effects"]
            ],
            [("EFFECT_FADE_OUT", ["0.5"])],
        )
        self.assertTrue(all(effect["id"] for effect in image_entry["effects"]))

        # Editing the prompt of a generated resource is served by the suggestion.
        resource_dal.update(self.conn, int(prompt_row["id"]), {"prompt": "dogs running"})
        self.conn.commit()
        template = self._suggestion()["templates"][0]
        by_id = {resource["id"]: resource for resource in template["resources"]}
        edited = by_id[int(prompt_row["id"])]
        self.assertEqual(edited["prompt"], "dogs running")
        self.assertEqual(edited["action"], "dogs running")

        # Removing a resource removes it from the suggestion.
        resource_dal.delete(self.conn, int(image_row["id"]))
        self.conn.commit()
        template = self._suggestion()["templates"][0]
        self.assertEqual(
            [resource["id"] for resource in template["resources"]],
            [int(prompt_row["id"])],
        )

        # Removing the generated template removes it from the suggestion.
        template_dal.delete(self.conn, template_id)
        self.conn.commit()
        self.assertEqual(self._suggestion()["templates"], [])

    def test_suggestion_keeps_the_warning_of_unresolved_prompt_resources(self) -> None:
        self._patch_serpapi([])
        self._persist()

        prompt_entry = self._prompt_entry(self._suggestion())
        self.assertIsNone(prompt_entry["filePath"])
        self.assertIn("cat dancing", prompt_entry["warning"])

        # Refreshing the resource downloads a result and clears the warning.
        self._patch_serpapi(SEARCH_URLS)
        pre_edit_service.refresh_prompt_resource(self.conn, int(prompt_entry["id"]))
        self.conn.commit()
        prompt_entry = self._prompt_entry(self._suggestion())
        self.assertIsNone(prompt_entry["warning"])
        self.assertEqual(Path(prompt_entry["filePath"]).name, "cat-1.png")

    def test_removing_an_effect_removes_it_from_the_suggestion(self) -> None:
        self._patch_serpapi(SEARCH_URLS)
        self._persist()

        template = self._suggestion()["templates"][0]
        self.assertEqual(template["effects"][0]["effectName"], "EFFECT_ZOOM")

        effect_dal.delete(self.conn, "template", int(template["effects"][0]["id"]))
        self.conn.commit()
        self.assertEqual(self._suggestion()["templates"][0]["effects"], [])

        image_entry = next(
            resource for resource in template["resources"] if resource["type"] == "IMAGE"
        )
        effect_dal.delete(self.conn, "resource", int(image_entry["effects"][0]["id"]))
        self.conn.commit()
        template = self._suggestion()["templates"][0]
        image_entry = next(
            resource for resource in template["resources"] if resource["type"] == "IMAGE"
        )
        self.assertEqual(image_entry["effects"], [])

    @staticmethod
    def _prompt_entry(suggestion: dict) -> dict:
        template = suggestion["templates"][0]
        return next(
            resource
            for resource in template["resources"]
            if resource["type"] == "PROMPT_IMAGE"
        )


if __name__ == "__main__":
    unittest.main()
