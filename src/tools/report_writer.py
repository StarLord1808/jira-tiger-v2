"""Markdown and JSON output writer for Jira progress reports."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jinja2 import Environment


class ReportWriterTool:
    """Render and persist report artifacts to local files."""

    def __init__(self, template_path: str, output_dir: str = "output/reports"):
        self.template_path = Path(template_path)
        self.output_dir = Path(output_dir)

    def render_markdown(self, report_payload: dict[str, Any]) -> str:
        template_text = self.template_path.read_text(encoding="utf-8")
        environment = Environment(trim_blocks=True, lstrip_blocks=True)
        template = environment.from_string(template_text)
        return template.render(report=report_payload).strip() + "\n"

    def write(
        self,
        report_payload: dict[str, Any],
        filename_prefix: str | None = None,
    ) -> dict[str, str]:
        self.output_dir.mkdir(parents=True, exist_ok=True)

        if filename_prefix is None:
            filename_prefix = datetime.now(timezone.utc).date().isoformat()

        markdown = self.render_markdown(report_payload)
        markdown_path = self.output_dir / f"{filename_prefix}_summary.md"
        json_path = self.output_dir / f"{filename_prefix}_raw.json"

        markdown_path.write_text(markdown, encoding="utf-8")
        json_path.write_text(json.dumps(report_payload, indent=2, ensure_ascii=False), encoding="utf-8")

        return {
            "markdown_path": str(markdown_path),
            "json_path": str(json_path),
        }

