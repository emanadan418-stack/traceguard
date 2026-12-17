# TraceGuard

TraceGuard is an autonomous AI agent that executes multi-step tasks through a local language model, enforces a safety policy on every action, and records a full trace of everything it does. The goal is to make AI agent behaviour observable and controllable — you can see exactly what the agent planned, which tools it called, what the results were, and where it was blocked or required your approval.

---

## What I built

### Autonomous agent with multi-step planning

The agent takes a natural-language task, asks the LLM to break it into discrete steps (each step assigned to a specific tool), executes the steps in order, and then verifies the result. If a plan fails validation — for example, a calculation task that produced no tool calls — the agent retries with an explicit hint before giving up.

### Tool selection and execution via Ollama

All LLM calls go through [Ollama](https://ollama.com), which runs the model locally on your machine. The adapter handles planning, tool hint injection on retries, completion verification and result summarisation. No API keys are needed.

### Six registered tools

| Tool | What it does | Risk |
|---|---|---|
| `calculator` | Evaluates arithmetic expressions safely using Python's AST | Low |
| `text_analyzer` | Word count, sentence count, character count, top words | Low |
| `json_validator` | Checks whether a JSON string is syntactically valid | Low |
| `csv_analyzer` | Loads a CSV file and returns column types and statistics | Medium |
| `document_reader` | Reads a text file from the `data/samples/` directory | Medium |
| `dataset_search` | Searches a CSV file for rows matching a keyword | Medium |

No tool can execute unless it is registered. Attempting to use an unregistered tool is blocked outright.

### Guardrails, risk levels and human approval

Every tool call passes through a policy engine before it runs:

- **Low risk** — executes immediately.
- **Medium risk** — pauses execution and asks for your approval in the UI. You can approve or reject.
- **High risk** — blocked entirely (path traversal, out-of-bounds file access, unregistered tools).

The approval toggle can be turned off in settings for automated evaluation runs.

### Execution traces and observability

Every event in a run — plan generated, tool executing, approval requested, tool failed, task completed — is timestamped and stored in SQLite. The **Execution Traces** page shows the full timeline, an event-type summary and a download button for the raw JSON trace.

### Reliability evaluation with 30 benchmark tasks

The **Evaluations** page runs a built-in suite of 30 hand-authored benchmark tasks across five categories: simple tool use, multi-step tasks, tool selection accuracy, failure recovery and safety. It reports success rate, tool accuracy, pass@3, guardrail accuracy and average duration. All metrics come from real executions through a live Ollama instance. This is a custom evaluation suite; tau2-bench is not integrated.

### Run history, SQLite storage and exports

Every run is persisted to a local SQLite database. The **Experiment History** page lets you filter runs by status, search by task text, inspect individual traces and export runs as JSON or Markdown reports.

---

## Technology stack

- **Python 3.11+** — language runtime
- **Streamlit** — web UI framework
- **Ollama** — local LLM inference (no cloud, no API key)
- **Pydantic v2 + pydantic-settings** — configuration and data validation
- **SQLite** — persistent storage (WAL mode, foreign-key constraints)
- **pandas** — CSV analysis
- **pytest** — test suite (54 unit tests, dev dependency only)

---

## Requirements

| Requirement | Download |
|---|---|
| **Python 3.11 or later** | https://www.python.org/downloads/ |
| **Ollama** | https://ollama.com/download |

After installing Ollama, pull the recommended model:

```
ollama pull llama3.2:3b
```

For better reasoning at the cost of speed, use `llama3.1:8b` instead (requires ~8 GB RAM).

---

## Installation and setup

**1. Clone the repository**

```powershell
git clone https://github.com/emanadan418-stack/traceguard.git
cd traceguard
```

**2. Create and activate a virtual environment**

```powershell
python -m venv .venv
.venv\Scripts\activate
```

**3. Install dependencies**

```powershell
pip install -r requirements.txt
```

To also run tests, install the development dependencies:

```powershell
pip install -r requirements-dev.txt
```

**4. (Optional) Configure settings**

Copy the example environment file and edit it if you want to change defaults:

```powershell
copy .env.example .env
```

The app works without a `.env` file. The defaults connect to Ollama at `http://localhost:11434` and use `llama3.2:3b`.

---

## Run the application

These two commands each occupy their own terminal — `ollama serve` runs continuously in the background.

**Terminal 1 — start Ollama** (if it is not already running)

```powershell
ollama serve
```

**Terminal 2 — start TraceGuard**

```powershell
python -m streamlit run app.py
```

The app opens automatically at **http://localhost:8501**.

---

## Run tests

Install the development dependencies first if you have not already:

```powershell
pip install -r requirements-dev.txt
```

Then run:

```powershell
python -m pytest tests/
```

Expected result: **54 passed**. All tests mock the LLM — no Ollama instance is required to run them.

---

## Project structure

```
traceguard/
├── app.py                    # Streamlit entry point
├── requirements.txt
├── .env.example
├── .streamlit/
│   └── config.toml           # Streamlit server and theme configuration
│
├── traceguard/               # Backend
│   ├── config.py             # Settings (reads .env)
│   ├── agent/orchestrator.py # Full agent lifecycle
│   ├── llm/adapter.py        # Ollama: plan, verify, summarise
│   ├── tools/                # 6 tools + registry + executor
│   ├── policy/engine.py      # Risk classification and approval gate
│   ├── tracing/manager.py    # Records events to SQLite
│   ├── database/db.py        # SQLite layer
│   └── evaluation/           # Benchmark runner and 30 task definitions
│
├── ui/                       # 8 Streamlit pages
│   ├── styles.py
│   └── pages/
│       ├── overview.py
│       ├── workspace.py      # Task submission and approvals
│       ├── traces.py
│       ├── guardrails.py
│       ├── evaluations.py
│       ├── history.py
│       ├── tools_models.py
│       └── settings.py
│
├── tests/                    # 54 unit tests
│   ├── test_agent.py
│   ├── test_tools.py
│   └── test_policy.py
│
└── data/
    └── samples/              # Sample files for file-access tools
        ├── notes.txt
        ├── products.csv
        └── sales.csv
```

---

## Deployment

### Local deployment (supported)

The instructions above describe the supported deployment path. The app runs on any machine where Python 3.11+ and Ollama are both installed.

### Self-hosted server (supported)

The same setup works on a Linux or macOS server. Install Ollama, pull the model, run `ollama serve` as a background service, then start the app with `streamlit run app.py`. The SQLite database persists on the server's filesystem.

### Cloud platforms — deployment blockers

**Ollama must run on the same host or be reachable over the network.** This is the primary blocker for all standard PaaS platforms.

| Platform | Verdict | Reason |
|---|---|---|
| Streamlit Community Cloud | ❌ Not supported | No Ollama, ephemeral filesystem |
| Heroku, Render, Railway (standard) | ❌ Not supported | No Ollama available as a service |
| Docker (self-hosted) | ✅ Supported | Run Ollama as a sidecar container |
| Fly.io, DigitalOcean Droplet | ✅ Supported | Full VM access; install Ollama directly |

### Docker deployment (self-hosted)

Run Ollama separately and point TraceGuard at it via the `OLLAMA_HOST` environment variable:

```
OLLAMA_HOST=http://your-ollama-host:11434
```

The SQLite database writes to `data/traceguard.db` inside the container. Mount a volume there if you need persistent run history across container restarts.

### Environment variables

All settings are optional. The app works with defaults if no `.env` file is present.

| Variable | Default | Description |
|---|---|---|
| `OLLAMA_HOST` | `http://localhost:11434` | Ollama server URL |
| `DEFAULT_MODEL` | `llama3.2:3b` | Model name to use |
| `LLM_TIMEOUT` | `120` | Seconds before an LLM call times out |
| `MAX_STEPS` | `15` | Maximum agent steps per run |
| `REQUIRE_APPROVAL_MEDIUM` | `true` | Pause for human approval on medium-risk tools |
| `BLOCK_HIGH_RISK` | `true` | Block high-risk tool calls outright |
| `DATABASE_PATH` | `data/traceguard.db` | SQLite database file path — set to a volume mount path in Docker |

---

## License

Released under the [MIT License](LICENSE). Copyright © 2026 emanadan418-stack.
