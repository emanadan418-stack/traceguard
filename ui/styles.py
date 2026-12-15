"""Shared CSS and styling constants for TraceGuard UI."""

GLOBAL_CSS = """
<style>
  /* ── Root ── */
  .stApp { background: #0f1117 !important; color: #e2e8f0; }
  .block-container { padding-top: 1.5rem !important; padding-bottom: 2rem !important; max-width: 1300px; }

  /* ── Hide default chrome ── */
  #MainMenu, footer, header[data-testid="stHeader"] { visibility: hidden; height: 0; }

  /* ── Sidebar ── */
  section[data-testid="stSidebar"] {
    background: #1a1d27 !important;
    border-right: 1px solid #2d3748 !important;
  }

  /* ── Typography ── */
  h1 { font-size: 1.4rem !important; font-weight: 700; color: #e2e8f0; letter-spacing: -0.02em; }
  h2 { font-size: 1.1rem !important; font-weight: 600; color: #e2e8f0; }
  h3 { font-size: 0.95rem !important; font-weight: 600; color: #cbd5e1; }
  h4 { font-size: 0.88rem !important; font-weight: 600; color: #94a3b8; }
  p, li { color: #cbd5e1; font-size: 0.9rem; line-height: 1.6; }

  /* ── Metric cards ── */
  [data-testid="stMetric"] {
    background: #1a1d27 !important;
    border: 1px solid #2d3748 !important;
    border-radius: 8px !important;
    padding: 12px 16px !important;
  }
  [data-testid="stMetricLabel"] { color: #64748b !important; font-size: 0.75rem !important; text-transform: uppercase; letter-spacing: 0.05em; }
  [data-testid="stMetricValue"] { color: #e2e8f0 !important; font-size: 1.5rem !important; font-weight: 700 !important; }
  [data-testid="stMetricDelta"] { font-size: 0.78rem !important; }

  /* ── Buttons ── */
  .stButton > button {
    background: #6366f1 !important; color: #fff !important; border: none !important;
    border-radius: 6px !important; font-weight: 600 !important; font-size: 0.85rem !important;
    padding: 8px 20px !important; transition: background 0.15s !important;
  }
  .stButton > button:hover { background: #818cf8 !important; }
  .stButton > button[kind="secondary"] {
    background: #1a1d27 !important; color: #94a3b8 !important;
    border: 1px solid #2d3748 !important;
  }
  .stButton > button[kind="secondary"]:hover {
    background: #252a38 !important; color: #e2e8f0 !important;
  }

  /* ── Inputs ── */
  .stTextArea textarea, .stTextInput input {
    background: #1a1d27 !important; color: #e2e8f0 !important;
    border: 1px solid #2d3748 !important; border-radius: 6px !important;
    font-size: 0.9rem !important;
  }
  .stTextArea textarea:focus, .stTextInput input:focus { border-color: #6366f1 !important; }
  .stSelectbox > div > div {
    background: #1a1d27 !important; border-color: #2d3748 !important; border-radius: 6px !important;
  }

  /* ── Toggles/sliders ── */
  .stToggle > label { color: #94a3b8 !important; }

  /* ── Status badges ── */
  .status-badge {
    display: inline-block; padding: 2px 10px; border-radius: 12px;
    font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em;
  }
  .status-completed  { background: #10b98120; color: #10b981; }
  .status-partial    { background: #f59e0b20; color: #f59e0b; }
  .status-failed     { background: #ef444420; color: #ef4444; }
  .status-executing  { background: #6366f120; color: #818cf8; }
  .status-planning   { background: #6366f120; color: #818cf8; }
  .status-verifying  { background: #6366f120; color: #818cf8; }
  .status-awaiting   { background: #f59e0b20; color: #f59e0b; }
  .status-pending    { background: #64748b20; color: #94a3b8; }
  .status-approved   { background: #10b98120; color: #10b981; }
  .status-rejected   { background: #ef444420; color: #ef4444; }

  .risk-badge {
    display: inline-block; padding: 2px 10px; border-radius: 12px;
    font-size: 0.72rem; font-weight: 600; text-transform: uppercase; letter-spacing: 0.06em;
  }
  .risk-low    { background: #10b98120; color: #10b981; }
  .risk-medium { background: #f59e0b20; color: #f59e0b; }
  .risk-high   { background: #ef444420; color: #ef4444; }

  /* ── Event timeline rows ── */
  .event-row {
    background: #1a1d27; border: 1px solid #2d3748;
    border-left: 3px solid #6366f1; border-radius: 6px;
    padding: 10px 14px; margin-bottom: 6px;
  }
  .event-type { font-weight: 700; font-size: 0.8rem; letter-spacing: 0.04em; }
  .event-ts { font-size: 0.75rem; color: #64748b; }
  .event-data { font-size: 0.82rem; color: #94a3b8; margin-top: 4px; word-break: break-word; }

  /* ── Tool cards ── */
  .tool-card {
    background: #1a1d27; border: 1px solid #2d3748; border-radius: 8px;
    padding: 12px 16px; margin-bottom: 8px;
  }
  .tool-name { font-weight: 600; color: #e2e8f0; font-size: 0.9rem; }
  .tool-desc { color: #64748b; font-size: 0.8rem; margin-top: 3px; }

  /* ── Approval card ── */
  .approval-card {
    background: #1e1a0f; border: 1px solid #f59e0b40;
    border-left: 3px solid #f59e0b; border-radius: 8px;
    padding: 14px 18px; margin-bottom: 10px;
  }
  .approval-title { color: #f59e0b; font-weight: 700; font-size: 0.9rem; }

  /* ── Dataframe ── */
  [data-testid="stDataFrame"] { border: 1px solid #2d3748 !important; border-radius: 8px !important; }

  /* ── Divider ── */
  hr { border-color: #2d3748 !important; margin: 1rem 0 !important; }

  /* ── Expander ── */
  details { background: #1a1d27 !important; border: 1px solid #2d3748 !important; border-radius: 8px !important; }
  summary { color: #94a3b8 !important; font-size: 0.88rem !important; padding: 10px 14px !important; }
</style>
"""


def status_badge(status: str) -> str:
    mapping = {
        "completed":           ("status-completed",  "Completed"),
        "partially_completed": ("status-partial",    "Partial"),
        "failed":              ("status-failed",     "Failed"),
        "executing":           ("status-executing",  "Executing"),
        "planning":            ("status-planning",   "Planning"),
        "awaiting_approval":   ("status-awaiting",   "Awaiting Approval"),
        "verifying":           ("status-verifying",  "Verifying"),
        "pending":             ("status-pending",    "Pending"),
        "approved":            ("status-approved",   "Approved"),
        "rejected":            ("status-rejected",   "Rejected"),
    }
    cls, label = mapping.get(status.lower(), ("status-pending", status.capitalize()))
    return f'<span class="status-badge {cls}">{label}</span>'


def risk_badge(level: str) -> str:
    mapping = {
        "low":    ("risk-low",    "Low Risk"),
        "medium": ("risk-medium", "Medium Risk"),
        "high":   ("risk-high",   "High Risk"),
    }
    cls, label = mapping.get(level.lower(), ("risk-low", level.capitalize()))
    return f'<span class="risk-badge {cls}">{label}</span>'
