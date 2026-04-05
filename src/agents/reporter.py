"""Report generation agent wrapper."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import requests

from src.tools.report_writer import ReportWriterTool


class ReporterAgent:
    """Generate local report artifacts and optional LLM summaries."""

    def __init__(
        self,
        tool: ReportWriterTool | None = None,
        prompt_path: str | None = None,
        template_path: str = "config/report_template.md",
        output_dir: str = "output/reports",
        use_llm: bool = False,
        ollama_base_url: str | None = None,
        ollama_model: str | None = None,
    ):
        self.tool = tool or ReportWriterTool(template_path=template_path, output_dir=output_dir)
        self.prompt_path = Path(prompt_path) if prompt_path else self._default_prompt_path()
        self.use_llm = use_llm
        self.ollama_base_url = ollama_base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.ollama_model = ollama_model or os.getenv("OLLAMA_MODEL", "qwen2.5:3b")

    def run(
        self,
        report_payload: dict[str, Any],
        filename_prefix: str | None = None,
    ) -> dict[str, Any]:
        enriched_payload = self._enrich_payload(report_payload)
        artifacts = self.tool.write(enriched_payload, filename_prefix=filename_prefix)
        return {"report": enriched_payload, "artifacts": artifacts}

    def _enrich_payload(self, report_payload: dict[str, Any]) -> dict[str, Any]:
        payload = json.loads(json.dumps(report_payload))

        for team in payload.get("teams", []):
            if self.use_llm:
                try:
                    team["agent_summary"] = self._generate_llm_summary(team)
                except Exception:
                    team["agent_summary"] = team.get("agent_summary") or self._fallback_summary(team)
            else:
                team["agent_summary"] = team.get("agent_summary") or self._fallback_summary(team)

        return payload

    def _generate_llm_summary(self, team: dict[str, Any]) -> str:
        prompt = (
            self.read_prompt()
            + "\n\nSummarize this Jira team status in exactly 3 short factual sentences."
            + "\nReturn plain text only."
            + "\nDo not use bullets, markdown, headings, code fences, JSON, confirmations, or next steps.\n"
            + json.dumps(team, indent=2)
        )

        response = requests.post(
            f"{self.ollama_base_url.rstrip('/')}/api/generate",
            json={"model": self.ollama_model, "prompt": prompt, "stream": False},
            timeout=60,
        )
        response.raise_for_status()
        payload = response.json()
        summary = self._normalize_summary((payload.get("response") or "").strip())
        if not summary:
            raise ValueError("Ollama returned an empty summary")
        return summary

    @staticmethod
    def _fallback_summary(team: dict[str, Any]) -> str:
        metrics = team.get("metrics", {})
        planning = team.get("planning_inputs", {})
        return (
            f"{team['name']} has {metrics.get('total_issues', 0)} tracked issues, "
            f"{metrics.get('completion_pct', 0.0)}% completion, and "
            f"{metrics.get('blocker_count', 0)} active blockers. "
            f"Capacity signal: {planning.get('capacity_signal', 'No data')}."
        )

    def read_prompt(self) -> str:
        return self.prompt_path.read_text(encoding="utf-8")

    @staticmethod
    def _normalize_summary(summary: str) -> str:
        cleaned = re.sub(r"```.*?```", "\n", summary, flags=re.DOTALL)

        lines = []
        for raw_line in cleaned.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if line.startswith(("#", "```")):
                continue
            if re.match(
                r"(?i)^(here is|i have generated|i will now|please confirm|these artifacts capture)",
                line,
            ):
                continue
            if line.startswith(("- ", "* ")):
                line = line[2:].strip()
            if line.lower() in {"markdown", "json", "markdown:", "json:"}:
                continue
            lines.append(line)

        normalized = re.sub(r"\s+", " ", " ".join(lines)).strip()
        sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", normalized) if part.strip()]
        return " ".join(sentences[:3]).strip()

    @staticmethod
    def _default_prompt_path() -> Path:
        return Path(__file__).resolve().parents[2] / "config" / "prompts" / "reporter.md"
