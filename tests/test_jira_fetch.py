"""Tests for Jira issue fetching and normalization."""

from __future__ import annotations

import unittest

from src.tools.jira_fetch import JiraFetchTool


class _FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class _FakeConnection:
    base_url = "https://example.atlassian.net"

    def __init__(self, payload):
        self.payloads = payload if isinstance(payload, list) else [payload]
        self.calls = []

    def make_request(self, method, endpoint, **kwargs):
        self.calls.append((method, endpoint, kwargs))
        return _FakeResponse(self.payloads.pop(0))


class JiraFetchToolTests(unittest.TestCase):
    def test_build_jql_includes_project_sprint_and_labels(self):
        jql = JiraFetchTool.build_jql(
            project_key="PROJ",
            sprint="current",
            labels=["analytics", "reporting"],
            updated_since="2026-04-01",
        )

        self.assertIn('project = "PROJ"', jql)
        self.assertIn("sprint in openSprints()", jql)
        self.assertIn('labels = "analytics"', jql)
        self.assertIn('updated >= "2026-04-01"', jql)

    def test_fetch_issues_normalizes_common_fields(self):
        payload = {
            "isLast": True,
            "issues": [
                {
                    "key": "PROJ-1",
                    "fields": {
                        "summary": "Ship sprint report",
                        "status": {
                            "name": "In Progress",
                            "statusCategory": {"name": "In Progress"},
                        },
                        "assignee": {"displayName": "Alice Example", "accountId": "abc123"},
                        "priority": {"name": "Critical"},
                        "labels": ["analytics"],
                        "created": "2026-03-20T10:00:00+00:00",
                        "updated": "2026-04-04T12:30:00+00:00",
                        "resolutiondate": None,
                        "duedate": "2026-04-10T00:00:00+00:00",
                        "parent": {"key": "EPIC-1"},
                        "issuetype": {"name": "Story"},
                        "description": {
                            "type": "doc",
                            "content": [{"type": "paragraph", "content": [{"type": "text", "text": "Draft status update"}]}],
                        },
                        "comment": {
                            "comments": [
                                {
                                    "author": {"displayName": "Bob Reviewer"},
                                    "created": "2026-04-04T13:00:00+00:00",
                                    "body": {
                                        "type": "doc",
                                        "content": [
                                            {"type": "paragraph", "content": [{"type": "text", "text": "Needs a burndown chart"}]}
                                        ],
                                    },
                                }
                            ]
                        },
                        "customfield_10020": [{"name": "Sprint 12", "state": "active"}],
                        "customfield_10021": ["Impediment"],
                    },
                }
            ],
        }
        connection = _FakeConnection(payload)
        tool = JiraFetchTool(connection=connection)

        issues = tool.fetch_issues(project_key="PROJ", max_results=1)

        self.assertEqual(issues[0]["key"], "PROJ-1")
        self.assertEqual(issues[0]["current_sprint"], "Sprint 12")
        self.assertTrue(issues[0]["flagged"])
        self.assertEqual(issues[0]["latest_comment"]["author"], "Bob Reviewer")
        self.assertEqual(connection.calls[0][1], "/rest/api/3/search/jql")
        self.assertEqual(connection.calls[0][0], "POST")
        self.assertEqual(connection.calls[0][2]["json"]["jql"], 'project = "PROJ" AND sprint in openSprints()')

    def test_fetch_issues_uses_next_page_token_for_followup_pages(self):
        payloads = [
            {
                "isLast": False,
                "nextPageToken": "page-2",
                "issues": [{"key": "PROJ-1", "fields": {"summary": "First page"}}],
            },
            {
                "isLast": True,
                "issues": [{"key": "PROJ-2", "fields": {"summary": "Second page"}}],
            },
        ]
        connection = _FakeConnection(payloads)
        tool = JiraFetchTool(connection=connection)

        issues = tool.fetch_issues(project_key="PROJ")

        self.assertEqual([issue["key"] for issue in issues], ["PROJ-1", "PROJ-2"])
        self.assertNotIn("nextPageToken", connection.calls[0][2]["json"])
        self.assertEqual(connection.calls[1][2]["json"]["nextPageToken"], "page-2")


if __name__ == "__main__":
    unittest.main()
