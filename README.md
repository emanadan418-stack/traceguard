# TraceGuard

**Autonomous AI agent with built-in guardrails, full execution tracing, and human approval controls.**

TraceGuard runs tasks using a local LLM (via Ollama), breaks them into tool-based steps, enforces a safety policy on every action, records every decision in a trace log, and lets you approve or reject medium-risk operations before they execute.

---

## What it does

1. **Submits a natural-language task** to the agent (e.g. "Calculate 15% of 2500").
2. **Plans the task** into discrete steps, each assigned to a registered tool.
3. **Validates every tool call** against a policy engine before execution.
4. **Pauses for human approval** when a medium-risk tool (file access, CSV analysis) is requested.
5. **Executes the tool**, records the result, and moves to the next step.
6. **Verifies completion** using the LLM and assigns a confidence score.
7. **Stores the full trace** — every event, timing, approval decision — in SQLite.

---

## Main features

| Feature | Description |
|---|---|
| Agent Workspace | Submit tasks, watch execution, approve/reject actions |
| Execution Traces | Full timestamped event timeline for every run |
| Guardrails & Approvals | Review pending approvals and tool risk policies |
| Evaluations | Run a 30-task benchmark suite with real metrics |
| Experiment History | Browse, filter, inspect and export past runs |
| Tools & Models | View registered tools, test them manually, manage Ollama models |
| Settings | Configure agent limits, policy rules, and clear history |

**Tool registry (6 tools):**
- `calculator` — safe arithmetic (low risk)
- `text_analyzer` — word/sentence/character count (low risk)
- `json_validator` — JSON syntax check (low risk)
- `csv_analyzer` — CSV statistics (medium risk — requires approval)
- `document_reader` — read text files from `data/samples/` (medium risk — requires approval)
- `dataset_search` — search CSV rows by keyword (medium risk — requires approval)

---

## How it works

```
User Task
   │
   ▼
LLM Planner (Ollama)          ← generates a JSON step plan
   │
   ▼ for each step:
Pre-validation                ← checks tool exists and args are valid
   │
Policy Engine                 ← classifies risk (low / medium / high)
   │                               low  → auto-execute
   │                               medium → pause for human approval
   │                               high → blocked
   ▼
Tool Executor                 ← runs the tool in an isolated thread
   │
Trace Manager                 ← saves the event to SQLite
   │
   ▼ (after all steps)
Completion Verifier (LLM)     ← confirms results and assigns confidence
   │
   ▼
Result + Trace stored in DB
```

---

## Technology stack

