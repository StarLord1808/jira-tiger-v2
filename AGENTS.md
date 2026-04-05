# CLAUDE.md — Jira Agentic Progress Reporter

## Project Overview

Build a **production-ready agentic AI pipeline** that extracts Jira ticket data, generates team-level progress summaries, and outputs structured reports as local files. Inspired by [Jira Tiger](https://github.com/hugozanini/jira-tiger) but adapted for **local LLM** inference and **file-based output**.

### What the system produces

For each team/workstream, a report containing:
- **What they worked on** — tickets moved, completed, in-progress
- **Current progress** — sprint burndown, completion %, status distribution
- **Blockers** — tickets flagged, stuck in review, unassigned, overdue
- **Q1 planning inputs** — carryover items, velocity trends, capacity signals

---

## Architecture

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────────┐     ┌──────────────┐
│  Jira REST   │────▶│  Data Extraction │────▶│  Data Processing│────▶│   Report     │
│  API         │     │  Agent           │     │  Agent          │     │   Generator  │
└─────────────┘     └──────────────────┘     └─────────────────┘     │   Agent      │
                                                                      └──────┬───────┘
                                                                             │
                                                                      ┌──────▼───────┐
                                                                      │  Local Files  │
                                                                      │  (.md / .json)│
                                                                      └──────────────┘
```

### Agent Roles

| Agent | Responsibility | Tools |
|-------|---------------|-------|
| **Extractor** | Pulls raw ticket data from Jira via REST API (fields: status, assignee, sprint, labels, priority, blockers, dates) | `jira_fetch_tool` |
| **Processor** | Groups by team/workstream, calculates metrics (velocity, completion rate, aging), identifies blockers | `data_processing_tool` |
| **Reporter** | Generates human-readable summaries per team, formats final output | `report_writer_tool` |

---

## Tech Stack

| Layer | Choice | Notes |
|-------|--------|-------|
| **Agent Framework** | CrewAI | Orchestrates multi-agent flow; supports local LLMs via Ollama/LiteLLM |
| **Local LLM** | Ollama (Llama 3.1 / Mistral / Qwen2.5) | No external API dependency. Use `ollama/llama3.1:8b` or larger for better reasoning |
| **Jira Integration** | `jira` Python library or raw REST API | Authenticate via API token + base URL |
| **Data Processing** | pandas | Aggregation, grouping, metric computation |
| **Output** | Markdown (.md) + JSON (.json) | Reports go to `./output/reports/` |
| **Config** | python-dotenv + YAML | Env vars for secrets, YAML for workstream/team mapping |

---

## Directory Structure

```
jira-progress-reporter/
├── CLAUDE.md                    # This file — project context
├── .env                         # Jira credentials, Ollama config (NEVER commit)
├── .env.example                 # Template for .env
├── config/
│   ├── teams.yaml               # Team/workstream definitions and Jira label mappings
│   └── report_template.md       # Jinja2 template for report output
├── src/
│   ├── __init__.py
│   ├── main.py                  # Entry point — runs the crew
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── extractor.py         # Data extraction agent definition
│   │   ├── processor.py         # Data processing agent definition
│   │   └── reporter.py          # Report generation agent definition
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── jira_fetch.py        # Jira API wrapper tool
│   │   ├── data_processing.py   # pandas-based aggregation tool
│   │   └── report_writer.py     # File writing + template rendering tool
│   └── crew.py                  # CrewAI crew assembly and kickoff
├── output/
│   └── reports/                 # Generated reports land here
├── tests/
│   ├── test_jira_fetch.py
│   ├── test_processing.py
│   └── test_report.py
├── pyproject.toml               # Project dependencies
└── README.md
```

---

## Environment Variables

```bash
# .env
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_EMAIL=your-email@company.com
JIRA_API_TOKEN=your-jira-api-token
JIRA_PROJECT_KEY=PROJ           # e.g., GDASSBI, EMEA, etc.

# Ollama (local LLM)
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=llama3.1:8b        # or mistral, qwen2.5-coder, etc.
```

---

## Key Implementation Notes

### 1. CrewAI + Local LLM Setup
```python
from crewai import LLM

llm = LLM(
    model="ollama/llama3.1:8b",
    base_url="http://localhost:11434"
)
```
CrewAI uses LiteLLM under the hood — prefix model name with `ollama/` for local inference.

### 2. Jira Data Extraction — Fields to Pull
At minimum, extract these per ticket:
- `key` (ticket ID)
- `summary`
- `status` (To Do / In Progress / In Review / Done)
- `assignee`
- `priority`
- `labels` (used for team/workstream mapping)
- `sprint` (current sprint name + state)
- `created`, `updated`, `resolutiondate`
- `flagged` (blocker flag)
- Custom fields as needed (story points, epic link, etc.)

### 3. Team/Workstream Mapping
Define in `config/teams.yaml`:
```yaml
teams:
  - name: "Data Platform"
    jira_labels: ["data-platform", "dp-infra"]
    members: ["alice", "bob"]
  - name: "Analytics"
    jira_labels: ["analytics", "reporting"]
    members: ["charlie", "dana"]
```
The Processor agent uses this to group tickets by team.

### 4. Blocker Detection Logic
A ticket is a **blocker** if ANY of:
- Status unchanged for > N days (configurable, default 5)
- Flagged in Jira
- Priority = "Blocker" or "Critical" and status != "Done"
- Assigned but no updates in current sprint
- Unassigned and in "In Progress"

### 5. Report Output Format
Each run produces:
- `output/reports/{date}_summary.md` — human-readable team summaries
- `output/reports/{date}_raw.json` — structured data for downstream use

---

## Confidence Labeling Protocol

When working on this project in Claude Code, label suggestions with confidence:

| Tag | Meaning |
|-----|---------|
| `[VERIFIED]` | Confirmed from Jira API docs, CrewAI docs, or tested code |
| `[HIGH_CONFIDENCE]` | Standard pattern, very likely correct |
| `[BEST_GUESS]` | Reasonable inference, needs validation |
| `[NEEDS_CHECK]` | Unsure — verify before using in production |

---

## Development Phases

### Phase 1: Foundation (Current)
- [ ] Project scaffolding (this structure)
- [ ] Jira API connection + basic data pull
- [ ] Verify Ollama + CrewAI integration works locally
- [ ] Simple single-team report generation

### Phase 2: Multi-Team + Metrics
- [ ] Team/workstream grouping from YAML config
- [ ] Blocker detection logic
- [ ] Sprint velocity + completion % calculations
- [ ] Parameterized report template (Jinja2)

### Phase 3: Production Hardening
- [ ] Error handling (Jira API rate limits, LLM failures, empty sprints)
- [ ] Retry logic with exponential backoff
- [ ] Logging (structured, file-based)
- [ ] Unit + integration tests
- [ ] CLI interface (`python -m src.main --project PROJ --sprint current`)

### Phase 4: Extensions (Future)
- [ ] Slack/Email notification integration
- [ ] Historical trend analysis (cross-sprint comparisons)
- [ ] Confluence/Wiki publishing
- [ ] Scheduled runs via cron or Airflow

---

## Rules for Claude Code Sessions

1. **Always read this file first** before making changes
2. **Never hardcode Jira credentials** — always use env vars
3. **Test tools independently** before wiring into the crew
4. **Prefer explicit over clever** — this is production code, readability > brevity
5. **Use type hints** throughout — this is Python 3.10+
6. **Keep agent prompts in separate strings/files** — don't inline long prompts in agent definitions
7. If a Jira field doesn't exist in the target board, **fail gracefully with a warning**, don't crash

---

## References

- [Jira Tiger (inspiration repo)](https://github.com/hugozanini/jira-tiger)
- [CrewAI Docs](https://docs.crewai.com/)
- [CrewAI + Ollama setup](https://docs.crewai.com/concepts/llms#ollama-local-llms)
- [Jira REST API v3](https://developer.atlassian.com/cloud/jira/platform/rest/v3/)
- [Ollama model library](https://ollama.com/library)