# API Reference

> **Status: P7 implemented, plus the employee self-service workspace.**
> FastAPI is the source of truth for this contract.
> Swagger UI is served at `/docs`, ReDoc at `/redoc`, and the OpenAPI document
> at `/api/v1/openapi.json`.
>
> Base path: `/api/v1`. Every endpoint requires `Authorization: Bearer <token>`
> unless explicitly marked **Public**.

## Conventions

- Request and response bodies are JSON (UTF-8).
- Timestamps are UTC ISO-8601 strings.
- Errors use FastAPI's standard shape: `{"detail": "..."}` for HTTP errors and
  `{"detail": [...]}` for request-validation errors.
- `401` means a missing, malformed or expired token.
- `403` means the token is valid but the role or account state is not allowed.
- `409` means an approval/workflow state conflict, including an attempt to
  decide an already-decided approval or execute a gated action before approval.
- `422` means request validation failed, or an unknown/non-gated action type was
  supplied to the orchestrator service.
- `429` means the login rate limit was exceeded; the `Retry-After` header gives
  the wait in seconds.
- Roles: `hr_admin`, `hr_executive`. Both roles may use the approval inbox;
  only `hr_admin` may read the full audit trail.

## Auth

### `POST /auth/login` — Public

Authenticate with a seeded HR account.

```json
{
  "email": "admin@hrdemo.com",
  "password": "HrAdmin@123"
}
```

