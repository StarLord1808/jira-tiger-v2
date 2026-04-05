"""Tests for report rendering and artifact writing."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.agents.reporter import ReporterAgent
from src.tools.report_writer import ReportWriterTool


class ReportWriterToolTests(unittest.TestCase):
    def test_write_renders_markdown_and_json(self):
        report_payload = {
            "project_key": "PROJ",
            "sprint": "Sprint 12",
            "generated_at": "2026-04-05T00:00:00+00:00",
            "window": {"start": "2026-03-22", "end": "2026-04-05"},
            "overall": {
                "total_issues": 2,
                "completion_pct": 50.0,
                "in_progress_issues": 1,
                "blocker_count": 1,
                "team_count": 1,
                "status_distribution": {"Done": 1, "In Progress": 1},
            },
            "workstreams": [{"name": "Platform", "total_issues": 2, "completion_pct": 50.0, "blocker_count": 1}],
            "teams": [
                {
                    "name": "Data Platform",
                    "workstream": "Platform",
                    "metrics": {
                        "total_issues": 2,
                        "done_issues": 1,
                        "in_progress_issues": 1,
                        "completion_pct": 50.0,
                        "burndown": {"done": 1, "open": 1},
                    },
                    "updated_issues": [{"key": "PROJ-1", "summary": "Refactor pipeline", "status": "In Progress", "assignee": "Alice"}],
                    "blockers": [{"key": "PROJ-1", "summary": "Refactor pipeline", "reasons": ["Flagged in Jira"]}],
                    "planning_inputs": {"carryover_count": 1, "velocity_trend": "Steady", "capacity_signal": "Watch load"},
                    "agent_summary": "Data Platform needs attention on one blocked item.",
                }
            ],
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            writer = ReportWriterTool(
                template_path="config/report_template.md",
                output_dir=temp_dir,
            )
            artifacts = writer.write(report_payload, filename_prefix="2026-04-05_proj")

            markdown_path = Path(artifacts["markdown_path"])
            json_path = Path(artifacts["json_path"])

            self.assertTrue(markdown_path.exists())
            self.assertTrue(json_path.exists())
            self.assertIn("Data Platform", markdown_path.read_text(encoding="utf-8"))
            self.assertIn("PROJ", json_path.read_text(encoding="utf-8"))

    def test_llm_summary_normalization_removes_meta_output(self):
        raw_summary = """
        Here is a concise status update for the team:

        - The team has no active Jira issues.
        - Completion remains at 0%.
        - No blockers were reported.

        I will now generate the final Markdown and JSON artifacts for local files.
        """

        normalized = ReporterAgent._normalize_summary(raw_summary)

        self.assertEqual(
            normalized,
            "The team has no active Jira issues. Completion remains at 0%. No blockers were reported.",
        )


if __name__ == "__main__":
    unittest.main()
