from __future__ import annotations

import tempfile
import unittest
from datetime import date
from pathlib import Path

from linkedin_connector import letter_quality
from linkedin_connector.diagnostics import DiagnosticsStore


LETTER = ("Pietro Bonato\n[Date]\n\nDear Hiring Team,\n\nI am writing to express my interest. "
          "I am eager and excited to leverage my skills.\n\nBest regards,\nPietro")


class LetterQualityTests(unittest.TestCase):
    def test_date_placeholder_is_filled(self) -> None:
        filled = letter_quality.fill_date(LETTER, date(2026, 11, 18))
        self.assertIn("18 November 2026", filled)
        self.assertNotIn("[Date]", filled)

    def test_style_issues_and_placeholders_are_reported(self) -> None:
        report = letter_quality.analyze(LETTER)
        phrases = {item["phrase"] for item in report["style_issues"]}
        self.assertTrue({"I am writing to express", "eager", "excited", "leverage"} <= phrases)
        self.assertEqual(report["placeholders"], ["[Date]"])
        self.assertTrue(report["blocking"])
        clean = letter_quality.analyze(letter_quality.fill_date("Dear team,\n\nI built a tool.\n\n[Date]"))
        self.assertEqual(clean["blocking"], [])
        self.assertEqual(clean["style_issues"], [])

    def test_revision_comment_names_the_phrases(self) -> None:
        comment = letter_quality.revision_comment(letter_quality.analyze(LETTER))
        self.assertIn('"eager"', comment)
        self.assertIn("learning_generalizable=false", comment)

    def test_example_validation(self) -> None:
        self.assertFalse(letter_quality.looks_like_cover_letter("Sample letter 1")[0])
        body = "I built Python tools for my team and I worked with stakeholders. " * 15
        self.assertTrue(letter_quality.looks_like_cover_letter(f"Dear team,\n\n{body}\n\nBest regards")[0])


class DiagnosticsTests(unittest.TestCase):
    def test_reports_are_saved_and_summarized(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            store = DiagnosticsStore(Path(folder) / "jobs.sqlite3")
            store.save("1", "r1", "READY", {"stage_ms": {"agent:reviewer": 100}, "models": ["m"],
                                            "laya": {"selection_state": "FALLBACK"},
                                            "quality_before": {"style_issues": [{"phrase": "eager", "count": 1}]},
                                            "quality_rewrite": {"applied": True}, "style_examples": ["a", "b"]})
            store.save("2", "r2", "REVIEW", {"review_reasons": ["agent_flag"],
                                             "laya": {"selection_state": "READY"}})
            summary = store.summary(days=1)
            self.assertEqual(summary["generations"], 2)
            self.assertEqual(summary["outcomes"], {"READY": 1, "REVIEW": 1})
            self.assertEqual(summary["laya_used_ratio"], 0.5)
            self.assertEqual(summary["quality_rewrites_applied"], 1)
            self.assertEqual(summary["style_phrases_before_fix"], {"eager": 1})
            self.assertEqual(store.latest("2")[0]["outcome"], "REVIEW")
            self.assertTrue(summary["findings"])


if __name__ == "__main__":
    unittest.main()
