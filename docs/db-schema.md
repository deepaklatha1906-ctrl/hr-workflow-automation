# Database Schema

> **Status: P2 implemented, no schema change.** The initial Alembic revision
> `760bd75ba386` creates every table below plus indexes, foreign keys, enum
> check constraints and the append-only triggers on `audit_log`. P2 uses the
> existing `approvals`, `workflow_runs` and `audit_log` tables.
>
> SQLite is the application database. LangGraph checkpoints use a separate
> SQLite file (`CHECKPOINT_DB_PATH`) and are not part of this schema.

## Entity-relationship diagram

```mermaid
erDiagram
    DEPARTMENTS ||--o{ EMPLOYEES : employs
    EMPLOYEES ||--o{ EMPLOYEES : manages
    EMPLOYEES ||--o| USERS : login
    DEPARTMENTS ||--o{ JOBS : owns
    JOBS ||--o{ APPLICATIONS : receives
    CANDIDATES ||--o{ APPLICATIONS : submits
    APPLICATIONS ||--o{ INTERVIEWS : schedules
    APPLICATIONS ||--o| OFFERS : produces
    LEAVE_TYPES ||--o{ LEAVE_BALANCES : defines
    EMPLOYEES ||--o{ LEAVE_BALANCES : holds
    LEAVE_TYPES ||--o{ LEAVE_REQUESTS : classifies
    EMPLOYEES ||--o{ LEAVE_REQUESTS : requests
    EMPLOYEES ||--o{ ATTENDANCE_RECORDS : has
    EMPLOYEES ||--o{ TICKETS : raises
    EMPLOYEES ||--o{ DOCUMENTS : owns
    EMPLOYEES ||--o| ONBOARDING_CHECKLISTS : follows
    ONBOARDING_CHECKLISTS ||--o{ ONBOARDING_TASKS : contains
    WORKFLOW_RUNS ||--o{ APPROVALS : pauses_for
    APPROVALS ||--o{ OFFERS : gates
    APPROVALS ||--o{ LEAVE_REQUESTS : gates
    APPROVALS ||--o{ TICKETS : gates
    APPROVALS ||--o{ DOCUMENTS : gates
    USERS ||--o{ WORKFLOW_RUNS : starts
```

`HANDOFF_RULES` and `AUDIT_LOG` are intentionally standalone: routing rules are
configuration, and the audit trail has no foreign keys so historical rows never
change when business rows are deleted.

## Conventions

- All tables use an integer surrogate primary key `id`.
- Business tables inherit `created_at` and `updated_at` (`DateTime(timezone=True)`,
  server default `CURRENT_TIMESTAMP`).
- Enums are stored as `VARCHAR(32)` with a generated `CHECK` constraint; the
  database stores the lowercase string value, while Python exposes an enum.
- Foreign keys are named `fk_<table>_<column>_<referred_table>` by the SQLAlchemy
  naming convention. SQLite enforces them through `PRAGMA foreign_keys=ON`.
- Monetary values use `NUMERIC(12,2)`; leave days use `NUMERIC(5,1)` or
  `NUMERIC(6,1)`.

## Data dictionary

### Identity and organisation

#### `users`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `email` | varchar(255) | unique, indexed, not null |
| `hashed_password` | varchar(255) | bcrypt hash, not null |
| `full_name` | varchar(150) | not null |
| `role` | enum `user_role` | `hr_admin`, `hr_executive`; indexed |
| `is_active` | boolean | default `true` |
| `employee_id` | integer | FK `employees.id` `ON DELETE SET NULL`, unique, nullable |
| `last_login_at` | datetime | nullable |
| `created_at`, `updated_at` | datetime | not null |

#### `departments`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `name` | varchar(100) | unique, not null |
| `code` | varchar(20) | unique, indexed, not null |
| `description` | text | nullable |

