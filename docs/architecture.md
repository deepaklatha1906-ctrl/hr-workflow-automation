# Architecture

> Status: P7 implemented (P2 platform plus all four agents, their React UI
> slices, the offline evaluation harness and Docker deployment). HR Operations
> adds employee records, versioned documents and onboarding checklists; the
> declarative `handoff_rules` table now drives every cross-agent handoff.
>
> The leave workflow is the reference vertical slice: the agent validates rules
> deterministically, the LLM (when configured) only drafts the rationale, and no
> balance, leave status or attendance row changes until HR approves. The
> Employee Relations slice adds local policy RAG and a second gated action
> (`grievance.escalate`) on the same approval engine. The Recruitment slice adds
> local resume parsing, a deterministic screening rubric and a third gated
> action (`offer.send`). P6 adds a fourth and fifth gate
> (`document.change`, `employee.record.change`) plus the rule-driven handoff
> evaluator that links the agents.

## 1. High-level diagram

```mermaid
flowchart TB
    subgraph Client["React + Vite + Tailwind"]
        UI["Dashboard - Agent pages - Approvals inbox - Workflow timeline - Audit log"]
    end

    subgraph API["FastAPI"]
        AUTH["JWT auth + RBAC"]
        ROUTES["REST API /api/v1"]
    end

    subgraph Core["Orchestration core"]
        ORCH["LangGraph orchestrator<br/>declarative handoff rules"]
        CP["SQLite checkpointer<br/>interrupt / resume"]
        GATE["Approval engine<br/>gated side effects"]
        AUDIT["Append-only audit log<br/>PII masking"]
    end

    subgraph Agents["Specialist agents (structured JSON)"]
        REC["Recruitment"]
        OPS["HR Operations"]
        LEAVE["Attendance and Leave"]
        ER["Employee Relations"]
    end

    subgraph Infra["Local / free services"]
        DB[("SQLite")]
        CHROMA[("Chroma + MiniLM")]
        LLM["LLM gateway<br/>OpenRouter free models then Ollama"]
    end

    UI --> AUTH
    AUTH --> ROUTES
    ROUTES --> ORCH
    ORCH <--> CP
    ORCH --> GATE
    ORCH --> REC
    ORCH --> OPS
    ORCH --> LEAVE
    ORCH --> ER
    GATE --> AUDIT
    REC --> LLM
    OPS --> LLM
    LEAVE --> LLM
    ER --> LLM
    ER --> CHROMA
    ROUTES --> DB
    AUDIT --> DB
    CP --> DB
```

## 2. Design principles

1. **Agents propose, the orchestrator disposes.** Every agent returns a Pydantic
   validated JSON object. No agent writes a gated side effect directly.
2. **Declarative handoffs.** A seeded `handoff_rules` table maps trigger event +
   condition to target agent and `requires_approval`. LangGraph follows the
   table; the LLM never decides routing.
3. **Human gate before sensitive actions.** Offers, leave decisions, grievance
   escalation and document/record changes always create an approval request.
4. **Checkpointed workflows.** LangGraph interrupts at approval gates and resumes
   from persisted state after HR approves, rejects or edits.
5. **Immutable audit trail.** Every agent decision, handoff and approval is
   appended to `audit_log`; application code never updates or deletes rows.
6. **PII-safe logs.** Emails, phone numbers and national IDs are masked before
   logging or writing audit details.
7. **Zero cost.** Local embeddings, SQLite, Chroma, and OpenRouter free-tier
   models with ordered fallbacks; Ollama is an optional local fallback.

## 3. Request flow (example: leave request)

```mermaid
sequenceDiagram
    participant E as Employee
    participant UI as React UI
    participant API as FastAPI
    participant O as Orchestrator
    participant L as Leave Agent
    participant A as Approval Engine
    participant H as HR User

    E->>UI: Submit leave request
    UI->>API: POST /leave/requests
    API->>O: start workflow
    O->>L: validate + draft decision
    L-->>O: structured proposal
    O->>A: create approval (gated)
    A-->>UI: pending approval + timeline
    H->>UI: Edit then approve
    UI->>API: POST /approvals/{id}/edit-approve
    API->>O: resume(thread_id, decision)
    O->>L: apply approved decision
    L->>API: update leave + attendance
    O->>API: write audit + handoff log
```

