# 5-Minute Viva Demo Script

> Status: P7 implemented. Click paths below match the current UI. The evaluation
> results table is in [evaluation.md](evaluation.md).

## 0:00-0:30 - Problem and stack

- HR runs on email + spreadsheets; approvals are untracked.
- Show the four agents and the one orchestrator with declarative rules.
- State the zero-cost stack: FastAPI, LangGraph, SQLite, Chroma, React.

## 0:30-1:15 - Architecture

- Open the dashboard.
- Point out JWT roles and the role-aware navigation: HR admin (everything,
  including the audit trail), HR executive (day-to-day operations) and the
  employee self-service login (own leave and attendance only).
- Explain: agents propose JSON, rules route, gates pause, audit records.
- Open **Handoff Rules** and show the `handoff_rules` table: trigger event,
  condition, target agent, approval gate and priority. Note that this table —
  not the LLM — decides every cross-agent handoff, and only HR Admin can toggle
  a rule.

## 1:15-2:15 - Leave workflow (P3) and the employee login

1. Log in as the **Employee** (`employee@hrdemo.com`): show the self-service
   pages (Dashboard, Apply Leave, Attendance, Pending, Approved) and note that
   only their own balances, leave and attendance are visible.
2. On **Apply Leave**, submit a request; it appears under **Pending** with the
   agent note.
3. Log in as HR executive: the request is in the approvals inbox.
4. Show the workflow timeline pause at `pending_approval`.
5. Show that attendance did **not** change yet.
6. Edit the approved days and approve.
7. Log back in as the Employee: the request now shows under **Approved**, the
   balance is reduced and the attendance rows appear on **Attendance**.
8. Show the workflow resume, attendance update and audit row.
9. Open **Audit Log** (HR Admin) and filter `action=handoff.executed` to show the
   `leave.approved` routing record with rule id and target agent.

## 2:15-3:00 - Approval inbox and audit

- Show reject path: no side effect, only notification.
- Show an attempt to call the action endpoint directly returns `409`.
- Open audit log: actor, action, masked PII, decision note; expand
  `details_json` to show the masked payload.

## 3:00-3:45 - Employee relations (P4)

- Ask a policy question; show grounded answer + citation.
- Submit a HIGH-severity grievance; show escalation approval gate and approve.
- Show the `grievance.escalate` handoff row routes the ticket to HR Operations.
- Submit a LOW-severity grievance; show automatic RAG answer and its
  `grievance.low` handoff record.
- Switch to the **Employee** login: raise a complaint on **Raise Complaint**,
  then show it listed with its live status on **My Complaints** and counted on
  the dashboard. Confirm or dispute the status, then show HR correcting the
  status on Employee Relations and the feedback clearing.

## 3:45-4:30 - Recruitment (P5), HR Operations and handoffs (P6)

- Screen a candidate; show structured score breakdown (deterministic rubric,
  LLM only rewrites the reasoning).
- Draft an offer (automatic) then show sending is gated in `pending_approval`.
- Approve the offer; show the offer/application transition and audit row.
- Mark the offer **accepted** (offer response). Switch to **HR Operations** and
  show the employee record and onboarding checklist the rule created.
- On the HR Operations page, upload a document or a new version: it is stored as
  `pending_approval`; approve it in the inbox and show the previous version
  archived. Propose an employee-record change and show it applies only after
  approval.
- Complete the onboarding tasks; show the checklist move to `completed`.
- Show the matching `onboarding.completed` handoff row and the initialised
  paid leave balances.
- Reject a document/offer gate to show the no-side-effect path.

## 4:30-5:00 - Evaluation and wrap-up

- Show results table: screening, grievance, policy QA, 100% gating.
- Mention limitations and future work.
- Close with audit immutability and human control.

## Backup plan

- Pre-seeded DB + recorded screenshots if the network/LLM is unavailable.
- Ollama local fallback or canned structured responses for the demo.
