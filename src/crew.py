"""Sequential Jira reporting pipeline with optional CrewAI hooks."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from typing import Any, Sequence

from dotenv import load_dotenv

from src.agents.extractor import ExtractorAgent
from src.agents.processor import ProcessorAgent
from src.agents.reporter import ReporterAgent


class JiraProgressCrew:
    """Orchestrate extraction, processing, and report writing."""

    def __init__(
        self,
        team_config_path: str = "config/teams.yaml",
        template_path: str = "config/report_template.md",
        output_dir: str = "output/reports",
        blocker_age_days: int = 5,
        use_llm: bool = False,
    ):
        load_dotenv()
        self.extractor = ExtractorAgent()
        self.processor = ProcessorAgent(team_config_path=team_config_path)
        self.processor.tool.blocker_age_days = blocker_age_days
        self.reporter = ReporterAgent(
            template_path=template_path,
            output_dir=output_dir,
            use_llm=use_llm,
        )

    def kickoff(
        self,
        project_key: str,
        sprint: str | None = "current",
        lookback_days: int = 14,
        labels: Sequence[str] | None = None,
        updated_since: str | None = None,
        custom_jql: str | None = None,
        extra_fields: Sequence[str] | None = None,
        max_results: int | None = None,
        report_date: str | None = None,
    ) -> dict[str, Any]:
        if not updated_since:
            updated_since = (datetime.now(timezone.utc) - timedelta(days=lookback_days)).date().isoformat()

        issues = self.extractor.run(
            project_key=project_key,
            sprint=sprint,
            labels=labels,
            updated_since=updated_since,
            custom_jql=custom_jql,
            extra_fields=extra_fields,
            max_results=max_results,
        )

        report_payload = self.processor.run(
            issues=issues,
            project_key=project_key,
            sprint=sprint,
            lookback_days=lookback_days,
            report_date=report_date,
        )

        filename_prefix = f"{datetime.now(timezone.utc).date().isoformat()}_{project_key.lower()}"
        report_output = self.reporter.run(report_payload=report_payload, filename_prefix=filename_prefix)

        return {
            "issues": issues,
            "report": report_output["report"],
            "artifacts": report_output["artifacts"],
        }


def load_project_key(explicit_project_key: str | None = None) -> str | None:
    load_dotenv()
    return explicit_project_key or os.getenv("JIRA_PROJECT_KEY")