## 3a. P3 leave slice — implementation notes

- **Deterministic first.** `AttendanceLeaveAgent` checks dates, balance presence,
  sufficiency and overlap itself. The recommendation is a validated
  `LeaveRecommendation`; `recommended_status` is derived from those checks, not
  from the model.
- **LLM is optional and narrow.** `app/llm` wraps OpenRouter free models with an
  ordered fallback list, retry/backoff and Pydantic validation of
  `LLMRationale`. With no key (or on repeated failure) the agent keeps its
  rule-based rationale and sets `rationale_source: "rules"`. The LLM can never
  approve, reject or apply anything.
- **One approval, applied once.** Submission creates the leave row, the agent
  audit event, the `leave.decision` approval and a paused workflow. The
  `approval.applied` audit row is the idempotency marker, so a resumed or
  replayed workflow cannot deduct a balance twice.
- **Approval vs rejection paths.** Approving (or edit-approving) runs
  `apply_leave_decision`, which changes the request status, deducts the balance
  and may write attendance. Rejecting runs a separate `apply_leave_rejection`
  callback that only records the rejected status and audit event — the approved
  handler never executes.
- **Frontend.** The React slice (Vite + Tailwind) calls the same REST contract:
  login → dashboard → leave/attendance → approval inbox → workflow timeline.
  Pages never call the LLM or the database directly.

## 3b. P4 Employee Relations slice — implementation notes

- **Local RAG, zero external calls.** `python -m app.seed.seed` generates five
  policy PDFs with `reportlab`, extracts text with `pypdf`, chunks with section
  metadata and embeds into a persistent Chroma collection using Chroma's ONNX
  `all-MiniLM-L6-v2` function. Tests ingest into an isolated temporary Chroma
  directory and reuse the same real embeddings.
- **Grounded or silent.** `/policies/ask` drops chunks whose cosine similarity is
  below `RAG_MIN_SIMILARITY` (default `0.2`). If nothing clears the cutoff the
  answer says no relevant policy was found and `grounded` is `false`.
- **Deterministic classification first.** Severity/category come from keyword
  rules; the LLM can only contribute a rationale when configured, and the
  classification is still a validated `GrievanceClassification`.
- **Routing.** LOW → policy auto-answer + `resolved`; MEDIUM → `in_progress` for
  review; HIGH → `grievance.escalate` approval + `waiting_approval`. Escalation
  runs only in `apply_grievance_escalation` after HR approval; rejection uses a
  separate callback that resolves the ticket with no escalation side effect.
- **Frontend.** The Employee Relations page lists/creates tickets, runs
  classification, opens the escalation gate and offers policy Q&A with citation
  display, calling only the REST API.

## 3c. P5 Recruitment slice — implementation notes

- **Local resume parsing.** `POST /recruitment/candidates` accepts
  `multipart/form-data` with either a PDF/TXT `resume_file` or `resume_text`.
  PDFs are extracted locally with `pypdf`; only normalised text is stored under
  `backend/data/resumes/` (`RESUME_DIR`). No external parsing service is used.
- **Deterministic rubric first.** `app/services/scoring.py` scores skills
  overlap (45%), experience (25%), education (15%) and communication signals
  (15%), then maps the weighted score to `shortlist` (>= 75), `review` (>= 50) or
  `reject`. The recommendation and score are validated `ScreeningResult` fields
  produced by rules, not by the model.
- **LLM is optional and narrow.** `RecruitmentAgent` may ask the LLM to rewrite
  `reasoning`/`confidence` (`LLMScreeningRationale`); the score, breakdown,
  matched/missing skills and recommendation are never taken from the model.
- **Drafting is automatic, sending is gated.** `POST /recruitment/offers/{id}/draft`
  (application id) creates or updates the single draft offer and regenerates the
  letter text, audited as `offer.drafted`. `POST /recruitment/offers/{offer_id}/send`
  only opens (or reuses) the `offer.send` approval gate and moves the offer to
  `pending_approval`.
