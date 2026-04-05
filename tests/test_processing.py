"""Tests for team grouping and blocker detection."""

from __future__ import annotations

import unittest

from src.tools.data_processing import DataProcessingTool


class DataProcessingToolTests(unittest.TestCase):
    def setUp(self):
        self.tool = DataProcessingTool(blocker_age_days=5)
        self.team_config = {
            "teams": [
                {
                    "name": "Data Platform",
                    "workstream": "Platform",
                    "jira_labels": ["data-platform"],
                    "members": ["alice example"],
                },
                {
                    "name": "Analytics",
                    "workstream": "Insights",
                    "jira_labels": ["analytics"],
                    "members": ["bob reviewer"],
                },
            ]
        }
        self.issues = [
            {
                "key": "PROJ-1",
                "summary": "Refactor pipeline",
                "status": "In Progress",
                "assignee": "Alice Example",
                "priority": "Critical",
                "labels": ["data-platform"],
                "created": "2026-03-20T10:00:00+00:00",
                "updated": "2026-03-25T10:00:00+00:00",
                "resolution_date": None,
                "due_date": "2026-04-02T00:00:00+00:00",
                "flagged": True,
                "current_sprint": "Sprint 12",
                "latest_comment": {"body": "Blocked on review", "created": "2026-03-25T11:00:00+00:00"},
                "url": "https://example.atlassian.net/browse/PROJ-1",
            },
            {
                "key": "PROJ-2",
                "summary": "Close analytics tasks",
                "status": "Done",
                "assignee": "Bob Reviewer",
                "priority": "Medium",
                "labels": ["analytics"],
                "created": "2026-03-29T10:00:00+00:00",
                "updated": "2026-04-03T10:00:00+00:00",
                "resolution_date": "2026-04-03T10:00:00+00:00",
                "due_date": "2026-04-04T00:00:00+00:00",
                "flagged": False,
                "current_sprint": "Sprint 12",
                "latest_comment": {},
                "url": "https://example.atlassian.net/browse/PROJ-2",
            },
            {
                "key": "PROJ-3",
                "summary": "Investigate unmapped issue",
                "status": "To Do",
                "assignee": "",
                "priority": "Low",
                "labels": ["unknown"],
                "created": "2026-04-01T08:00:00+00:00",
                "updated": "2026-04-04T08:00:00+00:00",
                "resolution_date": None,
                "due_date": None,
                "flagged": False,
                "current_sprint": "Sprint 12",
                "latest_comment": {},
                "url": "https://example.atlassian.net/browse/PROJ-3",
            },
        ]

    def test_build_report_payload_groups_issues_and_detects_blockers(self):
        payload = self.tool.build_report_payload(
            issues=self.issues,
            team_config=self.team_config,
            project_key="PROJ",
            sprint="Sprint 12",
            report_date="2026-04-05T00:00:00+00:00",
            lookback_days=14,
        )

        platform = next(team for team in payload["teams"] if team["name"] == "Data Platform")
        analytics = next(team for team in payload["teams"] if team["name"] == "Analytics")
        unmapped = next(team for team in payload["teams"] if team["name"] == "Unmapped")

        self.assertEqual(platform["metrics"]["blocker_count"], 1)
        self.assertIn("Flagged in Jira", platform["blockers"][0]["reasons"])
        self.assertEqual(analytics["metrics"]["done_issues"], 1)
        self.assertEqual(unmapped["metrics"]["total_issues"], 1)
        self.assertEqual(payload["overall"]["team_count"], 3)


if __name__ == "__main__":
    unittest.main()

