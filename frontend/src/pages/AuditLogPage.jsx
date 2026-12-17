import { useMemo, useState } from "react";

import { auditApi } from "../api/endpoints";
import DataTable from "../components/DataTable";
import EmptyState from "../components/EmptyState";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../hooks/useAuth";
import { errorMessage, formatDateTime, titleCase } from "../lib/format";

const PAGE_SIZE = 25;

const SUGGESTED_ACTIONS = [
  "approval.requested",
  "approval.decided",
  "approval.applied",
  "approval.rejected",
  "handoff.executed",
  "handoff.blocked",
  "handoff.unrouted",
  "document.activated",
  "document.change_rejected",
  "employee.record_changed",
  "offer.sent",
  "offer.responded",
  "leave.decided",
  "grievance.escalated",
  "auth.login.succeeded",
  "auth.login.failed",
];

function emptyFilters() {
  return {
    action: "",
    entity_type: "",
    entity_id: "",
    workflow_run_id: "",
    actor_user_id: "",
  };
}

function toParams(filters, page) {
  const params = { page, page_size: PAGE_SIZE };
  for (const [key, value] of Object.entries(filters)) {
    if (value !== "" && value !== null && value !== undefined) {
      params[key] = value;
    }
  }
  return params;
}

function DetailsCell({ row, expanded, onToggle }) {
  const details = row.details_json;
  if (!details || !Object.keys(details).length) {
    return <span className="text-xs text-slate-400">—</span>;
  }
  return (
    <div className="min-w-[220px]">
      <button
        type="button"
        onClick={() => onToggle(row.id)}
        className="text-xs font-semibold text-brand-700 hover:text-brand-900"
      >
        {expanded ? "Hide details" : "Show details"}
      </button>
      {expanded ? (
        <pre className="mt-1 max-h-56 overflow-auto rounded bg-slate-900 px-3 py-2 text-[11px] leading-relaxed text-slate-100">
          {JSON.stringify(details, null, 2)}
        </pre>
      ) : null}
    </div>
  );
}

