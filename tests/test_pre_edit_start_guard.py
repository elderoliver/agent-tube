"""Regression tests for the start guard of the pre-editing process (Step 8).

The "Editing" step no longer starts the process when it is opened: the user
presses the "Start pre-editing" button. These tests cover the guard behind that
endpoint:

* a project whose process settings were never saved is rejected with
  ``SETTINGS_REQUIRED`` ("Save the process settings before starting the
  pre-editing process.");
* a project that already saved its settings can run the pre-editing process
  again after the rest of the workflow ran (``EDIT_*`` and ``DONE``), so a
  finished project keeps its result available.

Run with ``python -m unittest tests.test_pre_edit_start_guard`` (pytest collects
it as well).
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
from app.dal import project_dal  # noqa: E402
from app.errors import ApiError  # noqa: E402
from app.routers import process as process_router  # noqa: E402
from app.services import job_service, storage_service  # noqa: E402

NOW = "2026-01-01T00:00:00+00:00"

# Statuses reached after the pre-editing step: the settings stay saved, so the
# process can be started again from the "Editing" step.
FINISHED_STATUSES = (
    "EDIT_ANALYZING",
    "EDIT_REVIEW",
    "EDIT_RENDERING",
    "EDIT_DONE",
    "DONE",
)


class PreEditStartGuardTest(unittest.TestCase):
    """Only a project with saved process settings may start pre-editing."""

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)

        db_patch = mock.patch.object(database, "DATABASE_PATH", self.tmp_path / "test.db")
        db_patch.start()
        self.addCleanup(db_patch.stop)
        projects_patch = mock.patch.object(
            storage_service, "PROJECTS_DIR", self.tmp_path / "projects"
        )
        projects_patch.start()
        self.addCleanup(projects_patch.stop)
        assets_patch = mock.patch.object(storage_service, "ASSETS_DIR", self.tmp_path / "assets")
        assets_patch.start()
        self.addCleanup(assets_patch.stop)
        database.init_db()

        conn = database.connect()
        self.addCleanup(conn.close)
        self.conn = conn

        self.project_id = project_dal.create(conn, "Start guard", NOW)
        folder = self.tmp_path / "projects" / str(self.project_id)
        folder.mkdir(parents=True, exist_ok=True)
        self.video = folder / "source.mp4"
        self.video.write_bytes(b"video")
        project_dal.update(
            conn,
            self.project_id,
            {"folder_path": str(folder), "source_file": str(self.video)},
        )
        conn.commit()

        # The pre-editing work itself is out of scope here: only the guard is
        # exercised, so the background worker is never started.
        background = mock.patch.object(job_service, "run_in_background")
        self.run_in_background = background.start()
        self.addCleanup(background.stop)

    def _set_status(self, status: str) -> None:
        project_dal.update(self.conn, self.project_id, {"status": status})
        self.conn.commit()

    def test_start_is_rejected_before_the_settings_are_saved(self) -> None:
        self._set_status("UPLOADED")

        with self.assertRaises(ApiError) as ctx:
            process_router.start_pre_edit(self.project_id, conn=self.conn)

        self.assertEqual(ctx.exception.code, "SETTINGS_REQUIRED")
        self.assertIn("Save the process settings", ctx.exception.message)
        self.run_in_background.assert_not_called()

    def test_start_is_allowed_for_a_finished_project(self) -> None:
        for status in FINISHED_STATUSES:
            with self.subTest(status=status):
                self._set_status(status)
                response = process_router.start_pre_edit(self.project_id, conn=self.conn)
                data = response["data"]
                self.assertIsInstance(data["jobId"], int)
                self.assertEqual(data["status"], "PENDING")
                self.run_in_background.assert_called()


if __name__ == "__main__":
    unittest.main()
