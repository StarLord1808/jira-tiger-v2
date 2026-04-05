"""Extraction agent wrapper."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Sequence

from src.tools.jira_fetch import JiraFetchTool


class ExtractorAgent:
    """Thin wrapper around JiraFetchTool with prompt metadata for CrewAI integration."""

    def __init__(self, tool: JiraFetchTool | None = None, prompt_path: str | None = None):
        self.tool = tool or JiraFetchTool()
        self.prompt_path = Path(prompt_path) if prompt_path else self._default_prompt_path()

    def run(
        self,
        project_key: str,
        sprint: str | None = "current",
        labels: Sequence[str] | None = None,
        updated_since: str | None = None,
        custom_jql: str | None = None,
        extra_fields: Sequence[str] | None = None,
        max_results: int | None = None,
    ) -> list[dict[str, Any]]:
        return self.tool.fetch_issues(
            project_key=project_key,
            sprint=sprint,
            labels=labels,
            updated_since=updated_since,
            custom_jql=custom_jql,
            extra_fields=extra_fields,
            max_results=max_results,
        )

    def read_prompt(self) -> str:
        return self.prompt_path.read_text(encoding="utf-8")

    @staticmethod
    def _default_prompt_path() -> Path:
        return Path(__file__).resolve().parents[2] / "config" / "prompts" / "extractor.md"

