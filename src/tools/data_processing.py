"""Issue grouping, metrics, and blocker detection for Jira progress reports."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd
import yaml

DONE_STATUSES = {"done", "closed", "resolved"}
IN_PROGRESS_STATUSES = {"in progress", "in review", "review", "testing", "qa", "blocked"}


class DataProcessingTool:
    """Convert normalized Jira issues into team and workstream report payloads."""

    def __init__(self, blocker_age_days: int = 5):
        self.blocker_age_days = blocker_age_days

    @staticmethod
    def load_team_config(config_path: str) -> dict[str, Any]:
        with open(config_path, "r", encoding="utf-8") as file:
            config = yaml.safe_load(file) or {}

        teams = []
        for team in config.get("teams", []):
            if not team.get("name"):
                continue
            teams.append(
                {
                    "name": team["name"],
                    "workstream": team.get("workstream") or team["name"],
                    "jira_labels": list(team.get("jira_labels") or []),
                    "members": list(team.get("members") or []),
                }
            )

        return {"teams": teams}

    def build_report_payload(
        self,
        issues: list[dict[str, Any]],
        team_config: dict[str, Any],
        project_key: str,
        sprint: str | None = None,
        lookback_days: int = 14,
        report_date: str | datetime | None = None,
    ) -> dict[str, Any]:
        report_dt = self._parse_datetime(report_date) or datetime.now(timezone.utc)
        window_start = report_dt - timedelta(days=lookback_days)
        teams = team_config.get("teams", [])

        rows = [self._issue_to_row(issue, teams, report_dt, window_start) for issue in issues]
        frame = pd.DataFrame(rows)

        team_summaries = [
            self._build_team_summary(
                team=team,
                frame=frame[frame["team_name"] == team["name"]] if not frame.empty else pd.DataFrame(),
                window_start=window_start,
                report_dt=report_dt,
            )
            for team in teams
        ]

        if not frame.empty and "Unmapped" in set(frame["team_name"]):
            team_summaries.append(
                self._build_team_summary(
                    team={
                        "name": "Unmapped",
                        "workstream": "Unmapped",
                        "jira_labels": [],
                        "members": [],
                    },
                    frame=frame[frame["team_name"] == "Unmapped"],
                    window_start=window_start,
                    report_dt=report_dt,
                )
            )

        workstreams = self._build_workstream_summary(frame)
        overall = self._build_overall_summary(frame, team_summaries)

        return {
            "project_key": project_key,
            "sprint": sprint or "current",
            "generated_at": report_dt.isoformat(),
            "window": {
                "start": window_start.date().isoformat(),
                "end": report_dt.date().isoformat(),
            },
            "overall": overall,
            "workstreams": workstreams,
            "teams": team_summaries,
        }

    def _issue_to_row(
        self,
        issue: dict[str, Any],
        teams: list[dict[str, Any]],
        report_dt: datetime,
        window_start: datetime,
    ) -> dict[str, Any]:
        matched_team = self._match_team(issue, teams)
        updated_dt = self._parse_datetime(issue.get("updated"))
        created_dt = self._parse_datetime(issue.get("created"))
        resolution_dt = self._parse_datetime(issue.get("resolution_date"))
        due_dt = self._parse_datetime(issue.get("due_date"))
        status = issue.get("status") or "Unknown"
        status_group = self._status_group(status)
        assignee = issue.get("assignee") or ""
        blocker_reasons = self._detect_blockers(
            issue=issue,
            status_group=status_group,
            assignee=assignee,
            updated_dt=updated_dt,
            due_dt=due_dt,
            report_dt=report_dt,
        )

        latest_comment = issue.get("latest_comment") or {}

        return {
            "key": issue.get("key"),
            "summary": issue.get("summary") or "",
            "status": status,
            "status_group": status_group,
            "assignee": assignee,
            "priority": issue.get("priority") or "Unknown",
            "labels": list(issue.get("labels") or []),
            "team_name": matched_team["name"],
            "workstream": matched_team["workstream"],
            "created_dt": created_dt,
            "updated_dt": updated_dt,
            "resolution_dt": resolution_dt,
            "due_dt": due_dt,
            "current_sprint": issue.get("current_sprint"),
            "url": issue.get("url"),
            "description": issue.get("description") or "",
            "flagged": bool(issue.get("flagged")),
            "blocker_reasons": blocker_reasons,
            "is_blocker": bool(blocker_reasons),
            "is_done": status_group == "done",
            "worked_recently": bool(updated_dt and updated_dt >= window_start),
            "completed_recently": bool(resolution_dt and resolution_dt >= window_start),
            "days_since_update": self._days_since(updated_dt, report_dt),
            "latest_comment_body": latest_comment.get("body") or "",
            "latest_comment_created": latest_comment.get("created"),
        }

    @staticmethod
    def _match_team(issue: dict[str, Any], teams: list[dict[str, Any]]) -> dict[str, Any]:
        labels = {label.lower() for label in issue.get("labels") or []}
        assignee = (issue.get("assignee") or "").lower()

        for team in teams:
            team_labels = {label.lower() for label in team.get("jira_labels") or []}
            members = {member.lower() for member in team.get("members") or []}
            if labels & team_labels or (assignee and assignee in members):
                return team

        return {"name": "Unmapped", "workstream": "Unmapped"}

    def _build_team_summary(
        self,
        team: dict[str, Any],
        frame: pd.DataFrame,
        window_start: datetime,
        report_dt: datetime,
    ) -> dict[str, Any]:
        if frame.empty:
            return {
                "name": team["name"],
                "workstream": team["workstream"],
                "members": team.get("members", []),
                "metrics": {
                    "total_issues": 0,
                    "done_issues": 0,
                    "in_progress_issues": 0,
                    "completion_pct": 0.0,
                    "status_distribution": {},
                    "blocker_count": 0,
                    "burndown": {"done": 0, "open": 0},
                },
                "updated_issues": [],
                "completed_issues": [],
                "blockers": [],
                "planning_inputs": {
                    "carryover_count": 0,
                    "velocity_trend": "No recent completed work.",
                    "capacity_signal": "No data",
                },
                "agent_summary": f"{team['name']} has no Jira issues matched in the current reporting window.",
            }

        status_distribution = {
            status: int(count) for status, count in Counter(frame["status"]).most_common()
        }
        total_issues = int(len(frame))
        done_issues = int(frame["is_done"].sum())
        in_progress_issues = int((frame["status_group"] == "in_progress").sum())
        blocker_count = int(frame["is_blocker"].sum())
        completion_pct = round((done_issues / total_issues) * 100, 1) if total_issues else 0.0
        updated_issues = self._issue_list(frame[frame["worked_recently"]].sort_values("updated_dt", ascending=False))
        completed_issues = self._issue_list(
            frame[frame["completed_recently"]].sort_values("resolution_dt", ascending=False)
        )
        blockers = self._issue_list(
            frame[frame["is_blocker"]].sort_values(["priority", "updated_dt"], ascending=[True, True]),
            include_reasons=True,
        )

        carryover = frame[(~frame["is_done"]) & (frame["created_dt"].notna()) & (frame["created_dt"] < window_start)]
        velocity = int(len(completed_issues))

        planning_inputs = {
            "carryover_count": int(len(carryover)),
            "velocity_trend": self._velocity_trend(velocity, int(len(updated_issues))),
            "capacity_signal": self._capacity_signal(
                blocker_count=blocker_count,
                total_issues=total_issues,
                carryover_count=int(len(carryover)),
                in_progress_issues=in_progress_issues,
            ),
        }

        return {
            "name": team["name"],
            "workstream": team["workstream"],
            "members": team.get("members", []),
            "metrics": {
                "total_issues": total_issues,
                "done_issues": done_issues,
                "in_progress_issues": in_progress_issues,
                "completion_pct": completion_pct,
                "status_distribution": status_distribution,
                "blocker_count": blocker_count,
                "burndown": {"done": done_issues, "open": max(total_issues - done_issues, 0)},
            },
            "updated_issues": updated_issues,
            "completed_issues": completed_issues,
            "blockers": blockers,
            "planning_inputs": planning_inputs,
            "agent_summary": self._fallback_team_summary(
                team_name=team["name"],
                completion_pct=completion_pct,
                blocker_count=blocker_count,
                updated_count=int(len(updated_issues)),
                planning_inputs=planning_inputs,
                report_dt=report_dt,
            ),
        }

    @staticmethod
    def _build_workstream_summary(frame: pd.DataFrame) -> list[dict[str, Any]]:
        if frame.empty:
            return []

        summaries = []
        for workstream, workstream_frame in frame.groupby("workstream"):
            total_issues = int(len(workstream_frame))
            done_issues = int(workstream_frame["is_done"].sum())
            completion_pct = round((done_issues / total_issues) * 100, 1) if total_issues else 0.0
            summaries.append(
                {
                    "name": workstream,
                    "total_issues": total_issues,
                    "completion_pct": completion_pct,
                    "blocker_count": int(workstream_frame["is_blocker"].sum()),
                }
            )

        return sorted(summaries, key=lambda item: item["name"])

    @staticmethod
    def _build_overall_summary(frame: pd.DataFrame, team_summaries: list[dict[str, Any]]) -> dict[str, Any]:
        if frame.empty:
            return {
                "total_issues": 0,
                "done_issues": 0,
                "in_progress_issues": 0,
                "completion_pct": 0.0,
                "status_distribution": {},
                "blocker_count": 0,
                "team_count": len(team_summaries),
            }

        total_issues = int(len(frame))
        done_issues = int(frame["is_done"].sum())
        in_progress_issues = int((frame["status_group"] == "in_progress").sum())

        return {
            "total_issues": total_issues,
            "done_issues": done_issues,
            "in_progress_issues": in_progress_issues,
            "completion_pct": round((done_issues / total_issues) * 100, 1) if total_issues else 0.0,
            "status_distribution": {
                status: int(count) for status, count in Counter(frame["status"]).most_common()
            },
            "blocker_count": int(frame["is_blocker"].sum()),
            "team_count": len(team_summaries),
        }

    @staticmethod
    def _issue_list(frame: pd.DataFrame, include_reasons: bool = False) -> list[dict[str, Any]]:
        issues = []
        for _, row in frame.iterrows():
            issue = {
                "key": row["key"],
                "summary": row["summary"],
                "status": row["status"],
                "assignee": row["assignee"],
                "priority": row["priority"],
                "updated": DataProcessingTool._stringify_datetime(row["updated_dt"]),
                "resolution_date": DataProcessingTool._stringify_datetime(row["resolution_dt"]),
                "url": row["url"],
            }
            if include_reasons:
                issue["reasons"] = list(row["blocker_reasons"])
            issues.append(issue)
        return issues

    def _detect_blockers(
        self,
        issue: dict[str, Any],
        status_group: str,
        assignee: str,
        updated_dt: datetime | None,
        due_dt: datetime | None,
        report_dt: datetime,
    ) -> list[str]:
        reasons = []
        days_since_update = self._days_since(updated_dt, report_dt)
        priority = (issue.get("priority") or "").lower()

        if updated_dt and days_since_update is not None and days_since_update > self.blocker_age_days and status_group != "done":
            reasons.append(f"No update for {days_since_update} days")
        if issue.get("flagged"):
            reasons.append("Flagged in Jira")
        if priority in {"blocker", "critical"} and status_group != "done":
            reasons.append(f"Priority is {issue.get('priority')}")
        if not assignee and status_group == "in_progress":
            reasons.append("Unassigned while in progress")
        if due_dt and due_dt < report_dt and status_group != "done":
            reasons.append("Past due date")

        return reasons

    @staticmethod
    def _status_group(status: str) -> str:
        lowered = status.lower()
        if lowered in DONE_STATUSES:
            return "done"
        if lowered in IN_PROGRESS_STATUSES:
            return "in_progress"
        return "todo"

    @staticmethod
    def _velocity_trend(completed_recently: int, updated_recently: int) -> str:
        if completed_recently >= 5:
            return "Strong completion pace in the current window."
        if completed_recently >= 1:
            return "Steady completion pace, but still dependent on follow-through."
        if updated_recently >= 1:
            return "Work is moving, but no recent completed tickets were detected."
        return "No recent completed work."

    @staticmethod
    def _capacity_signal(
        blocker_count: int,
        total_issues: int,
        carryover_count: int,
        in_progress_issues: int,
    ) -> str:
        if total_issues == 0:
            return "No data"
        if blocker_count > 0 or carryover_count > max(2, total_issues // 3):
            return "At risk"
        if in_progress_issues > max(3, total_issues // 2):
            return "Watch load"
        return "Healthy"

    @staticmethod
    def _fallback_team_summary(
        team_name: str,
        completion_pct: float,
        blocker_count: int,
        updated_count: int,
        planning_inputs: dict[str, Any],
        report_dt: datetime,
    ) -> str:
        blocker_phrase = "no active blockers" if blocker_count == 0 else f"{blocker_count} active blockers"
        return (
            f"As of {report_dt.date().isoformat()}, {team_name} is {completion_pct}% complete in the current "
            f"snapshot, with {updated_count} issues updated recently and {blocker_phrase}. "
            f"Carryover count is {planning_inputs['carryover_count']} and the current capacity signal is "
            f"{planning_inputs['capacity_signal']}."
        )

    @staticmethod
    def _parse_datetime(value: str | datetime | None) -> datetime | None:
        if value is None or value == "":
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
                try:
                    dt = datetime.fromisoformat(f"{text}T00:00:00+00:00")
                except ValueError:
                    return None

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @staticmethod
    def _days_since(value: datetime | None, reference: datetime) -> int | None:
        if value is None:
            return None
        return max((reference - value).days, 0)

    @staticmethod
    def _stringify_datetime(value: datetime | None) -> str | None:
        return value.isoformat() if isinstance(value, datetime) else None

