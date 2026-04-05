"""Processing agent wrapper."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from src.tools.data_processing import DataProcessingTool


class ProcessorAgent:
    """Wrap team config loading and issue processing."""

    def __init__(
        self,
        tool: DataProcessingTool | None = None,
        prompt_path: str | None = None,
        team_config_path: str = "config/teams.yaml",
    ):
        self.tool = tool or DataProcessingTool()
        self.prompt_path = Path(prompt_path) if prompt_path else self._default_prompt_path()
        self.team_config_path = team_config_path

    def run(
        self,
        issues: list[dict[str, Any]],
        project_key: str,
        sprint: str | None = None,
        lookback_days: int = 14,
        report_date: str | None = None,
    ) -> dict[str, Any]:
        team_config = self.tool.load_team_config(self.team_config_path)
        return self.tool.build_report_payload(
            issues=issues,
            team_config=team_config,
            project_key=project_key,
            sprint=sprint,
            lookback_days=lookback_days,
            report_date=report_date,
        )

    def read_prompt(self) -> str:
        return self.prompt_path.read_text(encoding="utf-8")

    @staticmethod
    def _default_prompt_path() -> Path:
        return Path(__file__).resolve().parents[2] / "config" / "prompts" / "processor.md"

