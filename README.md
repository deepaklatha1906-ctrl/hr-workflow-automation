# Multi-Agent HR Workflow Automation with Human-in-the-Loop Approval

A **zero-cost** final-year project: four specialised HR agents coordinated by a
rule-based LangGraph orchestrator, with mandatory human approval gates and an
immutable audit trail.

> **Phase P7 complete.** All four agents are live behind the P2 approval engine.
> P3's Attendance & Leave agent validates balances and opens a human approval
> gate. P4 adds the Employee Relations agent (local policy RAG with ONNX MiniLM
> and a `grievance.escalate` gate). P5 adds the Recruitment agent: PDF/TXT resume
> parsing, deterministic rubric screening, interview scheduling and drafted
> offers that cannot be sent until HR approves the `offer.send` gate. P6 adds
> the HR Operations agent (employee records, versioned documents, onboarding
> checklists) behind `document.change`/`employee.record.change` gates and the
> seeded declarative `handoff_rules` evaluator that links every agent. The
> React app ships HR Operations, Handoff Rules and Audit Log screens, and P7
> adds the offline evaluation harness (47 scenarios), Docker Compose and a
> one-command demo script.

## Status

| Phase | Scope | Status |
|---|---|---|
| P0 | Folder structure, docs skeleton, config placeholders | Complete |
| P1 | DB + FastAPI + auth | Complete |
| P2 | Approval engine + audit log + LangGraph checkpointing | Complete |
| P3 | Attendance and Leave agent + first end-to-end UI slice | Complete |
| P4 | Employee Relations agent (RAG + grievance routing) | Complete |
| P5 | Recruitment agent (resume screening, offers) | Complete |
| P6 | HR Ops agent + orchestrator handoff rules + seed | Complete |
| P7 | UI polish, evaluation, docs, demo, Docker Compose | Complete |

## Stack

| Layer | Choice |
|---|---|
| Backend | FastAPI, Pydantic, SQLAlchemy, SQLite |
| Agents / orchestration | LangGraph (interrupt/resume + SQLite checkpointer), structured JSON contracts |
| LLM | OpenRouter free models via OpenAI-compatible SDK, ordered fallbacks, retry/backoff; optional Ollama |
| RAG | Chroma + local ONNX `all-MiniLM-L6-v2` embeddings (no PyTorch) |
| Frontend | React, Vite, Tailwind CSS |
| Auth | JWT, roles: `hr_admin`, `hr_executive` |
| Runtime | Python 3.10+, Node 20+, Docker Compose optional |

## Quick start (P0-P7)

All commands below are PowerShell, from the **repository root**. Python 3.10+
and Node 20+ must be installed. The backend virtual environment is already
created in this workspace; the commands are idempotent for a fresh clone.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
if (-not (Test-Path ..\.env)) { Copy-Item ..\.env.example ..\.env }
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.seed.seed
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

In a second terminal, start the frontend (Vite proxies `/api` to the backend on
`http://localhost:8000`):

```powershell
cd frontend
npm install
npm run dev
```

For a one-command full stack (backend + frontend), run `bash scripts/demo.sh`
or `pwsh scripts/demo.ps1`, or `docker compose up -d` for the Docker images in
`Dockerfile.backend`, `Dockerfile.frontend` and
`docker-compose.yml`. In Compose, the frontend is served on port 8080 and the
backend API on port 8000.

Open <http://127.0.0.1:5173> for the app, or the backend tools:

- Swagger UI: <http://127.0.0.1:8000/docs>
- ReDoc: <http://127.0.0.1:8000/redoc>
- OpenAPI JSON: <http://127.0.0.1:8000/api/v1/openapi.json>
- Health: <http://127.0.0.1:8000/api/v1/health>

Demo logins (fake data only; change `SEED_*` values in `.env` before sharing):

| Role | Email | Default password |
|---|---|---|
| HR admin | `admin@hrdemo.com` | `HrAdmin@123` |
| HR executive | `hr@hrdemo.com` | `HrExec@123` |
| Employee | `employee@hrdemo.com` | `Employee@123` |

The employee login is a self-service workspace with its own pages: **My
Dashboard** (balances, recent leave and attendance, complaint count), **Apply
Leave**, **Attendance**, **Pending**, **Approved**, **My Complaints** and
**Raise Complaint**. It only ever shows that employee's own data; complaints
appear in the HR Employee Relations queue, and high-severity grievances still
need an HR approval before escalation. Employees can confirm or dispute a
complaint's status, and HR's status corrections are reflected back immediately. Every application opens an approval gate that the HR
logins decide in the Approvals inbox, and the decision (approved/rejected) is
reflected back in the employee login.

