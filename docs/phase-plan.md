# Phase Plan

The build stops after each phase and waits for **continue**.

## P0 - Scaffold (complete)

- Folder structure, docs skeleton, env placeholders, phase map.

## P1 - DB + FastAPI + auth (complete)

- SQLAlchemy base/session, SQLite database, user + employee models.
- Pydantic schemas, JWT login, password hashing, RBAC dependencies.
- `/health`, `/auth/login`, `/auth/me`, employee/department read APIs.
- 20-table schema via Alembic, audit-log immutability triggers, seed data.
- Seed admin + HR executive users.
- Tests: login success/failure, protected route 401/403, RBAC, audit masking
  and append-only enforcement.
- **Acceptance met:** DB created and seeded; roles enforced; Swagger available.

## P2 - Approval engine + audit log + LangGraph checkpointing (complete)

- `approvals` state machine (`pending`, `approved`, `rejected`, `edited`).
- Append-only `audit_log` service + PII masking.
- LangGraph state, SQLite checkpointer, interrupt/resume nodes.
- Approval endpoints; workflow timeline read model.
- **Acceptance met:** the gated-action guard raises 409 until approved;
  `audit_log` rows are immutable; checkpoints resume from a new session and
  connection; 31 backend tests pass.

## P3 - Attendance & Leave agent (end-to-end slice) (complete)

- Leave requests, balances and attendance models, schemas, services and APIs.
- Attendance & Leave agent: deterministic balance/overlap/date checks, structured
  `LeaveRecommendation`, optional LLM rationale behind a validated gateway with
  fallback; rule-based rationale when no LLM is configured.
- `leave.decision` gate: submission and `/leave/requests/{id}/decide` create or
  reuse a pending approval; they never decide. Approve/edit resumes and applies
  the balance + leave status; reject uses a separate callback with no side
  effect. `approval.applied` makes application idempotent.
- Attendance listing and role-gated manual marking (`attendance.marked` audit).
- React + Vite + Tailwind slice: login with demo quick-fill, dashboard metrics,
  leave submission + recommendation/gate panel, attendance marking/listing,
  approval inbox (approve/reject/edit-approve), workflow timeline, 404 and
  phase placeholders.
- **Acceptance met:** no balance, leave status or attendance change before
  approval; edit-then-approve and reject paths work end to end; 51 backend tests
  pass and the frontend production build succeeds.

## P4 - Employee Relations agent (RAG + grievance routing) (complete)

- Policy PDF ingestion into Chroma with local ONNX MiniLM embeddings (no
  PyTorch); five generated policies seeded under `backend/seed_data/policies/`.
- Policy Q&A with citations and a similarity cutoff (`RAG_MIN_SIMILARITY`) so
  unrelated questions return an ungrounded fallback instead of weak matches.
- Deterministic grievance category/severity classification and routing; the LLM
  may only add a rationale when configured.
- LOW severity auto-answers from the policy corpus and resolves the ticket;
  MEDIUM severity is assigned for review; HIGH severity opens the
  `grievance.escalate` approval gate and never escalates before approval.
- Rejection callback resolves the ticket without escalation side effects.
- Tickets + Policy Q&A UI.
- **Acceptance met:** grounded answers with citations; HIGH grievance blocked
  until approval; approve → `escalated`, reject → `resolved`; 73 backend tests
  pass and the frontend production build succeeds.

## P5 - Recruitment agent (complete)

- Jobs/manpower requests, JD generation.
- Resume upload/parsing (PDF/TXT locally via `pypdf` or pasted text), rubric
  scoring, structured shortlist.
- Interview scheduling, offer drafting.
- Send-offer gate (`offer.send`) reusing the P2 approval engine; offer is only
  sent in `apply_offer_send` after approval; rejection uses a separate callback.
- Recruitment UI.
- **Acceptance met:** screening output is a validated `ScreeningResult` with a
  deterministic score; offers stay in `pending_approval` until HR approves;
  110 backend tests pass and the frontend production build succeeds.

## P6 - HR Operations agent + orchestrator handoff rules (complete)

- Employee records, onboarding checklists and versioned employee documents with
  local PDF/TXT storage under `DOCUMENT_DIR`.
- `document.change` and `employee.record.change` gates: uploads and proposed
  field changes are stored as pending and applied exactly once after approval;
  rejection leaves the previous version/record intact.
- Seeded declarative `handoff_rules` table and `app/orchestrator` evaluator
  (priority + JSON conditions), plus `handoff.executed`/`blocked`/`no_match`/
  `unrouted` audit rows carrying rule id, reason and target agent.
- Handoffs: offer accepted -> employee + onboarding; onboarding complete ->
  paid leave balances; leave decision -> attendance routing; grievance
  severity -> escalation/RAG routing. Existing inline P3/P4/P5 side effects are
  preserved and publish their events after the gated action.
- Handoff-rules API/UI (read for both roles, enable/disable for `hr_admin`),
  HR Operations UI and the HR-admin audit-log UI.
- `app/agents/hr_ops.py` is a deterministic agent wired into the document,
  employee-change and onboarding endpoints; `app/orchestrator/events.py`
  centralises every handoff event name, and the LLM-using agents load their
  system prompts from `app/agents/prompts/*.txt`.
- **Acceptance met:** rule table drives all handoffs; rejected events route
  nothing; the audit trail shows rule id, reason and target agent; 164 backend
  tests pass and the frontend production build succeeds.

## P7 - UI polish, evaluation, docs, demo (complete)

- Tailwind polish, empty/loading/error states, role-aware navigation (the
  Audit Log nav entry is admin-only).
- 47 offline evaluation scenarios and runner (`backend/eval/`): screening
  (10), grievance classification (10), policy Q&A (10), approval gating (10)
  and end-to-end handoffs (7).
- Results table in `docs/evaluation.md`; artifacts in `eval/results/`.
- README, API docs, architecture notes, evaluation docs, viva script updates.
- Docker Compose (`docker-compose.yml`, `Dockerfile.backend`,
  `Dockerfile.frontend`, `frontend/nginx.conf`) and one-command dev scripts
  (`scripts/demo.sh`, `scripts/demo.ps1`, Makefile targets).
- **Acceptance:** full demo runs from clean clone; gating suite 100%.

## Definition of done

- `pytest` green, including gating tests.
- `python -m eval.run_eval` produces the results table.
- No sensitive action executes without a non-pending approval record.
- Audit log contains masked details for every agent decision and handoff.