- **Applied exactly once.** Approving the gate runs `apply_offer_send` (offer
  `sent`, application `offer`, audited `offer.sent`), guarded by the
  `approval.applied` marker. Rejecting runs `apply_offer_send_rejection` (offer
  and application `rejected`, audited `offer.send_rejected`) with no send side
  effect.
- **Frontend.** The Recruitment page manages jobs, candidate intake with resume
  upload, screening results, interview scheduling, offer drafting and the gated
  send flow (deep-linking to the approval inbox), calling only the REST API.

## 3d. P6 HR Operations slice and declarative handoffs

- **Document versions are gated.** `POST /documents` and
  `POST /documents/{id}/change` store the PDF/TXT under `DOCUMENT_DIR`,
  create the row as `pending_approval` and open a `document.change` approval.
  Approval archives the previous active version and activates the new one; the
  rejection callback marks it `rejected` and never activates the file.
- **Employee records are gated.** `POST /employees/{id}/change` stores the
  proposed field set on the approval payload. `apply_employee_record_change`
  writes it only after approval; rejection leaves the record untouched.
- **Onboarding handoff.** Accepting an offer publishes `offer.accepted`; the
  seeded rule creates/reuses the employee and opens a checklist. Completing the
  checklist publishes `onboarding.completed`, which initialises paid leave
  balances through the same rule engine.
- **Rules, not the model, choose the target.** `app/orchestrator/rules.py`
  evaluates `condition_json` (plain equality, `in`, `not_in`, `gte`/`gt`/`lte`/
  `lt`, `contains`) and sorts by priority then id. `app/orchestrator/handoff.py`
  executes the winning rule's action and audits `handoff.executed` with the
  `rule_id`, reason and `target_agent`; unmatched events audit
  `handoff.no_match`/`handoff.unrouted`. Every event is still published even
  when no rule is seeded, so the trail explains why nothing happened.
- **Existing inline effects stay.** Leave decisions keep applying the balance
  and attendance inline (the P3 contract) and then publish
  `leave.approved`/`leave.rejected` for routing/audit visibility. P5 offer
  sending and P4 grievance escalation likewise publish their events after the
  gated side effect.
- **Frontend.** The HR Operations page manages documents, checklists and
  employee-change proposals; the Handoff Rules page is a live view of the table
  with admin-only enable/disable; the Audit Log page is an HR-admin-only,
  filterable view of the append-only trail.
- **Agent boundary.** `app/agents/hr_ops.py` is the deterministic HR Operations
  agent; the documents, employee-change and onboarding endpoints call it rather
  than services directly. It never consults an LLM because every record or
  document write is a human decision. The three LLM-using agents load their
  system prompt from `app/agents/prompts/*.txt` through
  `app.agents.prompts.load_prompt`.

## 4. Agent responsibilities

| Agent | Owns | Gated actions |
|---|---|---|
| Recruitment | manpower requests, JD, screening, interview scheduling, offer drafts | send offer |
| HR Operations | employee records, onboarding checklists, documents | any record/document change |
| Attendance & Leave | attendance, leave requests, balances, routing | approve/reject leave |
| Employee Relations | helpdesk, policy RAG Q&A, grievance classification/routing | escalate grievance |

## 4a. Evaluation architecture

The P7 evaluation package (`backend/eval/`) is offline and deterministic:

- `metrics.py` provides accuracy, macro-F1, precision@K/recall@K and MAE.
- `judge.py` judges policy Q&A, grievance classification and screening against
  labelled expectations (source document and keywords for policy Q&A).
- `run_eval.py` loads `eval/scenarios/*.jsonl`, runs the suites and writes
  JSON/CSV/Markdown artifacts to `eval/results/`.

Suites: screening (10), grievance classification (10), policy Q&A (10),
approval gating (10) and end-to-end handoffs (7). Policy Q&A regenerates the
policy PDFs and ingests them into a dedicated `hr_policies_eval` Chroma
collection; `--skip-rag` skips it.

## 5. Planned folder map

See the repository tree in `README.md` and the phase plan in
`docs/phase-plan.md`.