| Component | Technology |
|---|---|
| UI | [Streamlit](https://streamlit.io) 1.35+ |
| LLM | [Ollama](https://ollama.com) (local inference) |
| Data validation | [Pydantic](https://docs.pydantic.dev) v2 |
| Database | SQLite (WAL mode, FK constraints) |
| Testing | [pytest](https://docs.pytest.org) |
| Language | Python 3.11+ |

---

## Requirements and prerequisites

### System requirements

- **OS:** Windows 10/11, macOS 12+, or Linux
- **RAM:** 8 GB minimum; 16 GB recommended for `llama3.2:3b`
- **Python:** 3.11 or later (3.14 tested)
- **Disk:** ~2 GB for the `llama3.2:3b` model

### Required external software

| Software | Purpose | Download |
|---|---|---|
| **Python 3.11+** | Runtime | https://www.python.org/downloads/ |
| **Ollama** | Runs the LLM locally | https://ollama.com/download |

---

## Everything that needs to be downloaded

### 1. Python 3.11 or later

Download from: **https://www.python.org/downloads/**

> Windows users: tick **"Add Python to PATH"** during installation.

Verify:
```bash
python --version
```

### 2. Ollama

Download from: **https://ollama.com/download**

After installing, verify Ollama is running:
```bash
ollama --version
```

### 3. The LLM model

Pull the recommended model (fastest on CPU):
```bash
ollama pull llama3.2:3b
```

For better reasoning quality (requires ~8 GB RAM):
```bash
ollama pull llama3.1:8b
```

---

## Step-by-step installation

```bash
# 1. Clone or download the repository
git clone https://github.com/YOUR_USERNAME/traceguard.git
cd traceguard

# 2. Create a virtual environment
python -m venv .venv

# 3. Activate it
# Windows:
.venv\Scripts\activate
# macOS / Linux:
source .venv/bin/activate

# 4. Install dependencies
pip install -r requirements.txt
```

---

## Environment configuration

Copy `.env.example` to `.env` and edit as needed:

```bash
cp .env.example .env   # macOS / Linux
copy .env.example .env  # Windows
```

`.env` options:

```env
# Ollama
OLLAMA_HOST=http://localhost:11434
DEFAULT_MODEL=llama3.2:3b
LLM_TIMEOUT=120

# Agent
MAX_STEPS=15
MAX_RETRIES=3
STEP_TIMEOUT=60

# Policy
REQUIRE_APPROVAL_MEDIUM=true
BLOCK_HIGH_RISK=true
```

All settings have working defaults — the `.env` file is optional.

---

## Launch the application

**Step 1: Start Ollama** (if not already running)
```bash
ollama serve
```

**Step 2: Start TraceGuard**
```bash
streamlit run app.py
```

The app opens at **http://localhost:8501** in your browser.

---

## How to use the main features

### Submit a task

1. Click **Agent Workspace** in the sidebar.
2. Type a task in the text area (or click an example task).
3. Click **▶ Run Agent**.
4. If the task needs file access, an approval panel appears — click **✅ Approve** or **❌ Reject**.
5. When the run finishes, click **🔍 View Full Trace** to inspect every step.

### Browse traces

Click **Execution Traces** in the sidebar. Select any past run from the dropdown to see its full timestamped event log and download it as JSON.

### Run the benchmark

Click **Evaluations** in the sidebar. Select a model and category filter, then click **▶ Run Benchmark Tasks**. Results appear in a table with per-category breakdowns.

### Test a tool directly

Click **Tools & Models → 🔧 Tool Registry**, expand any tool, enter JSON arguments, and click **▶ Test**.

---

## How to run tests

```bash
# Run all unit tests
python -m pytest tests/

# Verbose output
python -m pytest tests/ -v

# Single file
python -m pytest tests/test_tools.py -v
```

Expected output: **54 tests passed**.

The integration tests (which require a live Ollama connection) are in the `scratchpad` directory and are not part of the standard test suite.

---

## Common errors and solutions

| Error | Cause | Fix |
|---|---|---|
| `ConnectionRefusedError` or `Ollama is offline` | Ollama is not running | Run `ollama serve` in a terminal |
| `model not found` | Model not pulled | Run `ollama pull llama3.2:3b` |
| `ModuleNotFoundError: streamlit` | Dependencies not installed | Activate venv and run `pip install -r requirements.txt` |
| `sqlite3.OperationalError` on startup | DB permission issue | Delete `data/traceguard.db` and restart |
| Task stuck at "Agent is working…" | LLM timeout | Increase `LLM_TIMEOUT` in `.env`, or use a smaller model |
| Approval panel appears but buttons do nothing | Old browser tab | Refresh the page and re-approve |

---

## Project folder structure

```
traceguard/
├── app.py                      # Streamlit entry point
├── requirements.txt            # Python dependencies
├── .env.example                # Environment variable template
├── .gitignore
├── README.md
│
├── traceguard/                 # Core backend
│   ├── config.py               # Settings (Pydantic, reads .env)
│   ├── agent/
│   │   └── orchestrator.py     # Agent run lifecycle
│   ├── llm/
│   │   └── adapter.py          # Ollama adapter (planning, verify, summarize)
│   ├── tools/
│   │   ├── base.py             # ToolResult, RiskLevel types
│   │   ├── registry.py         # Tool registry singleton
│   │   ├── executor.py         # Validates args, runs tools, handles timeouts
│   │   ├── calculator.py
│   │   ├── text_analyzer.py
│   │   ├── json_validator.py
│   │   ├── csv_analyzer.py
│   │   ├── document_reader.py
│   │   └── dataset_search.py
│   ├── policy/
│   │   └── engine.py           # Risk classification, approval gate
│   ├── tracing/
│   │   └── manager.py          # Records events to SQLite
│   ├── database/
│   │   └── db.py               # SQLite layer (runs, traces, approvals, evals)
│   └── evaluation/
│       ├── engine.py           # Benchmark runner
│       └── tasks.py            # 30 benchmark task definitions
│
├── ui/                         # Streamlit pages
│   ├── styles.py               # Global CSS + badge helpers
│   └── pages/
│       ├── overview.py         # Dashboard
│       ├── workspace.py        # Task submission + approval
│       ├── traces.py           # Execution timeline
│       ├── guardrails.py       # Approvals + policy rules
│       ├── evaluations.py      # Benchmark runner
│       ├── history.py          # Past runs browser
│       ├── tools_models.py     # Tool registry + Ollama models
│       └── settings.py         # Agent + policy configuration
│
├── tests/                      # Unit tests (54 tests)
│   ├── test_agent.py
│   ├── test_tools.py
│   └── test_policy.py
│
└── data/                       # Runtime data (not committed to git)
    ├── traceguard.db           # SQLite database (created on first run)
    └── samples/                # Sample files for tools
        ├── notes.txt
        ├── products.csv
        └── sales.csv
```

---

## Limitations and features not yet implemented

- **LLM planning quality** depends on the model. `llama3.2:3b` is fast but sometimes needs a retry to select the right tool for complex tasks. `llama3.1:8b` plans more reliably at the cost of speed.
- **No streaming output.** The agent runs synchronously; the UI shows a spinner while the LLM plans and executes.
- **Single-user, single-process.** There is no authentication or multi-user session management. All users share one SQLite database.
- **File access is restricted** to `data/samples/`. Writing files is not supported.
- **No plugin system.** Adding a new tool requires writing a Python class and registering it in `tools/registry.py`.
- **Evaluation benchmark** runs all tasks sequentially; a full run with `llama3.2:3b` takes 15–30 minutes.
- **No persistent model selection.** The selected model resets to the default on page reload unless saved via **Tools & Models → Set as default**.

---

## License

No license file is included. You must choose one before making this repository public.

Common choices:
- **MIT** — permissive, minimal restrictions
- **Apache 2.0** — permissive, includes patent protection
- **AGPL-3.0** — copyleft, requires sharing modifications

Add a `LICENSE` file at the repository root. GitHub provides a license picker at **Settings → Add a license**.
