"""Jira REST API wrapper for issue extraction."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

from src.connection.jira_connection import JiraConnectionManager
from src.utils.formatters import format_content_to_markdown

DEFAULT_FIELDS = (
    "summary",
    "status",
    "assignee",
    "priority",
    "labels",
    "created",
    "updated",
    "resolutiondate",
    "duedate",
    "parent",
    "issuetype",
    "description",
    "comment",
    "customfield_10016",
    "customfield_10020",
    "customfield_10021",
    "customfield_10026",
    "customfield_10028",
)

COMMON_STORY_POINT_FIELDS = ("customfield_10016", "customfield_10026", "customfield_10028")
COMMON_SPRINT_FIELDS = ("sprint", "customfield_10020")
COMMON_FLAGGED_FIELDS = ("flagged", "customfield_10021")


class JiraFetchTool:
    """Extract and normalize Jira issue data."""

    def __init__(self, connection: JiraConnectionManager | None = None):
        self.connection = connection or JiraConnectionManager()

    @staticmethod
    def build_jql(
        project_key: str,
        sprint: str | None = None,
        labels: Sequence[str] | None = None,
        updated_since: str | None = None,
        extra_clauses: Sequence[str] | None = None,
    ) -> str:
        """Build a conservative JQL query for the report run."""
        clauses = [f'project = "{project_key}"']

        if sprint == "current":
            clauses.append("sprint in openSprints()")
        elif sprint:
            clauses.append(f'sprint = "{sprint}"')

        if labels:
            label_clause = " OR ".join(f'labels = "{label}"' for label in labels)
            clauses.append(f"({label_clause})")

        if updated_since:
            clauses.append(f'updated >= "{updated_since}"')

        if extra_clauses:
            clauses.extend(clause for clause in extra_clauses if clause)

        return " AND ".join(clauses)

    def fetch_issues(
        self,
        project_key: str,
        sprint: str | None = "current",
        labels: Sequence[str] | None = None,
        updated_since: str | None = None,
        custom_jql: str | None = None,
        extra_fields: Sequence[str] | None = None,
        page_size: int = 50,
        max_results: int | None = None,
    ) -> list[dict[str, Any]]:
        """Fetch Jira issues and normalize them for downstream processing."""
        if not custom_jql and not project_key:
            raise ValueError("project_key is required when custom_jql is not provided")

        jql = custom_jql or self.build_jql(
            project_key=project_key,
            sprint=sprint,
            labels=labels,
            updated_since=updated_since,
        )
        field_names = list(dict.fromkeys(DEFAULT_FIELDS + tuple(extra_fields or ())))

        issues: list[dict[str, Any]] = []
        next_page_token: str | None = None

        while True:
            remaining = None if max_results is None else max_results - len(issues)
            if remaining is not None and remaining <= 0:
                break

            response = self.connection.make_request(
                method="POST",
                endpoint="/rest/api/3/search/jql",
                json={
                    "jql": jql,
                    "maxResults": min(page_size, remaining) if remaining is not None else page_size,
                    "fields": field_names,
                    **({"nextPageToken": next_page_token} if next_page_token else {}),
                },
            )
            payload = response.json()
            page = payload.get("issues", [])
            if not page:
                break

            for issue in page:
                issues.append(self.normalize_issue(issue))
                if max_results is not None and len(issues) >= max_results:
                    break

            next_page_token = payload.get("nextPageToken")
            if payload.get("isLast") is True or not next_page_token:
                break

        return issues

    def normalize_issue(self, issue: dict[str, Any]) -> dict[str, Any]:
        """Normalize a Jira issue document into a report-friendly structure."""
        fields = issue.get("fields") or {}
        assignee = fields.get("assignee") or {}
        status = fields.get("status") or {}
        priority = fields.get("priority") or {}
        parent = fields.get("parent") or {}
        comments = self._extract_comments(fields)
        latest_comment = comments[-1] if comments else None

        return {
            "key": issue.get("key"),
            "summary": fields.get("summary") or "",
            "status": status.get("name") or "Unknown",
            "status_category": (status.get("statusCategory") or {}).get("name"),
            "assignee": assignee.get("displayName") or assignee.get("emailAddress") or "",
            "assignee_account_id": assignee.get("accountId"),
            "priority": priority.get("name") or "Unknown",
            "labels": list(fields.get("labels") or []),
            "created": self._normalize_datetime(fields.get("created")),
            "updated": self._normalize_datetime(fields.get("updated")),
            "resolution_date": self._normalize_datetime(fields.get("resolutiondate")),
            "due_date": self._normalize_datetime(fields.get("duedate")),
            "issue_type": (fields.get("issuetype") or {}).get("name"),
            "parent_issue": parent.get("key"),
            "description": format_content_to_markdown(fields.get("description")),
            "story_points": self._first_present(fields, COMMON_STORY_POINT_FIELDS),
            "flagged": self._extract_flagged(fields),
            "sprint_names": self._extract_sprint_names(fields),
            "current_sprint": self._extract_current_sprint(fields),
            "comments": comments,
            "latest_comment": latest_comment,
            "url": self._build_issue_url(issue.get("key")),
        }

    def _build_issue_url(self, issue_key: str | None) -> str | None:
        if not issue_key:
            return None
        base_url = getattr(self.connection, "base_url", None)
        if not base_url:
            return None
        return f"{base_url.rstrip('/')}/browse/{issue_key}"

    def _extract_comments(self, fields: dict[str, Any]) -> list[dict[str, Any]]:
        comment_block = fields.get("comment") or {}
        comments = []

        for comment in comment_block.get("comments", []):
            comments.append(
                {
                    "author": (comment.get("author") or {}).get("displayName") or "",
                    "created": self._normalize_datetime(comment.get("created")),
                    "body": format_content_to_markdown(comment.get("body")),
                }
            )

        return comments

    def _extract_flagged(self, fields: dict[str, Any]) -> bool:
        for field_name in COMMON_FLAGGED_FIELDS:
            value = fields.get(field_name)
            if isinstance(value, bool):
                return value
            if isinstance(value, str) and value.strip():
                return True
            if isinstance(value, list) and value:
                return True
        return False

    def _extract_current_sprint(self, fields: dict[str, Any]) -> str | None:
        sprint_names = self._extract_sprint_names(fields)
        return sprint_names[0] if sprint_names else None

    def _extract_sprint_names(self, fields: dict[str, Any]) -> list[str]:
        sprint_values: list[Any] = []

        for field_name in COMMON_SPRINT_FIELDS:
            value = fields.get(field_name)
            if value:
                sprint_values.extend(self._to_list(value))

        if not sprint_values:
            for key, value in fields.items():
                if key.startswith("customfield_") and self._looks_like_sprint_field(value):
                    sprint_values.extend(self._to_list(value))

        sprint_names = []
        for value in sprint_values:
            sprint_name = self._parse_sprint_name(value)
            if sprint_name and sprint_name not in sprint_names:
                sprint_names.append(sprint_name)

        return sprint_names

    @staticmethod
    def _looks_like_sprint_field(value: Any) -> bool:
        if isinstance(value, dict):
            return "name" in value and "state" in value
        if isinstance(value, list):
            return any(JiraFetchTool._looks_like_sprint_field(item) for item in value)
        if isinstance(value, str):
            return "name=" in value and "state=" in value
        return False

    @staticmethod
    def _parse_sprint_name(value: Any) -> str | None:
        if isinstance(value, dict):
            return value.get("name")
        if isinstance(value, str) and "name=" in value:
            for segment in value.split(","):
                if segment.startswith("name="):
                    return segment.split("=", 1)[1]
        return None

    @staticmethod
    def _first_present(fields: dict[str, Any], field_names: Iterable[str]) -> Any:
        for field_name in field_names:
            value = fields.get(field_name)
            if value not in (None, "", []):
                return value
        return None

    @staticmethod
    def _to_list(value: Any) -> list[Any]:
        if isinstance(value, list):
            return value
        return [value]

    @staticmethod
    def _normalize_datetime(value: Any) -> str | None:
        if not value:
            return None

        if isinstance(value, datetime):
            dt = value
        else:
            text = str(value).strip()
            if text.endswith("Z"):
                text = text[:-1] + "+00:00"
            try:
                dt = datetime.fromisoformat(text)
            except ValueError:
                return text

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        return dt.astimezone(timezone.utc).isoformat()