#### `employees`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `employee_code` | varchar(30) | unique, indexed, not null |
| `first_name`, `last_name` | varchar(80) | not null; `full_name` is a Python property |
| `email` | varchar(255) | unique, indexed, not null |
| `phone` | varchar(30) | nullable |
| `department_id` | integer | FK `departments.id` `ON DELETE RESTRICT`, indexed |
| `designation` | varchar(120) | not null |
| `manager_id` | integer | self-FK `employees.id` `ON DELETE SET NULL`, indexed |
| `date_of_joining` | date | not null |
| `status` | enum `employment_status` | `active`, `probation`, `on_leave`, `terminated` |
| `address` | text | nullable |
| `emergency_contact_name` | varchar(150) | nullable |
| `emergency_contact_phone` | varchar(30) | nullable |

### Recruitment

#### `jobs`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `title` | varchar(150) | indexed, not null |
| `department_id` | integer | FK `departments.id` `ON DELETE RESTRICT` |
| `description`, `requirements` | text | not null |
| `openings` | integer | default `1` |
| `status` | enum `job_status` | `draft`, `open`, `on_hold`, `closed`; indexed |
| `created_by_user_id` | integer | FK `users.id` `ON DELETE SET NULL`, nullable |

#### `candidates`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `full_name` | varchar(150) | indexed, not null |
| `email` | varchar(255) | unique, indexed, not null |
| `phone` | varchar(30) | nullable |
| `resume_path` | varchar(500) | nullable |
| `source` | varchar(80) | nullable |

#### `applications`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `job_id` | integer | FK `jobs.id` `ON DELETE CASCADE`, indexed |
| `candidate_id` | integer | FK `candidates.id` `ON DELETE CASCADE`, indexed |
| `status` | enum `application_status` | `applied`, `screening`, `shortlisted`, `interview`, `offer`, `hired`, `rejected`, `withdrawn` |
| `ai_score` | float | nullable |
| `score_breakdown` | JSON | nullable; rubric components |
| `screening_reasoning` | text | nullable |
| `applied_at` | datetime | server default `CURRENT_TIMESTAMP` |

Unique: `(job_id, candidate_id)`.

#### `interviews`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `application_id` | integer | FK `applications.id` `ON DELETE CASCADE`, indexed |
| `scheduled_at` | datetime | not null |
| `mode` | varchar(40) | default `video` |
| `interviewer_name` | varchar(150) | not null |
| `status` | enum `interview_status` | `scheduled`, `completed`, `cancelled`, `no_show` |
| `feedback` | text | nullable |

#### `offers`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `application_id` | integer | FK `applications.id` `ON DELETE CASCADE`, unique, indexed |
| `ctc` | numeric(12,2) | not null |
| `joining_date` | date | not null |
| `status` | enum `offer_status` | `draft`, `pending_approval`, `approved`, `sent`, `accepted`, `declined`, `rejected`, `expired` |
| `draft_text` | text | nullable |
| `approval_id` | integer | FK `approvals.id` `ON DELETE SET NULL`, nullable |

### Attendance and leave

#### `leave_types`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `name` | varchar(80) | unique, not null |
| `code` | varchar(20) | unique, indexed, not null |
| `annual_quota` | integer | default `0` |
| `paid` | boolean | default `true` |
| `requires_approval` | boolean | default `true` |
| `active` | boolean | default `true` |

#### `leave_balances`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `employee_id` | integer | FK `employees.id` `ON DELETE CASCADE`, indexed |
| `leave_type_id` | integer | FK `leave_types.id` `ON DELETE RESTRICT`, indexed |
| `year` | integer | indexed |
| `entitled`, `used`, `remaining` | numeric(6,1) | not null |

Unique: `(employee_id, leave_type_id, year)`.

#### `leave_requests`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `employee_id` | integer | FK `employees.id` `ON DELETE CASCADE`, indexed |
| `leave_type_id` | integer | FK `leave_types.id` `ON DELETE RESTRICT`, indexed |
| `start_date`, `end_date` | date | indexed |
| `days` | numeric(5,1) | not null |
| `reason` | text | not null |
| `status` | enum `leave_request_status` | `pending`, `approved`, `rejected`, `cancelled` |
| `approver_id` | integer | FK `users.id` `ON DELETE SET NULL`, nullable |
| `approval_id` | integer | FK `approvals.id` `ON DELETE SET NULL`, nullable |

