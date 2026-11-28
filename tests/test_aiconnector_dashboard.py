"""Readable download names, extra application documents and download tracking."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from linkedin_connector.database import JobStore, JobStoreError, normalize_application_requirements
from linkedin_connector.letter_filenames import (
    abbreviate_position,
    assign_download_filenames,
    candidate_name_from_context,
    candidate_token,
    cover_letter_basename,
)

DESCRIPTION = "A complete job description with enough words to be accepted by the store."


class LetterFilenameTests(unittest.TestCase):
    def test_position_is_shortened_and_cleaned(self) -> None:
        self.assertEqual(abbreviate_position("MES Automation Engineer 80-100% (m/f/d)"), "MES-Automation-Engineer")
        self.assertEqual(
            abbreviate_position("Junior Automation & Controls Engineer (SY-EPC-CCS-2026-254-GRAE)"),
            "Junior-Automation-Controls-Engineer")
        self.assertEqual(
            abbreviate_position("Internship - Development of a Self-Powered Iontophoretic Patch"),
            "Internship-Development-Self-Powered")
        self.assertEqual(abbreviate_position("Ingénieur·e système"), "Ingenieure-systeme")
        self.assertEqual(abbreviate_position("(m/f/d)"), "Position")
        long_label = abbreviate_position("Embedded Software & Systems Engineer for Quantum Experimental Control")
        self.assertLessEqual(len(long_label), 40)
        self.assertNotRegex(long_label, r'[<>:"/\\|?* ]')

    def test_full_name_month_and_same_month_versions(self) -> None:
        self.assertEqual(candidate_token("Pietro Bonato"), "PietroBonato")
        self.assertEqual(candidate_token(""), "Candidate")
        self.assertEqual(
            cover_letter_basename("Software Test Engineer 80–100%", "Pietro Bonato", "2026-11-25T21:08:35+00:00"),
            "Software-Test-Engineer_CoverLetter_PietroBonato_1126")
        letters = [
            {"id": 1, "version": 1, "file_format": "pdf", "created_at": "2026-11-10T10:00:00+00:00"},
            {"id": 2, "version": 1, "file_format": "docx", "created_at": "2026-11-10T10:00:00+00:00"},
            {"id": 3, "version": 2, "file_format": "pdf", "created_at": "2026-11-20T10:00:00+00:00"},
            {"id": 4, "version": 3, "file_format": "pdf", "created_at": "2026-12-02T10:00:00+00:00"},
        ]
        names = assign_download_filenames("MES Modeler 80-100%", "Pietro Bonato", letters)
        self.assertEqual(names[1], "MES-Modeler_CoverLetter_PietroBonato_1126.pdf")
        self.assertEqual(names[2], "MES-Modeler_CoverLetter_PietroBonato_1126.docx")
        self.assertEqual(names[3], "MES-Modeler_CoverLetter_PietroBonato_1126_v2.pdf")
        self.assertEqual(names[4], "MES-Modeler_CoverLetter_PietroBonato_1226.pdf")

    def test_candidate_name_comes_from_context_heading(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            context = Path(folder) / "CANDIDATE_CONTEXT.md"
            context.write_text("\n# Candidate Context - Maria Rossi\n\ntext\n", encoding="utf-8")
            self.assertEqual(candidate_name_from_context(context), "Maria Rossi")
            self.assertEqual(candidate_name_from_context(Path(folder) / "missing.md"), "")


class ApplicationRequirementTests(unittest.TestCase):
    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.store = JobStore(Path(self.folder.name) / "jobs.sqlite3")

    def tearDown(self) -> None:
        self.folder.cleanup()

    def _save(self, **extra: object) -> dict[str, object]:
        job, created = self.store.create_chatgpt_job(
            title="MES Modeler", company="Lonza", location="Stein", description=DESCRIPTION,
            job_url="https://example.com/jobs/1", application_url="https://example.com/jobs/1",
            cover_letter_text="Dear Team,\nletter\nKind regards", preparation_channel="chat", **extra)
        self.assertTrue(created)
        return job

    def test_requirements_are_validated_saved_and_listed(self) -> None:
        job = self._save(application_requirements=["  Certificato  di laurea ", "certificato di laurea", "Transcript"])
        self.assertEqual(job["application_requirements"], ["Certificato di laurea", "Transcript"])
        job_id = str(job["linkedin_job_id"])
        updated = self.store.set_application_requirements(job_id, [])
        self.assertEqual(updated["application_requirements"], [])
        with self.assertRaises(JobStoreError):
            normalize_application_requirements("not a list")
        with self.assertRaises(JobStoreError):
            normalize_application_requirements(["x" * 301])
        with self.assertRaises(JobStoreError):
            self.store.set_application_requirements("missing", ["CV"])

    def test_download_mark_is_recorded(self) -> None:
        job = self._save()
        job_id = str(job["linkedin_job_id"])
        self.assertEqual(self.store.get_job(job_id)["letter_downloaded_at"], "")
        self.store.mark_letter_downloaded(job_id)
        self.assertTrue(self.store.get_job(job_id)["letter_downloaded_at"])

    def test_existing_database_gains_the_new_columns(self) -> None:
        path = Path(self.folder.name) / "legacy.sqlite3"
        JobStore(path)
        connection = sqlite3.connect(path)
        try:
            # Simulate a database created before these columns existed.
            connection.execute("ALTER TABLE jobs DROP COLUMN application_requirements")
            connection.execute("ALTER TABLE jobs DROP COLUMN letter_downloaded_at")
            connection.commit()
        finally:
            connection.close()
        JobStore(path)
        connection = sqlite3.connect(path)
        try:
            columns = {row[1] for row in connection.execute("PRAGMA table_info(jobs)")}
        finally:
            connection.close()
        self.assertIn("application_requirements", columns)
        self.assertIn("letter_downloaded_at", columns)


if __name__ == "__main__":
    unittest.main()