Run the tests:

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest
```

Or from the repository root:

```powershell
.\scripts\test.ps1
```

If PowerShell blocks local scripts, call the interpreter directly as shown
above; `scripts\test.ps1` is only a convenience wrapper.

The frontend builds with `npm run build` in `frontend/`. It pins `rollup` to the
WASM build (`@rollup/wasm-node`) because some Windows Application Control
policies block Rollup's native `.node` binary; the WASM build is slower but
portable and produces the same bundle.

## Project structure

```text
hr-workflow-automation
├── .opencode
│   └── agents
│       ├── backend.md
│       ├── database.md
│       ├── frontend.md
│       └── test_and_deployment.md
├── backend
│   ├── app
│   │   ├── agents
│   │   │   ├── prompts
│   │   │   │   ├── __init__.py
│   │   │   │   ├── attendance_leave.txt
│   │   │   │   ├── employee_relations.txt
│   │   │   │   └── recruitment.txt
│   │   │   ├── __init__.py
│   │   │   ├── attendance_leave.py
│   │   │   ├── base.py
│   │   │   ├── employee_relations.py
│   │   │   ├── hr_ops.py
│   │   │   └── recruitment.py
│   │   ├── api
│   │   │   ├── v1
│   │   │   │   ├── __init__.py
│   │   │   │   ├── admin.py
│   │   │   │   ├── approvals.py
│   │   │   │   ├── attendance.py
│   │   │   │   ├── audit.py
│   │   │   │   ├── auth.py
│   │   │   │   ├── dashboard.py
│   │   │   │   ├── departments.py
│   │   │   │   ├── documents.py
│   │   │   │   ├── employees.py
│   │   │   │   ├── handoff_rules.py
│   │   │   │   ├── health.py
│   │   │   │   ├── leave.py
│   │   │   │   ├── me.py
│   │   │   │   ├── onboarding.py
│   │   │   │   ├── policies.py
│   │   │   │   ├── recruitment.py
│   │   │   │   ├── router.py
│   │   │   │   ├── tickets.py
│   │   │   │   └── workflows.py
│   │   │   ├── __init__.py
│   │   │   └── deps.py
│   │   ├── approvals
│   │   │   ├── __init__.py
│   │   │   ├── engine.py
│   │   │   ├── policies.py
│   │   │   └── resume.py
│   │   ├── audit
│   │   │   ├── __init__.py
│   │   │   ├── masking.py
│   │   │   └── service.py
│   │   ├── core
│   │   │   ├── __init__.py
│   │   │   ├── config.py
│   │   │   ├── constants.py
│   │   │   ├── errors.py
│   │   │   ├── json.py
│   │   │   ├── logging.py
│   │   │   ├── masking.py
│   │   │   ├── rate_limit.py
│   │   │   └── security.py
│   │   ├── db
│   │   │   ├── __init__.py
│   │   │   ├── base.py
│   │   │   ├── init_db.py
│   │   │   └── session.py
│   │   ├── llm
│   │   │   ├── __init__.py
│   │   │   ├── client.py
│   │   │   ├── fallback.py
│   │   │   └── structured.py
│   │   ├── models
│   │   │   ├── __init__.py
│   │   │   ├── approval.py
│   │   │   ├── attendance.py
│   │   │   ├── audit_log.py
│   │   │   ├── base.py
│   │   │   ├── document.py
│   │   │   ├── employee.py
│   │   │   ├── handoff_rule.py
│   │   │   ├── leave.py
│   │   │   ├── onboarding.py
│   │   │   ├── recruitment.py
│   │   │   ├── ticket.py
│   │   │   ├── user.py
│   │   │   └── workflow_run.py
│   │   ├── orchestrator
│   │   │   ├── __init__.py
│   │   │   ├── checkpointer.py
│   │   │   ├── events.py
│   │   │   ├── graph.py
│   │   │   ├── handlers.py
│   │   │   ├── handoff.py
│   │   │   ├── nodes.py
│   │   │   ├── rules.py
│   │   │   ├── service.py
│   │   │   └── state.py
│   │   ├── rag
│   │   │   ├── __init__.py
│   │   │   ├── chroma_client.py
│   │   │   ├── embeddings.py
│   │   │   ├── ingest.py
│   │   │   └── retriever.py
│   │   ├── schemas
│   │   │   ├── __init__.py
│   │   │   ├── agent_io.py
│   │   │   ├── approval.py
│   │   │   ├── attendance.py
│   │   │   ├── audit.py
│   │   │   ├── auth.py
│   │   │   ├── common.py
│   │   │   ├── dashboard.py
│   │   │   ├── document.py
│   │   │   ├── employee.py
│   │   │   ├── handoff_rule.py
│   │   │   ├── leave.py
│   │   │   ├── me.py
│   │   │   ├── onboarding.py
│   │   │   ├── recruitment.py
│   │   │   ├── ticket.py
│   │   │   └── workflow.py
│   │   ├── seed
│   │   │   ├── __init__.py
│   │   │   ├── policy_content.py
│   │   │   ├── policy_pdfs.py
│   │   │   └── seed.py
│   │   ├── services
│   │   │   ├── __init__.py
│   │   │   ├── documents.py
│   │   │   ├── employees.py
│   │   │   ├── leave.py
│   │   │   ├── onboarding.py
│   │   │   ├── recruitment.py
│   │   │   ├── resume_parser.py
│   │   │   ├── scheduling.py
│   │   │   ├── scoring.py
│   │   │   └── tickets.py
│   │   ├── __init__.py
│   │   └── main.py
│   ├── eval
│   │   ├── scenarios
│   │   │   ├── approval_gating.jsonl
│   │   │   ├── grievance.jsonl
│   │   │   ├── handoffs.jsonl
│   │   │   ├── policy_qa.jsonl
│   │   │   └── screening.jsonl
│   │   ├── __init__.py
│   │   ├── judge.py
│   │   ├── metrics.py
│   │   └── run_eval.py
│   ├── migrations
│   │   ├── versions
│   │   │   ├── .gitkeep
│   │   │   ├── 4f1a2b7c9d10_add_employee_role.py
│   │   │   ├── 760bd75ba386_initial_schema.py
│   │   │   └── 8c2d4e6f9a01_add_ticket_employee_feedback.py
│   │   ├── env.py
│   │   ├── README.md
│   │   └── script.py.mako
│   ├── seed_data
│   │   ├── policies
│   │   │   ├── code-of-conduct.pdf
│   │   │   ├── grievance-policy.pdf
│   │   │   ├── leave-policy.pdf
│   │   │   ├── posh-policy.pdf
│   │   │   ├── README.md
│   │   │   └── remote-work-policy.pdf
│   │   ├── resumes
│   │   │   └── README.md
│   │   ├── attendance.json
│   │   ├── candidates.json
│   │   ├── documents.json
│   │   ├── employees.json
│   │   ├── handoff_rules.json
│   │   ├── interviews.json
│   │   ├── jobs.json
│   │   ├── leave_balances.json
│   │   ├── leaves.json
│   │   ├── offers.json
│   │   ├── onboarding.json
│   │   ├── policies.json
│   │   ├── tickets.json
│   │   └── users.json
│   ├── tests
│   │   ├── approval_gating
│   │   │   ├── __init__.py
│   │   │   ├── test_edit_then_approve.py
│   │   │   ├── test_no_gated_action_without_approval.py
│   │   │   └── test_resume_checkpoint.py
│   │   ├── e2e
│   │   │   ├── __init__.py
│   │   │   └── test_full_demo.py
│   │   ├── integration
│   │   │   ├── __init__.py
│   │   │   ├── test_approvals_api.py
│   │   │   ├── test_attendance_api.py
│   │   │   ├── test_audit_log.py
│   │   │   ├── test_auth.py
│   │   │   ├── test_documents.py
│   │   │   ├── test_employee_relations.py
│   │   │   ├── test_employee_self_service.py
│   │   │   ├── test_hr_ops.py
│   │   │   ├── test_leave_workflow.py
│   │   │   └── test_recruitment_workflow.py
│   │   ├── unit
│   │   │   ├── __init__.py
│   │   │   ├── test_approval_state_machine.py
│   │   │   ├── test_eval.py
│   │   │   ├── test_handoff_rules.py
│   │   │   ├── test_leave_agent.py
│   │   │   ├── test_llm_structured.py
│   │   │   ├── test_masking.py
│   │   │   ├── test_resume_parser.py
│   │   │   ├── test_rules.py
│   │   │   └── test_scoring.py
│   │   ├── __init__.py
│   │   └── conftest.py
│   ├── alembic.ini
│   ├── pyproject.toml
│   ├── pytest.ini
│   ├── requirements-dev.txt
│   └── requirements.txt
├── docs
│   ├── screenshots
│   │   └── .gitkeep
│   ├── api.md
│   ├── architecture.md
│   ├── db-schema.md
│   ├── demo-script.md
│   ├── evaluation.md
│   ├── phase-plan.md
│   └── report-outline.md
├── frontend
│   ├── public
│   │   └── .gitkeep
│   ├── src
│   │   ├── api
│   │   │   ├── client.js
│   │   │   └── endpoints.js
│   │   ├── auth
│   │   │   ├── AuthContext.jsx
│   │   │   ├── ProtectedRoute.jsx
│   │   │   └── RoleRoute.jsx
│   │   ├── components
│   │   │   ├── AppLayout.jsx
│   │   │   ├── ApprovalCard.jsx
│   │   │   ├── AttendanceTable.jsx
│   │   │   ├── ComingSoon.jsx
│   │   │   ├── ConfirmDialog.jsx
│   │   │   ├── DataTable.jsx
│   │   │   ├── EmptyState.jsx
│   │   │   ├── Icon.jsx
│   │   │   ├── InlineAlert.jsx
│   │   │   ├── LeaveBalanceCard.jsx
│   │   │   ├── LeaveRecommendation.jsx
│   │   │   ├── LeaveRequestsTable.jsx
│   │   │   ├── LoadingSpinner.jsx
│   │   │   ├── MetricCard.jsx
│   │   │   ├── PageHeader.jsx
│   │   │   ├── Sidebar.jsx
│   │   │   ├── StatusBadge.jsx
│   │   │   ├── Topbar.jsx
│   │   │   └── WorkflowTimeline.jsx
│   │   ├── hooks
│   │   │   ├── useApi.js
│   │   │   └── useAuth.js
│   │   ├── lib
│   │   │   ├── constants.js
│   │   │   └── format.js
│   │   ├── pages
│   │   │   ├── ApprovalsPage.jsx
│   │   │   ├── AttendanceLeavePage.jsx
│   │   │   ├── AuditLogPage.jsx
│   │   │   ├── DashboardPage.jsx
│   │   │   ├── EmployeeApplyLeavePage.jsx
│   │   │   ├── EmployeeAttendancePage.jsx
│   │   │   ├── EmployeeComplaintsPage.jsx
│   │   │   ├── EmployeeDashboardPage.jsx
│   │   │   ├── EmployeeLeaveListPage.jsx
│   │   │   ├── EmployeeRaiseComplaintPage.jsx
│   │   │   ├── EmployeeRelationsPage.jsx
│   │   │   ├── HandoffRulesPage.jsx
│   │   │   ├── HrOpsPage.jsx
│   │   │   ├── LoginPage.jsx
│   │   │   ├── NotFoundPage.jsx
│   │   │   ├── RecruitmentPage.jsx
│   │   │   └── WorkflowPage.jsx
│   │   ├── App.jsx
│   │   ├── index.css
│   │   └── main.jsx
│   ├── .env.example
│   ├── index.html
│   ├── nginx.conf
│   ├── package-lock.json
│   ├── package.json
│   ├── postcss.config.js
│   ├── tailwind.config.js
│   └── vite.config.js
├── scripts
│   ├── demo.ps1
│   ├── demo.sh
│   ├── dev.ps1
│   ├── dev.sh
│   ├── test.ps1
│   └── test.sh
├── .dockerignore
├── .env.example
├── .gitignore
├── docker-compose.yml
├── Dockerfile.backend
├── Dockerfile.frontend
├── Makefile
└── README.md
```

## Documentation

- [Architecture](docs/architecture.md) - diagram and design principles
- [Database schema](docs/db-schema.md) - tables, ER diagram, audit triggers and data dictionary
- [API reference](docs/api.md) - implemented endpoints through P7, plus `/me`
- [Evaluation](docs/evaluation.md) - suites, metrics, results table
- [Demo script](docs/demo-script.md) - 5-minute viva walkthrough
- [Report outline](docs/report-outline.md) - report structure
- [Phase plan](docs/phase-plan.md) - build order and acceptance criteria

## Safety invariants

- Offers, leave decisions, grievance escalations and employee record/document
  changes **always** create a pending approval.
- The Attendance & Leave agent only proposes. Leave status, balance deductions
  and attendance rows change **after** the approval is applied; a rejection
  records the outcome with no side effect.
- No gated side effect runs without a non-pending approval record; the engine
  raises `ApprovalRequired` (HTTP 409) until HR approves or edit-approves.
- Approve / Reject / Edit-then-approve resumes the paused LangGraph workflow.
- Every action, decision and handoff is appended to an immutable audit log.
  P2 audits approval requests, decisions, gated execution and workflow events;
  P3 adds `leave.request.submitted`, `leave.decision.opened`,
  `agent.recommendation`, `leave.status.changed` and `attendance.marked`; P4 adds
  `ticket.created`, `ticket.classified`, `ticket.auto_answered`,
  `ticket.assigned_for_review`, `grievance.escalation_gate_opened`,
  `grievance.escalated` and `grievance.escalation_rejected`; P5 adds
  `job.created`, `candidate.created`, `candidate.screened`,
  `interview.scheduled`, `offer.drafted`, `offer.send_gate_opened`, `offer.sent`
  and `offer.send_rejected`; P6 adds document/employee/onboarding events plus
  `handoff.executed`/`blocked`/`no_match`/`unrouted`/`failed`.
- Personal data is masked in logs and audit details.
- `audit_log` rejects `UPDATE` and `DELETE` at the SQLite trigger level.

## Zero-cost constraints

- OpenRouter free-tier models only, configured in `.env` with fallbacks.
- Rate limits handled with retry, exponential backoff and model fallback.
- Local embeddings (MiniLM) and local vector store (Chroma).
- SQLite for application data and LangGraph checkpoints.
- Optional Ollama fallback; no paid services.

## Configuration

Copy `.env.example` to `.env`. P1-P6 run with **no external API key**: the
Attendance & Leave agent validates rules deterministically and uses a
rule-based rationale when no LLM is configured; the Employee Relations agent
classifies grievances with rules and answers policy questions from the local
Chroma corpus; the Recruitment agent parses resumes locally and scores them with
a deterministic rubric. Set `OPENROUTER_API_KEY` and
`OPENROUTER_MODEL` (or run Ollama) to let the LLM draft rationales; ordering,
retry/backoff and structured validation are handled by the LLM gateway. See
`.env.example` for all keys.

Backend configuration highlights:

- `DATABASE_URL=sqlite:///./data/hr_workflow.db` (resolved against `backend/`).
- `CHECKPOINT_DB_PATH=./data/langgraph_checkpoints.db` (separate LangGraph store).
- `SECRET_KEY` — change this before any shared or non-local deployment.
- `ACCESS_TOKEN_EXPIRE_MINUTES` — default 120.
- `LOGIN_RATE_LIMIT_PER_MINUTE` — default 20.
- `SEED_ADMIN_*` / `SEED_HR_*` — fixed demo accounts.
- `MASK_PII_IN_LOGS=true` — email/phone/Aadhaar/PAN masking.
- `CHROMA_DIR=./data/chroma` — local persistent policy vector store.
- `POLICY_DIR=./seed_data/policies` — generated policy PDFs.
- `RAG_TOP_K=4`, `RAG_MIN_SIMILARITY=0.2`, `RAG_COLLECTION=hr_policies` —
  retrieval depth, grounding cutoff and collection name.
