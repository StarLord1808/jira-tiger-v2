"""CLI entrypoint for the Jira progress reporter."""

from __future__ import annotations

import argparse
import sys

from dotenv import load_dotenv

from src.crew import JiraProgressCrew, load_project_key


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate team Jira progress reports.")
    parser.add_argument("--project", help="Jira project key. Falls back to JIRA_PROJECT_KEY.")
    parser.add_argument("--sprint", default="current", help='Sprint name or "current".')
    parser.add_argument("--labels", nargs="*", help="Optional Jira labels used to narrow the query.")
    parser.add_argument("--updated-since", help="Optional Jira updated date filter in YYYY-MM-DD format.")
    parser.add_argument("--lookback-days", type=int, default=14, help="Reporting lookback window.")
    parser.add_argument("--jql", help="Custom JQL query. Overrides the generated query.")
    parser.add_argument("--team-config", default="config/teams.yaml", help="Path to team mapping YAML.")
    parser.add_argument(
        "--template",
        default="config/report_template.md",
        help="Path to the Markdown report template.",
    )
    parser.add_argument("--output-dir", default="output/reports", help="Directory for generated reports.")
    parser.add_argument("--max-results", type=int, help="Optional upper bound for fetched Jira issues.")
    parser.add_argument("--use-llm", action="store_true", help="Use Ollama to enrich team summaries.")
    parser.add_argument(
        "--blocker-age-days",
        type=int,
        default=5,
        help="Mark non-done issues as blockers after this many stale days.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    parser = build_parser()
    args = parser.parse_args(argv)

    project_key = load_project_key(args.project)
    if not project_key and not args.jql:
        parser.error("either --project or JIRA_PROJECT_KEY is required unless --jql is provided")

    crew = JiraProgressCrew(
        team_config_path=args.team_config,
        template_path=args.template,
        output_dir=args.output_dir,
        blocker_age_days=args.blocker_age_days,
        use_llm=args.use_llm,
    )
    result = crew.kickoff(
        project_key=project_key or "custom-query",
        sprint=args.sprint,
        lookback_days=args.lookback_days,
        labels=args.labels,
        updated_since=args.updated_since,
        custom_jql=args.jql,
        max_results=args.max_results,
    )

    print(f"Markdown report: {result['artifacts']['markdown_path']}")
    print(f"JSON report: {result['artifacts']['json_path']}")
    print(f"Issues processed: {len(result['issues'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