#### `attendance_records`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `employee_id` | integer | FK `employees.id` `ON DELETE CASCADE`, indexed |
| `date` | date | indexed |
| `check_in`, `check_out` | time | nullable |
| `status` | enum `attendance_status` | `present`, `absent`, `late`, `half_day`, `on_leave`, `holiday`, `remote` |
| `source` | varchar(40) | default `manual` |
| `notes` | varchar(500) | nullable |

Unique: `(employee_id, date)`.

### Employee relations and documents

#### `tickets`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `employee_id` | integer | FK `employees.id` `ON DELETE CASCADE`, indexed |
| `category` | enum `ticket_category` | `helpdesk`, `grievance`, `request` |
| `subject` | varchar(200) | not null |
| `description` | text | not null; may contain PII |
| `severity` | enum `ticket_severity` | `low`, `medium`, `high` |
| `status` | enum `ticket_status` | `open`, `in_progress`, `waiting_approval`, `escalated`, `resolved`, `closed` |
| `assigned_to_user_id` | integer | FK `users.id` `ON DELETE SET NULL`, nullable |
| `resolution` | text | nullable |
| `approval_id` | integer | FK `approvals.id` `ON DELETE SET NULL`, nullable |

#### `documents`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `employee_id` | integer | FK `employees.id` `ON DELETE CASCADE`, indexed |
| `doc_type` | varchar(80) | indexed |
| `title` | varchar(200) | not null |
| `file_path` | varchar(500) | not null |
| `version` | integer | default `1` |
| `status` | enum `document_status` | `active`, `pending_approval`, `archived`, `rejected` |
| `notes` | text | nullable |
| `uploaded_by_user_id` | integer | FK `users.id` `ON DELETE SET NULL`, nullable |
| `approval_id` | integer | FK `approvals.id` `ON DELETE SET NULL`, nullable |

Unique: `(employee_id, doc_type, version)`.

Every upload inserts the next version with status `pending_approval`; the
`document.change` approval handler archives earlier `active` rows for the same
`(employee_id, doc_type)` and activates the new one. Rejection leaves it
`rejected`; no row is deleted, so the version history is preserved.

#### `onboarding_checklists`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `employee_id` | integer | FK `employees.id` `ON DELETE CASCADE`, unique, indexed |
| `start_date` | date | not null |
| `status` | enum `onboarding_status` | `not_started`, `in_progress`, `completed` |
| `completed_at` | datetime | nullable |

#### `onboarding_tasks`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `checklist_id` | integer | FK `onboarding_checklists.id` `ON DELETE CASCADE`, indexed |
| `title` | varchar(200) | not null |
| `owner` | varchar(100) | not null |
| `due_date` | date | nullable |
| `status` | enum `onboarding_task_status` | `not_started`, `in_progress`, `completed` |
| `completed_at` | datetime | nullable |

### Workflow, approvals and governance

#### `workflow_runs`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `thread_id` | varchar(64) | unique, indexed, not null |
| `workflow_type` | varchar(64) | indexed |
| `status` | enum `workflow_status` | `running`, `waiting_approval`, `completed`, `failed`, `cancelled` |
| `current_node` | varchar(80) | nullable |
| `state_json` | JSON | nullable; read-model snapshot |
| `completed_at` | datetime | nullable |
| `created_by_user_id` | integer | FK `users.id` `ON DELETE SET NULL`, nullable |