export default function AuditLogPage() {
  const { user } = useAuth();
  const [draft, setDraft] = useState(emptyFilters);
  const [filters, setFilters] = useState(emptyFilters);
  const [page, setPage] = useState(1);
  const [expandedId, setExpandedId] = useState(null);
  const isAdmin = user?.role === "hr_admin";

  const audit = useApi(
    () => auditApi.list(toParams(filters, page)),
    [filters, page],
    { immediate: isAdmin },
  );

  const set = (key, value) =>
    setDraft((current) => ({ ...current, [key]: value }));

  const applyFilters = (event) => {
    event?.preventDefault?.();
    setPage(1);
    setFilters({ ...draft });
  };

  const resetFilters = () => {
    setDraft(emptyFilters());
    setFilters(emptyFilters());
    setPage(1);
  };

  const items = audit.data?.items || [];
  const total = audit.data?.total || 0;
  const pageCount = Math.max(1, Math.ceil(total / PAGE_SIZE));

  const columns = useMemo(
    () => [
      {
        key: "created_at",
        header: "When",
        className: "w-44 whitespace-nowrap",
        render: (row) => formatDateTime(row.created_at),
      },
      {
        key: "action",
        header: "Action",
        className: "min-w-[190px]",
        render: (row) => (
          <span className="font-mono text-xs text-slate-800">{row.action}</span>
        ),
      },
      {
        key: "entity",
        header: "Entity",
        className: "min-w-[120px]",
        render: (row) =>
          row.entity_type ? (
            <span className="text-sm">
              {row.entity_type}
              {row.entity_id !== null ? (
                <span className="font-mono text-xs text-slate-500">
                  {" "}
                  #{row.entity_id}
                </span>
              ) : null}
            </span>
          ) : (
            <span className="text-xs text-slate-400">—</span>
          ),
      },
      {
        key: "actor",
        header: "Actor",
        className: "w-36",
        render: (row) =>
          row.actor_user_id ? (
            <div>
              <p className="text-sm">User #{row.actor_user_id}</p>
              <p className="text-xs text-slate-500">
                {row.actor_role ? titleCase(row.actor_role) : "system"}
              </p>
            </div>
          ) : (
            <span className="text-xs text-slate-400">system</span>
          ),
      },
      {
        key: "workflow_run_id",
        header: "Run",
        className: "w-20",
        render: (row) =>
          row.workflow_run_id ? (
            <span className="font-mono text-xs">#{row.workflow_run_id}</span>
          ) : (
            <span className="text-xs text-slate-400">—</span>
          ),
      },
      {
        key: "details",
        header: "Details",
        render: (row) => (
          <DetailsCell
            row={row}
            expanded={expandedId === row.id}
            onToggle={(id) => setExpandedId((current) => (current === id ? null : id))}
          />
        ),
      },
    ],
    [expandedId],
  );

  if (!isAdmin) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Audit Trail"
          title="Audit Log"
          description="The append-only, PII-masked record of every action, decision and cross-agent handoff."
        />
        <EmptyState
          title="HR administrator access required"
          description="The full audit trail is restricted to the HR Admin role. You are signed in as an HR Executive; approval and workflow screens still show your own actions."
        />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Audit Trail"
        title="Audit Log"
        description="The append-only, PII-masked record of every action, decision and cross-agent handoff. Rows are ordered newest first and can be filtered by action, entity, workflow run or actor."
      />

      <section className="card">
        <form onSubmit={applyFilters} className="space-y-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            <div>
              <label className="label" htmlFor="audit-action">
                Action
              </label>
              <input
                id="audit-action"
                className="input"
                list="audit-action-options"
                placeholder="e.g., handoff.executed"
                value={draft.action}
                onChange={(event) => set("action", event.target.value)}
              />
              <datalist id="audit-action-options">
                {SUGGESTED_ACTIONS.map((action) => (
                  <option key={action} value={action} />
                ))}
              </datalist>
            </div>
            <div>
              <label className="label" htmlFor="audit-entity-type">
                Entity type
              </label>
              <input
                id="audit-entity-type"
                className="input"
                placeholder="e.g., ticket, offer, document"
                value={draft.entity_type}
                onChange={(event) => set("entity_type", event.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="audit-entity-id">
                Entity id
              </label>
              <input
                id="audit-entity-id"
                className="input"
                type="number"
                min="1"
                value={draft.entity_id}
                onChange={(event) => set("entity_id", event.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="audit-run">
                Workflow run id
              </label>
              <input
                id="audit-run"
                className="input"
                type="number"
                min="1"
                value={draft.workflow_run_id}
                onChange={(event) => set("workflow_run_id", event.target.value)}
              />
            </div>
            <div>
              <label className="label" htmlFor="audit-actor">
                Actor user id
              </label>
              <input
                id="audit-actor"
                className="input"
                type="number"
                min="1"
                value={draft.actor_user_id}
                onChange={(event) => set("actor_user_id", event.target.value)}
              />
            </div>
            <div className="flex items-end gap-2">
              <button type="submit" className="btn-primary">
                Apply filters
              </button>
              <button type="button" className="btn-secondary" onClick={resetFilters}>
                Reset
              </button>
            </div>
          </div>
        </form>
      </section>

      <section className="card">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Audit entries</h2>
            <p className="text-xs text-slate-500">
              {total.toLocaleString()} row{total === 1 ? "" : "s"} · page {page} of{" "}
              {pageCount}
            </p>
          </div>
          <button type="button" className="btn-ghost text-xs" onClick={audit.reload}>
            Refresh
          </button>
        </div>

        {audit.loading && !items.length ? (
          <LoadingSpinner label="Loading the audit trail…" />
        ) : audit.error ? (
          <EmptyState
            title="Could not load the audit trail"
            description={errorMessage(audit.error)}
          />
        ) : (
          <DataTable
            columns={columns}
            rows={items}
            emptyTitle="No audit entries match these filters"
            emptyDescription="Clear the filters or perform an action in another screen."
          />
        )}

        <div className="mt-4 flex items-center justify-between gap-2">
          <button
            type="button"
            className="btn-secondary text-xs"
            onClick={() => setPage((value) => Math.max(1, value - 1))}
            disabled={page <= 1 || audit.loading}
          >
            Previous
          </button>
          <span className="text-xs text-slate-500">
            Page {page} of {pageCount}
          </span>
          <button
            type="button"
            className="btn-secondary text-xs"
            onClick={() => setPage((value) => Math.min(pageCount, value + 1))}
            disabled={page >= pageCount || audit.loading}
          >
            Next
          </button>
        </div>
      </section>
    </div>
  );
}
