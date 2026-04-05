# Jira Progress Report

- Project: `{{ report.project_key }}`
- Sprint: `{{ report.sprint }}`
- Window: `{{ report.window.start }}` to `{{ report.window.end }}`
- Generated: `{{ report.generated_at }}`

## Overall Snapshot

- Total issues: {{ report.overall.total_issues }}
- Completion: {{ report.overall.completion_pct }}%
- In progress: {{ report.overall.in_progress_issues }}
- Blockers: {{ report.overall.blocker_count }}
- Teams covered: {{ report.overall.team_count }}

### Status Distribution
{% for status, count in report.overall.status_distribution.items() %}
- {{ status }}: {{ count }}
{% endfor %}

### Workstreams
{% for workstream in report.workstreams %}
- {{ workstream.name }}: {{ workstream.total_issues }} issues, {{ workstream.completion_pct }}% complete, {{ workstream.blocker_count }} blockers
{% endfor %}

## Team Reports
{% for team in report.teams %}
### {{ team.name }}

{{ team.agent_summary }}

#### Current Progress
- Workstream: {{ team.workstream }}
- Total issues: {{ team.metrics.total_issues }}
- Done: {{ team.metrics.done_issues }}
- In progress: {{ team.metrics.in_progress_issues }}
- Completion: {{ team.metrics.completion_pct }}%
- Burndown snapshot: {{ team.metrics.burndown.done }} done / {{ team.metrics.burndown.open }} open

#### What They Worked On
{% if team.updated_issues %}
{% for issue in team.updated_issues %}
- `{{ issue.key }}` {{ issue.summary }} ({{ issue.status }}){% if issue.assignee %} — {{ issue.assignee }}{% endif %}
{% endfor %}
{% else %}
- No issues updated in this window.
{% endif %}

#### Blockers
{% if team.blockers %}
{% for issue in team.blockers %}
- `{{ issue.key }}` {{ issue.summary }}: {{ issue.reasons | join("; ") }}
{% endfor %}
{% else %}
- No active blockers detected.
{% endif %}

#### Planning Inputs
- Carryover items: {{ team.planning_inputs.carryover_count }}
- Velocity trend: {{ team.planning_inputs.velocity_trend }}
- Capacity signal: {{ team.planning_inputs.capacity_signal }}
{% endfor %}