- `RESUME_DIR=./data/resumes` — local storage for parsed resume text.
- `DOCUMENT_DIR=./data/documents` — local storage for uploaded employee PDF/TXT
  versions (pending and active).

## P0-P7 smoke test

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -o addopts="" -q   # 164 passed
.\.venv\Scripts\python.exe -m alembic check             # no new upgrade operations
cd ..\frontend
npm run build                                           # Vite production bundle
```

The P3 tests add leave-agent rules, structured-LLM validation, the end-to-end
leave gating workflow and the attendance API to the P2 suite. They prove that a
leave request can never change a balance, leave status or attendance row until a
non-pending approval exists, and that rejection records the decision without
applying a side effect.

The P4 tests ingest the five seeded policy PDFs into an isolated Chroma directory
and cover citation-grounded Q&A, unrelated-question fallback, deterministic
grievance severity/category classification, LOW-severity auto-answer,
MEDIUM-severity assignment, and the HIGH-severity `grievance.escalate` gate
(approve → escalated, reject → resolved, no escalation without approval).

The P5 tests cover resume parsing (PDF and TXT), the scoring rubric, job and
candidate intake, screening, interview scheduling, offer draft create/update and
the `offer.send` gate: pending approvals cannot apply, approve sends exactly
once, reject closes the offer with no send, and a sent offer cannot be re-sent.

The P6 tests cover the document upload/version gate (nothing activates before
approval, rejection never activates, the previous version is archived), the
employee-record change gate, onboarding task completion through to leave-balance
initialisation, offer accept/decline handoffs, the HR Operations agent, the
handoff-rule condition language, matcher ordering and the read-only/toggle API.
They also prove that an event with no matching rule audits `handoff.unrouted`
instead of guessing a target agent.

The P7 evaluation suite (47 scenarios) runs offline from `backend/` with
`python -m eval.run_eval --suite all`; policy Q&A uses the local Chroma
collection. Results are written to `eval/results/latest.json`, `.csv` and
`.md`, and are summarised in [docs/evaluation.md](docs/evaluation.md).

## Next step

The project is complete. Reply **continue** to start a follow-up phase (for
example Docker Compose hardening, report writing or a viva walkthrough).