#### `approvals`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `workflow_run_id` | integer | FK `workflow_runs.id` `ON DELETE CASCADE`, indexed |
| `action_type` | varchar(64) | indexed; e.g. `offer.send`, `leave.decision`, `grievance.escalate`, `document.change` |
| `entity_type` | varchar(64) | nullable |
| `entity_id` | integer | nullable |
| `payload_json` | JSON | not null; proposed action |
| `edited_payload_json` | JSON | nullable; HR edit |
| `status` | enum `approval_status` | `pending`, `approved`, `rejected`, `edited` |
| `requested_by_agent` | varchar(64) | not null |
| `requested_by_user_id` | integer | FK `users.id` `ON DELETE SET NULL`, nullable |
| `decided_by` | integer | FK `users.id` `ON DELETE SET NULL`, nullable |
| `decided_at` | datetime | nullable |
| `comment` | text | nullable |

`effective_payload` returns `edited_payload_json` when present, otherwise
`payload_json`.

#### `handoff_rules`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `trigger_event` | varchar(100) | indexed, not null |
| `condition_json` | JSON | not null, default `{}` |
| `target_agent` | varchar(64) | not null |
| `requires_approval` | boolean | default `false` |
| `active` | boolean | default `true`, indexed |
| `priority` | integer | default `100`; lower runs first |
| `description` | text | nullable |

This is the **only** source of cross-agent routing. The LLM never chooses a
target agent. The seed installs 12 rules covering `offer.send.requested`,
`offer.accepted`, `offer.declined`, `offer.rejected`, `leave.decision`,
`leave.approved`, `leave.rejected`, `grievance.escalate`, `grievance.low`,
`onboarding.completed`, `document.change` and `employee.record.change`.

#### `audit_log`

| Column | Type | Constraints / notes |
|---|---|---|
| `id` | integer | PK |
| `actor_user_id` | integer | nullable, indexed; intentionally not an FK |
| `actor_role` | varchar(32) | nullable |
| `action` | varchar(100) | indexed, not null |
| `entity_type` | varchar(64) | nullable, indexed |
| `entity_id` | integer | nullable |
| `workflow_run_id` | integer | nullable, indexed |
| `details_json` | JSON | nullable; PII-masked |
| `ip_address` | varchar(45) | nullable |
| `created_at` | datetime | server default `CURRENT_TIMESTAMP`, indexed |

Append-only enforcement:

```sql
CREATE TRIGGER trg_audit_log_no_update
BEFORE UPDATE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;

CREATE TRIGGER trg_audit_log_no_delete
BEFORE DELETE ON audit_log
BEGIN
    SELECT RAISE(ABORT, 'audit_log is append-only');
END;
```

The same triggers are created by `Base.metadata.create_all` for tests and by the
initial migration for real databases. `app.audit.service.record_audit` normalises
JSON values and masks details before insertion. P2 writes approval, gated-action
and workflow events (`approval.requested`, `approval.approved`,
`approval.rejected`, `approval.edited`, `approval.applied`,
`approval.apply_failed`, `workflow.waiting_approval`, `workflow.resumed`,
`workflow.completed`, `workflow.side_effect_skipped`, `workflow.failed`) through
the same helper.

The `approval.applied` audit row is also the idempotency marker for a gated side
effect: the engine refuses to apply the same approval twice.

## Migrations and seed

Run from `backend/`:

```powershell
alembic upgrade head
python -m app.seed.seed
```

- The seed creates 5 departments, 30 employees, 2 login accounts, 5 leave types,
  90 leave balances, 10 jobs, 40 candidates/applications, interviews, offers,
  1,320 attendance rows, leave requests with historical approvals/audit rows,
  20 tickets, 60 documents, 3 onboarding checklists and 12 handoff rules.
- `python -m app.seed.seed --reset` clears demo business data in FK-safe order
  and reseeds it. **The audit log is preserved.**
- To wipe everything, stop the API, delete `backend/data/hr_workflow.db`, then
  run `alembic upgrade head` and `python -m app.seed.seed` again.

## Rollback notes

```powershell
alembic downgrade -1      # drops all P1 tables, indexes and audit triggers
alembic upgrade head      # recreate
python -m app.seed.seed   # reseed
```

`alembic downgrade` destroys data. In development, deleting the SQLite file is
usually simpler and has the same effect. Never disable the audit triggers to
"fix" a delete: archive a new audit row instead.
