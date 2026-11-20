from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from linkedin_connector.application_store import ApplicationStore, _clean_company_name
from linkedin_connector.database import JobStore
from linkedin_connector.research_pages import is_job_board_url, match_source_urls


def research(url: str = "https://www.example.com/about?utm_source=openai", cited: str = "https://example.com/about/"):
    return {"summary": "Overview.", "sources": [{"url": url, "title": "About"}],
            "facts": [{"claim": "Works in analytics.", "kind": "documented_fact", "source_urls": [cited]}],
            "gaps": "", "search_calls": 1}


class CompanyProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.store = JobStore(Path(folder.name) / "jobs.sqlite3")
        self.app = ApplicationStore(self.store)

    def test_facts_survive_tracking_parameters(self) -> None:
        self.assertEqual(match_source_urls(["https://example.com/about"],
                                           ["https://www.example.com/about?utm_source=openai"]),
                         ["https://www.example.com/about?utm_source=openai"])
        self.assertTrue(self.app.save_company_research("Example AG", research()))
        self.assertEqual(len(self.app.get_company_research("Example AG")["facts"]), 1)

    def test_job_boards_are_not_company_sources(self) -> None:
        self.assertTrue(is_job_board_url("https://ch.linkedin.com/jobs/view/123?utm_source=openai"))
        self.assertFalse(is_job_board_url("https://www.roche.com/about"))
        self.assertFalse(self.app.save_company_research(
            "Roche", research("https://ch.linkedin.com/jobs/view/1", "https://ch.linkedin.com/jobs/view/1")))

    def test_names_are_normalized_and_parent_profile_is_reused(self) -> None:
        self.assertEqual(_clean_company_name("Roche Holding AG"), "roche")
        self.assertEqual(_clean_company_name("PwC Italy - Phenom People"), "pwc italy")
        self.assertEqual(_clean_company_name("Dexterous Endoscopes (hiring!)"), "dexterous endoscopes")
        self.app.save_company_research("Novartis", research())
        self.app.save_company_research("Johnson & Johnson", research())
        self.assertIsNotNone(self.app.get_company_research("Novartis Pro"))
        self.assertIsNotNone(self.app.get_company_research("Johnson & Johnson MedTech"))
        self.assertIsNone(self.app.get_company_research("Siemens"))

    def test_stale_and_incomplete_profiles_are_refreshed_on_next_use(self) -> None:
        self.app.save_company_research("Example", research())
        incomplete = research()
        incomplete["facts"] = []
        self.app.save_company_research("Empty Co", incomplete)
        status = self.app.company_profile_status()
        self.assertEqual((status["total"], status["incomplete"]), (2, 1))
        self.assertEqual(self.app.reset_incomplete_company_profiles()["profiles"], 1)
        self.assertIsNone(self.app.get_company_research("Empty Co"))
        self.assertIsNotNone(self.app.get_company_research("Example"))
        self.assertIsNone(self.app.get_company_research("Example", max_age_days=-1))


if __name__ == "__main__":
    unittest.main()