`200 OK`:

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 7200,
  "user": {
    "id": 1,
    "email": "admin@hrdemo.com",
    "full_name": "Aarav Mehta",
    "role": "hr_admin",
    "is_active": true,
    "employee_id": 1,
    "last_login_at": "2026-12-04T08:08:08"
  }
}
```

- Password must be 8-128 characters.
- Successful and failed attempts are appended to `audit_log`; the email in
  audit details is masked.
- Login is rate limited per client IP (default 20 requests/minute).

### `GET /auth/me`

Return the authenticated user as a `UserSummary` (same shape as the `user`
object above).

## Administration

### `GET /admin/users` — `hr_admin` only

Return every application user. An `hr_executive` receives `403`.

## Employees

### `GET /employees`

Read-only employee directory. Write operations are deliberately not exposed in
P1 because employee-record changes must go through the approval engine (P6).

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |
| `search` | string | none | max 100 chars; matches code, first/last name or email |
| `department_id` | integer | none | `>= 1` |
| `status` | enum | none | `active`, `probation`, `on_leave`, `terminated` |

`200 OK`:

```json
{
  "items": [
    {
      "id": 1,
      "employee_code": "EMP-0001",
      "first_name": "Aarav",
      "last_name": "Mehta",
      "full_name": "Aarav Mehta",
      "email": "admin@hrdemo.com",
      "phone": "+91-90000-10000",
      "department_id": 2,
      "department": {
        "id": 2,
        "name": "Human Resources",
        "code": "HR",
        "description": "People operations, recruitment and employee relations"
      },
      "designation": "HR Director",
      "manager_id": null,
      "date_of_joining": "2018-01-15",
      "status": "active",
      "address": "12 Demo Residency, Bengaluru 560001",
      "emergency_contact_name": "Contact Mehta",
      "emergency_contact_phone": "+91-90000-10500",
      "created_at": "2026-12-04T08:00:00",
      "updated_at": "2026-12-04T08:00:00"
    }
  ],
  "total": 30,
  "page": 1,
  "page_size": 20
}
```

### `GET /employees/{employee_id}`

Return one `EmployeeRead` object. `404` if the employee does not exist.

## Departments

### `GET /departments`

Return all departments ordered by name.

```json
[
  { "id": 1, "name": "Engineering", "code": "ENG", "description": "Product engineering and platform delivery" }
]
```

## Dashboard

### `GET /dashboard/summary`

```json
{
  "employees": 30,
  "departments": 5,
  "pending_approvals": 0,
  "open_tickets": 20,
  "active_workflows": 0
}
```

## Approvals

The approval engine is the only way a gated action can execute. A workflow
pauses at a LangGraph interrupt with a `pending` approval. Approve, reject or
edit-then-approve resumes the workflow; the gated handler runs only for
`approved` and `edited` approvals.

An approval object:

```json
{
  "id": 1,
  "workflow_run_id": 1,
  "action_type": "document.change",
  "entity_type": "document",
  "entity_id": 42,
  "payload_json": { "title": "New employee handbook" },
  "edited_payload_json": null,
  "effective_payload": { "title": "New employee handbook" },
  "status": "pending",
  "requested_by_agent": "hr_operations",
  "requested_by_user_id": 1,
  "decided_by": null,
  "decided_at": null,
  "comment": null,
  "created_at": "2026-12-05T09:00:00",
  "updated_at": "2026-12-05T09:00:00"
}
```

- Valid `action_type` values are `offer.send`, `leave.decision`,
  `grievance.escalate`, `document.change` and `employee.record.change`.
- `status` is one of `pending`, `approved`, `rejected`, `edited`.
- `edited` means "approved with an HR edit"; `effective_payload` returns the
  edit when present, otherwise the original payload.

### `GET /approvals` — Approval inbox

Both HR roles may read the inbox.

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `status` | enum | none | `pending`, `approved`, `rejected`, `edited` |
| `action_type` | string | none | max 64 chars |
| `workflow_run_id` | integer | none | `>= 1` |
| `entity_type` | string | none | max 64 chars |
| `entity_id` | integer | none | `>= 1` |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |

`200 OK`:

```json
{
  "items": [ { "id": 1, "status": "pending", "...": "..." } ],
  "total": 1,
  "page": 1,
  "page_size": 20
}
```

### `GET /approvals/{approval_id}`

Return one approval object. `404` if it does not exist.

### `POST /approvals/{approval_id}/approve`

Optional body:

```json
{ "comment": "Approved by HR" }
```

`200 OK` returns the approval with `status: "approved"` and `decided_by` /
`decided_at` populated. The workflow resumes and applies the effective payload.
`409` if the approval is no longer pending. The decision is committed before the
resume; if the resume itself fails, the workflow is marked `failed` and a
`workflow.failed` audit row is written.

### `POST /approvals/{approval_id}/reject`

Optional body:

```json
{ "comment": "Insufficient notice" }
```

`200 OK` returns `status: "rejected"`. The workflow resumes but **no gated
side effect runs**; the timeline records `workflow.side_effect_skipped`.

### `POST /approvals/{approval_id}/edit-approve`

Body:

```json
{
  "payload": { "title": "Edited by HR" },
  "comment": "Corrected the wording"
}
```

`payload` must be a non-empty JSON object. `200 OK` returns
`status: "edited"`, `edited_payload_json` set, and `effective_payload` equal to
the edit. The gated handler receives the edited payload. `409` if the approval
is no longer pending.

### Gating guarantee

The engine's `execute_gated_action` service guard raises `ApprovalRequired`
(HTTP `409` when surfaced by an endpoint) unless the approval is `approved` or
`edited`. It also refuses a duplicate execution using the append-only
`approval.applied` audit row as its idempotency marker. P3+ agent endpoints call
this guard; no agent writes a gated side effect directly.

## Workflows

### `GET /workflows/{thread_id}`

Return the workflow run, its approvals and its masked audit timeline.

```json
{
  "run": {
    "id": 1,
    "thread_id": "document_change-3f6c...",
    "workflow_type": "document_change",
    "status": "completed",
    "current_node": "completed",
    "state_json": {
      "action_type": "document.change",
      "approval_id": 1,
      "decision": "approved",
      "applied": true,
      "current_node": "completed"
    },
    "completed_at": "2026-12-05T09:05:00",
    "created_by_user_id": 1,
    "created_at": "2026-12-05T09:00:00",
    "updated_at": "2026-12-05T09:05:00"
  },
  "approvals": [ { "id": 1, "status": "approved", "...": "..." } ],
  "events": [
    {
      "id": 10,
      "action": "approval.requested",
      "actor_user_id": 1,
      "actor_role": "hr_admin",
      "entity_type": "approval",
      "entity_id": 1,
      "details_json": { "action_type": "document.change" },
      "created_at": "2026-12-05T09:00:00"
    }
  ]
}
```

Workflow `status` is one of `running`, `waiting_approval`, `completed`,
`failed`, `cancelled`. A rejected approval still completes the workflow (with
`decision: "rejected"` and no side effect); `cancelled` is reserved for explicit
cancellation.

## Leave

Leave decisions are gated. None of these endpoints changes a balance, leave
status or attendance row directly; they create or reopen a `leave.decision`
approval. The change is applied only when HR approves or edit-approves it in the
approval inbox.

### `POST /leave/requests` — Submit leave and open the approval gate

Both HR roles. The Attendance & Leave agent validates the request, writes a
structured recommendation and pauses a LangGraph workflow at the gate.

```json
{
  "employee_id": 2,
  "leave_type_id": 1,
  "start_date": "2026-12-10",
  "end_date": "2026-12-12",
  "reason": "Family function"
}
```

`201 Created` returns `LeaveSubmissionResponse`:

```json
{
  "request": {
    "id": 16,
    "employee_id": 2,
    "employee_name": "Diya Kapoor",
    "leave_type_id": 1,
    "leave_type": {
      "id": 1, "name": "Casual Leave", "code": "CL",
      "annual_quota": 12, "paid": true, "requires_approval": true, "active": true
    },
    "start_date": "2026-12-10",
    "end_date": "2026-12-12",
    "days": 3,
    "reason": "Family function",
    "status": "pending",
    "approver_id": null,
    "approval_id": 7,
    "created_at": "2026-12-06T06:10:00",
    "updated_at": "2026-12-06T06:10:00"
  },
  "recommendation": {
    "leave_request_id": 16,
    "employee_id": 2,
    "recommended_status": "approved",
    "days": 3,
    "leave_type_code": "CL",
    "balance_before": 12,
    "balance_after": 9,
    "checks": [
      { "name": "dates_valid", "passed": true, "detail": "2026-12-10 to 2026-12-12" },
      { "name": "balance_present", "passed": true, "detail": "CL remaining 12 day(s)" },
      { "name": "sufficient_balance", "passed": true, "detail": "requested 3 day(s), remaining 12 day(s)" },
      { "name": "no_overlap", "passed": true, "detail": "no overlapping pending/approved request" }
    ],
    "rationale": "Approve 3 day(s) of Casual Leave. The CL balance is 12 day(s) and no overlapping request was found.",
    "rationale_source": "rules",
    "confidence": 0.55,
    "requires_approval": true
  },
  "approval": { "id": 7, "action_type": "leave.decision", "status": "pending", "...": "..." },
  "workflow": { "id": 7, "thread_id": "leave_request-...", "status": "waiting_approval", "...": "..." }
}
```

Validation and conflicts:

- `start_date` must be on or before `end_date`; `reason` is 3-2000 characters.
- `404` if the employee or leave type does not exist.
- `409` for an overlapping pending/approved request or missing/insufficient
  balance in the target year. The request is rejected before any approval row is
  created.
- `rationale_source` is `rules` unless an LLM is configured and returns a valid
  `LLMRationale`; the recommendation itself is deterministic.

### `GET /leave/requests`

Both HR roles. Any authenticated user may read.

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `employee_id` | integer | none | `>= 1` |
| `leave_type_id` | integer | none | `>= 1` |
| `status` | enum | none | `pending`, `approved`, `rejected`, `cancelled` |
| `date_from` | date | none | matches requests whose `end_date >= date_from` |
| `date_to` | date | none | matches requests whose `start_date <= date_to` |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |

`200 OK`: `{ "items": [LeaveRequestRead], "total", "page", "page_size" }`.

### `GET /leave/requests/{leave_request_id}`

Return one `LeaveRequestRead`. `404` if it does not exist.

### `POST /leave/requests/{leave_request_id}/decide`

Both HR roles. Open a new approval gate, or reuse the existing pending one for
this request. This endpoint **never decides** the leave; it is the explicit way
to resume routing for a request that was submitted earlier.

Optional body:

```json
{ "comment": "Please review today" }
```

`200 OK` returns the same `LeaveSubmissionResponse` as submission (`request`,
`recommendation`, `approval`, `workflow`). `409` if the request is not pending.
The response `workflow.thread_id` is the link used by the UI timeline.

### `GET /leave/balances/{employee_id}`

Return the employee's leave balances for a year (defaults to the current year).

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `year` | integer | current year | `2000..2100` |

```json
[
  {
    "id": 1,
    "employee_id": 2,
    "leave_type_id": 1,
    "leave_type": { "id": 1, "name": "Casual Leave", "code": "CL", "...": "..." },
    "year": 2026,
    "entitled": 12,
    "used": 3,
    "remaining": 9
  }
]
```

`404` if the employee does not exist. Balances are only mutated when an approved
leave decision is applied.

## Attendance

### `GET /attendance`

Both HR roles may read.

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `employee_id` | integer | none | `>= 1` |
| `status` | enum | none | `present`, `absent`, `late`, `half_day`, `on_leave`, `holiday`, `remote` |
| `date_from` | date | none | `date >= date_from` |
| `date_to` | date | none | `date <= date_to` |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `50` | `1..200` |

`200 OK`: `{ "items": [AttendanceRecordRead], "total", "page", "page_size" }`.

An `AttendanceRecordRead`:

```json
{
  "id": 1201,
  "employee_id": 2,
  "employee_name": "Diya Kapoor",
  "date": "2026-12-05",
  "check_in": "09:05:00",
  "check_out": "18:10:00",
  "status": "present",
  "source": "manual",
  "notes": null,
  "created_at": "2026-12-05T18:12:00",
  "updated_at": "2026-12-05T18:12:00"
}
```

### `POST /attendance/mark`

Both HR roles. Create or replace one attendance row for an employee and date.
This is a role-gated HR correction, not an approval-gated action; it writes an
`attendance.marked` audit row.

```json
{
  "employee_id": 2,
  "date": "2026-12-05",
  "status": "late",
  "check_in": "09:55",
  "check_out": "18:20",
  "notes": "Traffic delay"
}
```

`200 OK` returns the saved `AttendanceRecordRead` with `source: "manual"`.
`404` if the employee does not exist; `422` if `check_out <= check_in` or the
status is invalid.

## My workspace (employee self-service) - `employee` only

Every `/me` endpoint is scoped to the employee row linked to the signed-in
account. The employee id is never accepted from the client, so one employee
can never read or act on another employee's records. HR roles receive `403`.

### `GET /me/dashboard`

One payload for the employee dashboard: `profile` (employee code, department,
designation), current-year `balances`, the 20 most recent `leave_requests`,
`pending_leave_requests`, an `attendance_summary` by status for the last 30
days, and `recent_attendance`.

### `GET /me/leave/requests`

The employee's own leave requests with the same filters (`status`, `page`,
`page_size`) and `LeaveRequestListResponse` shape as `GET /leave/requests`.

### `GET /me/leave/balances?year=2026`

The employee's own `LeaveBalanceRead` rows for the requested year.

### `POST /me/leave/requests`

Apply for leave as yourself. The request body omits `employee_id`:

```json
{
  "leave_type_id": 1,
  "start_date": "2026-06-01",
  "end_date": "2026-06-03",
  "reason": "Family function"
}
```

`201 Created` returns the same `LeaveSubmissionResponse` as the HR submission
endpoint (request, agent recommendation, pending approval, workflow). The
Attendance & Leave agent validates the request and opens the `leave.decision`
approval gate; HR decides it in the Approvals inbox, and the resulting
approved/rejected status (plus balance and attendance changes on approval) is
visible in the employee login. `409` on overlapping pending/approved leave;
`422` on invalid dates or a missing reason.

### `GET /me/attendance`

The employee's own attendance records, filtered by `date_from`, `date_to`,
`status`, `page` and `page_size`.

### `GET /me/tickets`

The employee's own complaints, filtered by `category`, `status`, `page` and
`page_size`; returns `TicketListResponse`.

### `POST /me/tickets`

Raise a complaint as yourself (`employee_id` is taken from the login):

```json
{
  "category": "grievance",
  "subject": "Unfair shift allocation",
  "description": "I have been assigned night shifts three weeks in a row."
}
```

`subject` is 3-200 characters and `description` 10-5000. `201 Created`
returns `TicketRead` with `status: "open"` and `severity: "medium"`; the
Employee Relations agent re-classifies it during triage. `GET /me/dashboard`
reports `tickets_total` and `tickets_open` (everything not resolved/closed).

### `POST /me/tickets/{ticket_id}/feedback`

The employee confirms or disputes the current status of their own ticket:

```json
{ "decision": "disputed", "comment": "The status update was not correct." }
```

`decision` is `approved` or `disputed`; a comment (max 2000) is required when
disputing. `200 OK` returns the updated `TicketRead`; `404` if the ticket is not
theirs; `422` for a missing dispute comment. HR sees the feedback in the ticket
list and detail, and it is cleared when HR changes the status. Audited as
`ticket.feedback.recorded`.

## Tickets (Employee Relations)

Tickets cover helpdesk questions, employee requests and grievances. Creating a
ticket records `ticket.created`; classification and every subsequent decision
are audited. The `TicketRead` shape is:

```json
{
  "id": 21,
  "employee_id": 2,
  "employee_name": "Diya Kapoor",
  "category": "grievance",
  "subject": "Harassment complaint",
  "description": "My supervisor is threatening me.",
  "severity": "high",
  "status": "waiting_approval",
  "assigned_to_user_id": null,
  "assigned_to_name": null,
  "resolution": null,
  "employee_feedback_decision": null,
  "employee_feedback": null,
  "approval_id": 8,
  "created_at": "2026-12-09T10:00:00",
  "updated_at": "2026-12-09T10:01:00"
}
```

`status` is one of `open`, `in_progress`, `waiting_approval`, `escalated`,
`resolved`, `closed`; `severity` is `low`, `medium`, `high`; `category` is
`helpdesk`, `grievance`, `request`.

### `GET /tickets`

Any authenticated user. The `employee` role is scoped to its own tickets
regardless of the `employee_id` filter.

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `employee_id` | integer | none | `>= 1` |
| `category` | enum | none | `helpdesk`, `grievance`, `request` |
| `severity` | enum | none | `low`, `medium`, `high` |
| `status` | enum | none | ticket status values above |
| `assigned_to_user_id` | integer | none | `>= 1` |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |

`200 OK`: `{ "items": [TicketRead], "total", "page", "page_size" }`.

### `POST /tickets`

Any authenticated user. Creates a ticket in `open` status.

```json
{
  "employee_id": 2,
  "category": "grievance",
  "subject": "Harassment complaint",
  "description": "My supervisor is threatening me.",
  "severity": "high"
}
```

`subject` is 3-200 characters, `description` 10-5000 characters and `severity`
defaults to `medium`. `201 Created` returns `TicketRead`; `404` if the employee
does not exist.

### `GET /tickets/{ticket_id}`

Return one `TicketRead`. `404` if it does not exist; the `employee` role gets
`403` for another employee's ticket.

### `PATCH /tickets/{ticket_id}/status`

Both HR roles. Correct a ticket's status and audit `ticket.status.changed`
(`from`/`to`). Any employee feedback referred to the old status, so it is
cleared on a real change (`employee_feedback_cleared` in the audit details);
a no-op change writes nothing.

```json
{ "status": "resolved" }
```

`200 OK` returns `TicketRead`; `404` if the ticket does not exist; `422` for an
unknown status.

### `POST /tickets/{ticket_id}/classify`

Both HR roles (`hr_admin`, `hr_executive`). Runs the Employee Relations agent's
deterministic severity/category rules (optionally plus an LLM-written rationale
when a model is configured) and acts on the result:

- `low` severity grievance → answer from the policy RAG corpus, set `resolution`
  and move the ticket to `resolved` (`ticket.auto_answered`).
- `medium` severity → move to `in_progress` for HR review
  (`ticket.assigned_for_review`).
- `high` severity → open the `grievance.escalate` approval gate, set
  `status: "waiting_approval"` and store `approval_id`. Nothing is escalated
  until HR approves.

Optional body lets HR correct the classification before it is applied:

```json
{ "category": "grievance", "severity": "high" }
```

`200 OK`:

```json
{
  "ticket": { "id": 21, "status": "waiting_approval", "approval_id": 8, "...": "..." },
  "classification": {
    "category": "grievance",
    "severity": "high",
    "confidence": 0.9,
    "reasoning": "High-severity keyword detected: 'harassment'",
    "rationale_source": "rules"
  }
}
```

The response does not include the workflow row; use the approval's
`workflow_run_id` or the workflow timeline endpoint with the run's `thread_id`.

### `POST /tickets/{ticket_id}/escalate`

Both HR roles. Open the `grievance.escalate` approval gate for a ticket that is
already classified `high` severity. If a pending approval already exists it is
reused; otherwise a new gate is opened. The ticket moves to `waiting_approval`.
`422` if the ticket is not `high` severity. `200 OK`:

```json
{
  "ticket": { "id": 21, "status": "waiting_approval", "approval_id": 8, "...": "..." },
  "approval": { "id": 8, "action_type": "grievance.escalate", "status": "pending", "...": "..." },
  "workflow": { "id": 8, "thread_id": "grievance_escalation-...", "status": "waiting_approval", "...": "..." }
}
```

Approving runs `apply_grievance_escalation` (status `escalated`, assigned to the
deciding HR user); rejecting runs `apply_grievance_escalation_rejection` (status
`resolved`) without any escalation side effect.

## Policy Q&A (RAG)

### `POST /policies/ask`

Any authenticated user. Answers a question from the local policy corpus
(Chroma + local ONNX MiniLM embeddings, no external API).

```json
{ "question": "How many casual leave days per year?" }
```

`200 OK`:

```json
{
  "answer": "…grounded policy text with [1] markers…",
  "citations": [
    {
      "source_file": "leave-policy.pdf",
      "page_number": 1,
      "section_heading": "2. Leave types and annual entitlement",
      "chunk_index": 2,
      "score": 0.55,
      "snippet": "…"
    }
  ],
  "grounded": true,
  "query": "How many casual leave days per year?",
  "top_k": 4
}
```

`question` is 3-2000 characters. Retrieval returns the configured top-k chunks;
matches below `RAG_MIN_SIMILARITY` (default `0.2`) are dropped. When no chunk is
relevant, `grounded` is `false`, `citations` is empty and the answer states that
no relevant policy information was found.

## Recruitment

Every recruitment endpoint requires authentication; the write endpoints below
require both HR roles (`hr_admin`, `hr_executive`). Screening and offer drafting
are automatic and audited; sending an offer is always gated by HR approval.

Application statuses are `applied`, `screening`, `shortlisted`, `interview`,
`offer`, `hired`, `rejected`, `withdrawn`. Offer statuses are `draft`,
`pending_approval`, `approved`, `sent`, `accepted`, `declined`, `rejected`,
`expired`.

### `GET /recruitment/jobs`

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `department_id` | integer | none | `>= 1` |
| `status` | enum | none | `draft`, `open`, `on_hold`, `closed` |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |

`200 OK`: `{ "items": [JobRead], "total", "page", "page_size" }`. `JobRead`
contains `id`, `title`, `department_id`, nested `department`, `description`,
`requirements`, `openings`, `status`, `created_by_user_id`, timestamps.

### `POST /recruitment/jobs`

Both HR roles. Creates a job / manpower request and audits `job.created`.

```json
{
  "title": "Backend Engineer",
  "department_id": 1,
  "description": "Build and operate the HR platform backend services.",
  "requirements": "4+ years with Python, FastAPI, SQL and Docker.",
  "openings": 2,
  "status": "open"
}
```

`title` is 3-150 characters, `description`/`requirements` 10-5000 characters,
`openings` 1-100 and `status` defaults to `draft`. `201 Created` returns
`JobRead`; `404` if the department does not exist.

### `PATCH /recruitment/jobs/{job_id}`

Both HR roles. Change the open/closed state of a manpower request and audit
`job.status.changed` (`from`/`to` values). A no-op update returns the job
without writing another audit row.

```json
{ "status": "closed" }
```

`status` is required and must be `draft`, `open`, `on_hold` or `closed`.
`200 OK` returns `JobRead`; `404` if the job does not exist; `422` for an
unknown status.

### `GET /recruitment/candidates`

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `job_id` | integer | none | `>= 1` |
| `status` | enum | none | application status values above |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |

`200 OK`: `{ "items": [CandidateRead], "total", "page", "page_size" }`.
`CandidateRead` includes the candidate's applications (with `job_title`,
`candidate_name`, `ai_score`, `score_breakdown` and `screening_reasoning`).

### `POST /recruitment/candidates`

Both HR roles. `multipart/form-data` with a resume file **or** resume text:

| Field | Type | Required | Notes |
|---|---|---|---|
| `full_name` | string | yes | 2-150 characters |
| `email` | email | yes | unique across candidates |
| `job_id` | integer | yes | creates the first application |
| `phone` | string | no | max 30 characters |
| `source` | string | no | max 80 characters |
| `resume_text` | string | conditional | used when no file is uploaded |
| `resume_file` | file | conditional | PDF or TXT, maximum 5 MB |

PDF text is extracted locally with `pypdf`; only the normalised text is stored
under `backend/data/resumes/` (configurable with `RESUME_DIR`). `201 Created`
returns `{ "candidate": CandidateRead, "application": ApplicationRead }`.
`404` if the job does not exist, `409` if the email already exists and `422` if
the resume is missing, empty, too large or unreadable.

### `POST /recruitment/candidates/{candidate_id}/screen`

Both HR roles. The path id is the **candidate id**, and the body must select the
application by job:

```json
{ "job_id": 1 }
```

The deterministic rubric combines skills overlap (45%), experience (25%),
education (15%) and communication signals (15%), then derives
`shortlist` (>= 75), `review` (>= 50) or `reject`. An LLM, when configured, may
only rewrite the `reasoning` field. `404` if the candidate has no application for
that job. `200 OK`:

```json
{
  "application": { "id": 12, "status": "shortlisted", "ai_score": 82.4, "...": "..." },
  "screening": {
    "application_id": 12,
    "candidate_id": 5,
    "job_id": 1,
    "score": 82.4,
    "breakdown": {
      "skills_match": 100.0,
      "experience": 100.0,
      "education": 70.0,
      "communication": 66.0
    },
    "matched_skills": ["python", "fastapi", "sql", "docker"],
    "missing_skills": [],
    "recommendation": "shortlist",
    "reasoning": "Matched 4/4 required skill(s)…",
    "rationale_source": "rules",
    "confidence": 0.65,
    "requires_approval": false
  }
}
```

The application moves to `shortlisted`, `rejected` or stays in `screening`
according to the recommendation. The action is audited as
`agent.recommendation` and `candidate.screened`.

### `POST /recruitment/candidates/{candidate_id}/interviews`

Both HR roles. The path id is the **candidate id**; `job_id` selects the
application.

```json
{
  "job_id": 1,
  "scheduled_at": "2027-01-06T10:00:00Z",
  "mode": "video",
  "interviewer_name": "Aarav Mehta"
}
```

`mode` is `video`, `onsite` or `phone`. `201 Created` returns `InterviewRead`
(`id`, `application_id`, `candidate_id`, `job_id`, `candidate_name`,
`scheduled_at`, `mode`, `interviewer_name`, `status`, `feedback`, timestamps) and
moves the application to `interview`. `404` if the application does not exist;
`409` for hired/rejected/withdrawn applications; `422` for an invalid mode.

### `GET /recruitment/offers`

Read-only listing used by the recruitment UI.

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `application_id` | integer | none | `>= 1` |
| `status` | enum | none | offer status values above |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |

`200 OK`: `{ "items": [OfferRead], "total", "page", "page_size" }`. `OfferRead`
includes the application/candidate/job context.

### `POST /recruitment/offers/{application_id}/draft`

Both HR roles. The path id is the **application id**. Creates or updates the
single offer for that application and regenerates the draft text when
`draft_text` is omitted.

```json
{
  "ctc": 1800000,
  "joining_date": "2027-01-11",
  "draft_text": null
}
```

`ctc` must be positive. The offer stays in `draft`; this action is audited as
`offer.drafted`. `404` if the application does not exist; `409` if the
application is hired/rejected/withdrawn, the offer is already sent/closed, or a
send approval is pending.

### `POST /recruitment/offers/{offer_id}/send`

Both HR roles. The path id is the **offer id**. Opens the `offer.send` approval
gate (or reuses the pending one) and moves the offer to `pending_approval`.
Nothing is sent here. `200 OK`:

```json
{
  "offer": { "id": 3, "status": "pending_approval", "approval_id": 11, "...": "..." },
  "approval": { "id": 11, "action_type": "offer.send", "status": "pending", "...": "..." },
  "workflow": { "id": 11, "thread_id": "offer_send-…", "status": "waiting_approval", "...": "..." }
}
```

`409` if the offer is already sent or otherwise closed. Approving runs
`apply_offer_send` (offer `sent`, application `offer`, audited `offer.sent`);
rejecting runs `apply_offer_send_rejection` (offer `rejected`, application
`rejected`, audited `offer.send_rejected`) with no send side effect.

### `POST /recruitment/offers/{offer_id}/respond`

Both HR roles. Records the candidate's response to an already **sent** offer.
The path id is the **offer id**.

```json
{ "response": "accepted" }
```

`response` is `accepted` or `declined`. `200 OK` returns `OfferRead`.

- `accepted`: offer `accepted`, application `hired`, audited `offer.accepted`,
  then publishes `offer.accepted` to the declarative handoff rules. The seeded
  rule creates or reuses the employee record and opens an onboarding checklist.
- `declined`: offer `declined`, application `withdrawn`, audited
  `offer.declined`, then publishes `offer.declined`. No employee or checklist
  is created.
- `409` if the offer is not in `sent`.

## HR Operations (P6)

### `GET /documents`

Both HR roles. Employee documents ordered by most recently updated.

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `employee_id` | integer | none | `>= 1` |
| `doc_type` | string | none | max 80 chars |
| `status` | enum | none | `active`, `pending_approval`, `archived`, `rejected` |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `20` | `1..100` |

`200 OK`: `{ "items": [DocumentRead], "total", "page", "page_size" }`.
`DocumentRead` carries `employee_name`/`employee_code`, `doc_type`, `title`,
`file_path`, `version`, `status`, `notes`, `approval_id`, `created_at` and
`updated_at`.

### `GET /documents/{document_id}`

Both HR roles. `404` if the document does not exist.

### `POST /documents` — multipart, both HR roles

Uploads a document and **opens the `document.change` approval gate**. The file
is stored immediately, but the row is created as `pending_approval`; it becomes
`active` only when HR approves.

| Form field | Type | Rules |
|---|---|---|
| `employee_id` | integer | required, employee must exist |
| `doc_type` | string | required, 2-80 chars; spaces collapse to `_` |
| `title` | string | required, 2-200 chars |
| `notes` | string | optional, max 2000 chars |
| `file` | file | required; `.pdf` or `.txt`; max 10 MB |

`201 Created` returns the pending version plus its gate:

```json
{
  "document": { "id": 4, "version": 1, "status": "pending_approval", "...": "..." },
  "approval": { "id": 12, "action_type": "document.change", "status": "pending", "...": "..." },
  "workflow": { "id": 12, "status": "waiting_approval", "...": "..." }
}
```

`409` if a document of the same `doc_type` is already awaiting approval for the
employee. `422` if the file is missing, unsupported, empty or too large.
Approving runs `apply_document_change` (audited `document.activated`) and then
publishes `document.change` to the handoff rules; rejecting runs
`apply_document_change_rejection` (status `rejected`, audited
`document.change_rejected`) and never activates the file.

### `POST /documents/{document_id}/change` — multipart, both HR roles

Uploads a new version of an **active** document and opens the same
`document.change` gate. Form fields are `title` (optional), `notes` (optional)
and `file` (required). `201 Created` returns the new pending version; the new
row gets `version = previous + 1`. Approving archives the previous active
versions, activates the new one and audits `document.version_activated`.
`409` if the document is not active or a change is already pending.

### `POST /employees/{employee_id}/change`

Both HR roles. Proposes an employee-record change and opens the
`employee.record.change` approval gate. The endpoint never writes the record;
the proposed fields are stored on the approval payload and applied only on
approval (audited `employee.record_changed`). Rejection audits
`employee.record_change_rejected` and leaves the record untouched.

```json
{
  "designation": "Senior People Partner",
  "department_id": 2,
  "status": "active"
}
```

All fields are optional; send only the ones that change. Accepted keys:
`first_name`, `last_name`, `email`, `phone`, `department_id`, `designation`,
`manager_id`, `date_of_joining`, `status`, `address`,
`emergency_contact_name`, `emergency_contact_phone`. An empty object, or one
with only unknown keys, returns `422`. `201 Created`:

```json
{
  "employee": { "id": 2, "...": "..." },
  "approval": { "id": 13, "action_type": "employee.record.change", "status": "pending", "...": "..." },
  "workflow": { "id": 13, "status": "waiting_approval", "...": "..." }
}
```

### `GET /onboarding/checklists`

Both HR roles. Filters: `employee_id` (`>= 1`), `status`
(`not_started`, `in_progress`, `completed`), `page`, `page_size` (`1..100`).
Each checklist includes its `tasks` array and the employee name/code.

### `GET /onboarding/checklists/{checklist_id}`

Both HR roles. `404` if the checklist does not exist.

### `POST /onboarding/checklists`

Both HR roles. Creates a checklist and audits `onboarding.checklist_created`.

```json
{
  "employee_id": 2,
  "start_date": "2027-02-01",
  "tasks": [{ "title": "Sign contract", "owner": "HR", "due_date": "2027-02-01" }]
}
```

`tasks` is optional; when omitted the default contract/IT/payroll/policy
checklist is created. `201 Created` returns `OnboardingChecklistRead`.

### `PATCH /onboarding/tasks/{task_id}`

Both HR roles. Sets a task to `not_started`, `in_progress` or `completed` and
audits `onboarding.task_updated`. When every task in the checklist is
completed, the checklist becomes `completed`, audits `onboarding.completed`
and publishes `onboarding.completed` to the handoff rules. The seeded rule
creates paid leave balances for the new employee (audited
`leave.balance.initialized`). `200 OK` returns `OnboardingTaskRead`.

### `GET /handoff-rules`

Both HR roles. Returns the declarative routing table ordered by
`trigger_event`, `priority`, `id`. Filters: `trigger_event` (max 100 chars),
`active` (boolean). `200 OK`:
`{ "items": [HandoffRuleRead], "total" }` with `id`, `trigger_event`,
`condition_json`, `target_agent`, `requires_approval`, `active`, `priority`,
`description`, `created_at`, `updated_at`.

### `PATCH /handoff-rules/{rule_id}` — `hr_admin` only

Enables or disables a rule; `hr_executive` receives `403`.

```json
{ "active": false }
```

`200 OK` returns the updated `HandoffRuleRead`; `404` if the rule does not
exist. Only the `active` flag is mutable from the API. The dispatcher matches
active rules by `trigger_event` and `condition_json`, in `priority` then `id`
order, and audits `handoff.executed` with the winning `rule_id`, reason and
`target_agent`, or `handoff.no_match`/`handoff.unrouted` when nothing applies.

## Audit

### `GET /audit` — `hr_admin` only

An `hr_executive` receives `403`.

| Query parameter | Type | Default | Rules |
|---|---|---|---|
| `action` | string | none | max 100 chars, exact match |
| `entity_type` | string | none | max 64 chars |
| `entity_id` | integer | none | `>= 1` |
| `workflow_run_id` | integer | none | `>= 1` |
| `actor_user_id` | integer | none | `>= 1` |
| `page` | integer | `1` | `>= 1` |
| `page_size` | integer | `50` | `1..100` |

`200 OK`:

```json
{
  "items": [
    {
      "id": 10,
      "actor_user_id": 1,
      "actor_role": "hr_admin",
      "action": "approval.approved",
      "entity_type": "approval",
      "entity_id": 1,
      "workflow_run_id": 1,
      "details_json": { "approval_id": 1, "action_type": "document.change" },
      "ip_address": "127.0.0.1",
      "created_at": "2026-12-05T09:05:00"
    }
  ],
  "total": 1,
  "page": 1,
  "page_size": 50
}
```

Audit rows are append-only. `UPDATE` and `DELETE` are rejected by SQLite
triggers, and `details_json` is PII-masked before insertion. Audit actions
include `approval.requested`, `approval.approved`, `approval.rejected`,
`approval.edited`, `approval.applied`, `approval.apply_failed`,
`workflow.waiting_approval`, `workflow.resumed`, `workflow.completed`,
`workflow.side_effect_skipped`, `workflow.failed`, and, from P3,
`leave.request.submitted`, `leave.decision.opened`, `agent.recommendation`,
`leave.status.changed` and `attendance.marked`. P4 adds `ticket.created`,
`ticket.classified`, `ticket.auto_answered`, `ticket.assigned_for_review`,
`grievance.escalation_gate_opened`, `grievance.escalated` and
`grievance.escalation_rejected`. P5 adds `job.created`, `candidate.created`,
`candidate.screened`, `interview.scheduled`, `offer.drafted`,
`offer.send_gate_opened`, `offer.sent` and `offer.send_rejected`. P6 adds
`offer.accepted`, `offer.declined`, `document.uploaded`,
`document.version_uploaded`, `document.change_gate_opened`,
`document.activated`, `document.version_activated`,
`document.change_rejected`, `employee.change_gate_opened`,
`employee.record_changed`, `employee.record_change_rejected`,
`onboarding.checklist_created`, `onboarding.task_updated`,
`onboarding.completed`, `employee.created_from_offer`,
`leave.balance.initialized`, plus the handoff outcomes
`handoff.executed`, `handoff.blocked`, `handoff.no_action`,
`handoff.no_match`, `handoff.unrouted` and `handoff.failed`.

## Health

### `GET /health` — Public

```json
{
  "status": "ok",
  "app": "HR Workflow Automation",
  "version": "0.1.0",
  "environment": "development",
  "database": "ok"
}
```

The endpoint executes `SELECT 1` so a broken database connection returns `500`.

## Planned for later phases

P6 closes the API contract: every endpoint in the agreed contract is now
implemented and appears in the generated OpenAPI document. P7 is a
polish/evaluation phase and does not add a new agent endpoint; any extension to
`GET /dashboard/summary` for handoff metrics will be documented here first.

P6 previously planned endpoints (`/documents`, `/documents/{id}/change`,
`/onboarding/checklists`, `/onboarding/tasks/{id}`, `/handoff-rules`,
`/handoff-rules/{id}`) are implemented and documented above.

## Quick checks

```powershell
# Login
$body = '{"email":"admin@hrdemo.com","password":"HrAdmin@123"}'
curl.exe -X POST http://127.0.0.1:8000/api/v1/auth/login `
  -H "Content-Type: application/json" `
  -d $body

# Authenticated request
curl.exe http://127.0.0.1:8000/api/v1/auth/me `
  -H "Authorization: Bearer <access_token>"
```
