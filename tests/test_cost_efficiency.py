from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from linkedin_connector.ai_config import AISettingsStore, default_settings
from linkedin_connector.generation import compact_rules_for_api
from linkedin_connector.job_sheet import build_job_sheet, sheet_as_text

POSTING = """About us
We build medical devices.

Your tasks:
- Develop Python data pipelines
- Work with regulatory teams

Ihr Profil:
- Master in Biomedical Engineering
- Fluent English and German
- Experience with Snowflake is a plus

Nice to have:
- Streamlit dashboards

Please include your transcript. Job ID: R-12345
"""


class JobSheetTests(unittest.TestCase):
    def test_multilingual_sections_are_structured(self) -> None:
        sheet = build_job_sheet({"title": "Data Engineering Intern", "description": POSTING})
        self.assertTrue(sheet["structured"])
        self.assertIn("Develop Python data pipelines", sheet["responsibilities"])
        self.assertIn("Master in Biomedical Engineering", sheet["must_have"])
        self.assertIn("Experience with Snowflake is a plus", sheet["nice_to_have"])
        self.assertIn("Streamlit dashboards", sheet["nice_to_have"])
        self.assertEqual(sheet["languages_mentioned"], ["English", "German"])
        self.assertEqual(sheet["seniority"], "internship")
        self.assertEqual(sheet["job_reference"], "R-12345")
        self.assertTrue(sheet["application_instructions"])
        self.assertIn("Requisiti obbligatori", sheet_as_text(sheet))


class RulesTests(unittest.TestCase):
    def test_chat_only_sections_are_not_sent_to_the_api(self) -> None:
        rules = ("# Assistant\n\n## Purpose\nWrite well.\n\n## File creation and naming\nMake DOCX.\n\n"
                 "## Cover-letter requirements\nFive paragraphs.\n\n## Final response format\nSections.\n")
        compact = compact_rules_for_api(rules)
        self.assertIn("Write well.", compact)
        self.assertIn("Five paragraphs.", compact)
        self.assertNotIn("Make DOCX.", compact)
        self.assertNotIn("Sections.", compact)


class SettingsTests(unittest.TestCase):
    def test_optional_settings_survive_a_dashboard_save(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "automation.json"
            store = AISettingsStore(path)
            store.save({**default_settings(), "parallel_jobs": 2, "auto_skip_reviewer": True})
            store.save(default_settings())  # the dashboard form does not know the optional keys
            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(saved["parallel_jobs"], 2)
            self.assertTrue(store.load()["auto_skip_reviewer"])


if __name__ == "__main__":
    unittest.main()
