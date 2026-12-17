import { useEffect, useMemo, useState } from "react";

import {
  employeesApi,
  policiesApi,
  ticketsApi,
} from "../api/endpoints";
import ConfirmDialog from "../components/ConfirmDialog";
import DataTable from "../components/DataTable";
import EmptyState from "../components/EmptyState";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import StatusBadge from "../components/StatusBadge";
import { useApi } from "../hooks/useApi";
import {
  TICKET_CATEGORIES,
  TICKET_SEVERITIES,
  TICKET_STATUSES,
  TICKET_STATUS_STYLES,
  TICKET_SEVERITY_STYLES,
  TICKET_CATEGORY_LABELS,
  TICKET_SEVERITY_LABELS,
} from "../lib/constants";
import {
  daysAgoISO,
  errorMessage,
  formatDate,
  formatDateTime,
  titleCase,
  todayISO,
} from "../lib/format";

const CATEGORY_OPTIONS = TICKET_CATEGORIES.map((v) => ({
  value: v,
  label: TICKET_CATEGORY_LABELS[v] || titleCase(v),
}));
const SEVERITY_OPTIONS = TICKET_SEVERITIES.map((v) => ({
  value: v,
  label: TICKET_SEVERITY_LABELS[v] || titleCase(v),
}));
const STATUS_OPTIONS = TICKET_STATUSES.map((v) => ({
  value: v,
  label: titleCase(v.replace("_", " ")),
}));

function TicketForm({ onClose, onSubmit, initial = {}, editing = false, employees = [] }) {
  const [form, setForm] = useState({
    employee_id: "",
    category: "grievance",
    subject: "",
    description: "",
    severity: "medium",
    ...initial,
  });
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);

  const validate = () => {
    const newErrors = {};
    if (!form.employee_id) newErrors.employee_id = "Employee is required";
    if (!form.subject.trim()) newErrors.subject = "Subject is required";
    if (!form.description.trim()) newErrors.description = "Description is required";
    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!validate()) return;
    setSubmitting(true);
    try {
      await onSubmit({
        employee_id: Number(form.employee_id),
        category: form.category,
        subject: form.subject.trim(),
        description: form.description.trim(),
        severity: form.severity,
      });
      onClose();
    } catch (err) {
      setErrors({ submit: errorMessage(err) });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      <div>
        <label className="block text-sm font-medium text-slate-700 mb-1">
          Employee <span className="text-rose-500">*</span>
        </label>
        <select
          value={form.employee_id}
          onChange={(e) => setForm({ ...form, employee_id: e.target.value })}
          className={`w-full rounded-lg border px-3 py-2 text-sm ${
            errors.employee_id ? "border-rose-500" : "border-slate-300"
          } focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20`}
          required
        >
          <option value="">Select employee…</option>
          {employees?.map((emp) => (
            <option key={emp.id} value={emp.id}>
              {emp.employee_code} — {emp.first_name} {emp.last_name}
            </option>
          ))}
        </select>
        {errors.employee_id && <p className="mt-1 text-sm text-rose-600">{errors.employee_id}</p>}
      </div>

      <div>
        <label className="block text-sm font-medium text-slate-700 mb-1">
          Category <span className="text-rose-500">*</span>
        </label>
        <select
          value={form.category}
          onChange={(e) => setForm({ ...form, category: e.target.value })}
          className={`w-full rounded-lg border px-3 py-2 text-sm ${
            "border-slate-300 focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
          }`}
          required
        >
          {CATEGORY_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label className="block text-sm font-medium text-slate-700 mb-1">
          Severity <span className="text-rose-500">*</span>
        </label>
        <select
          value={form.severity}
          onChange={(e) => setForm({ ...form, severity: e.target.value })}
          className={`w-full rounded-lg border px-3 py-2 text-sm ${
            "border-slate-300 focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
          }`}
          required
        >
          {SEVERITY_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
      </div>

      <div>
        <label className="block text-sm font-medium text-slate-700 mb-1">
          Subject <span className="text-rose-500">*</span>
        </label>
        <input
          type="text"
          value={form.subject}
          onChange={(e) => setForm({ ...form, subject: e.target.value })}
          className={`w-full rounded-lg border px-3 py-2 text-sm ${
            errors.subject ? "border-rose-500" : "border-slate-300"
          } focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20`}
          placeholder="Brief summary of the issue"
          required
        />
        {errors.subject && <p className="mt-1 text-sm text-rose-600">{errors.subject}</p>}
      </div>

      <div>
        <label className="block text-sm font-medium text-slate-700 mb-1">
          Description <span className="text-rose-500">*</span>
        </label>
        <textarea
          value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })}
          rows={4}
          className={`w-full rounded-lg border px-3 py-2 text-sm ${
            errors.description ? "border-rose-500" : "border-slate-300"
          } focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20`}
          placeholder="Describe the issue, concern, or request in detail…"
          required
        />
        {errors.description && <p className="mt-1 text-sm text-rose-600">{errors.description}</p>}
      </div>

      {errors.submit && (
        <div className="rounded-lg bg-rose-50 border border-rose-200 p-3 text-sm text-rose-700">
          {errors.submit}
        </div>
      )}

      <div className="flex justify-end gap-2 pt-2">
        <button
          type="button"
          onClick={onClose}
          className="px-4 py-2 text-sm font-medium text-slate-700 bg-white border border-slate-300 rounded-lg hover:bg-slate-50"
          disabled={submitting}
        >
          Cancel
        </button>
        <button
          type="submit"
          className="px-4 py-2 text-sm font-medium text-white bg-brand-600 rounded-lg hover:bg-brand-700 disabled:opacity-50"
          disabled={submitting}
        >
          {submitting ? "Saving…" : editing ? "Update" : "Create Ticket"}
        </button>
      </div>
    </form>
  );
}

function PolicyQA({ employees }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleAsk = async (e) => {
    e.preventDefault();
    if (!question.trim()) return;
    setLoading(true);
    setError("");
    try {
      const result = await policiesApi.ask(question.trim());
      setAnswer(result);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <section className="card p-5 space-y-4">
      <h2 className="text-lg font-semibold text-slate-900">Policy Q&amp;A</h2>
      <p className="text-sm text-slate-500">
        Ask a question about HR policies. Answers are grounded in the policy documents with citations.
      </p>

      <form onSubmit={handleAsk} className="flex gap-2">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g., How many casual leave days per year? What is the notice period for earned leave?"
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
          disabled={loading}
        />
        <button
          type="submit"
          className="px-4 py-2 text-sm font-medium text-white bg-brand-600 rounded-lg hover:bg-brand-700 disabled:opacity-50"
          disabled={loading || !question.trim()}
        >
          {loading ? "Searching…" : "Ask"}
        </button>
      </form>

      {error && (
        <div className="rounded-lg bg-rose-50 border border-rose-200 p-3 text-sm text-rose-700">
          {error}
        </div>
      )}

      {answer && (
        <div className="space-y-3 pt-2 border-t border-slate-200">
          <h3 className="text-sm font-medium text-slate-900">Answer</h3>
          <div className="prose prose-sm max-w-none text-slate-700 whitespace-pre-wrap">
            {answer.answer}
          </div>

          {answer.citations.length > 0 && (
            <div className="space-y-2">
              <h4 className="text-sm font-medium text-slate-900">Citations</h4>
              <ul className="space-y-1 text-sm">
                {answer.citations.map((cite, idx) => (
                  <li key={idx} className="text-slate-600">
                    <span className="font-medium">[{idx + 1}]</span>{" "}
                    {cite.source_file}
                    {cite.page_number && `, p. ${cite.page_number}`}
                    {cite.section_heading && `, § ${cite.section_heading}`}
                    <span className="text-slate-400 ml-2">(score: {cite.score.toFixed(2)})</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {!answer.grounded && (
            <p className="text-sm text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">
              No relevant policy chunks found. The answer above may not be grounded in policy documents.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

export default function EmployeeRelationsPage() {
  const [filters, setFilters] = useState({
    page: 1,
    page_size: 20,
    category: "",
    severity: "",
    status: "",
  });
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingTicket, setEditingTicket] = useState(null);
  const [confirmDialog, setConfirmDialog] = useState(null);
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [statusBusyId, setStatusBusyId] = useState(null);

  const {
    data: ticketsData,
    error: ticketsError,
    loading: ticketsLoading,
    refresh: refreshTickets,
  } = useApi(
    () => ticketsApi.list(filters),
    [filters]
  );

  const { data: employees } = useApi(() => employeesApi.list({ page_size: 200 }), []);

  const handleCreate = async (payload) => {
    await ticketsApi.create(payload);
    refreshTickets();
  };

  const handleClassify = async (ticket) => {
    setSelectedTicket(ticket);
    try {
      await ticketsApi.classify(ticket.id);
      refreshTickets();
      setSelectedTicket(null);
    } catch (err) {
      setConfirmDialog({
        title: "Classification Failed",
        description: errorMessage(err),
        onConfirm: () => setConfirmDialog(null),
      });
    }
  };

  const handleEscalate = async (ticket) => {
    setConfirmDialog({
      title: "Open Escalation Gate?",
      description:
        `This will create a mandatory HR approval for escalating ticket #${ticket.id} "${ticket.subject}". ` +
        `The ticket will move to "Waiting Approval" until HR decides.`,
      onConfirm: async () => {
        try {
          await ticketsApi.escalate(ticket.id);
          refreshTickets();
          setConfirmDialog(null);
        } catch (err) {
          setConfirmDialog({
            title: "Escalation Failed",
            description: errorMessage(err),
            onConfirm: () => setConfirmDialog(null),
          });
        }
      },
      onCancel: () => setConfirmDialog(null),
    });
  };

  const handleView = (ticket) => {
    setSelectedTicket(ticket);
  };

  const handleStatusChange = async (ticket, status) => {
    if (status === ticket.status) return;
    setStatusBusyId(ticket.id);
    try {
      await ticketsApi.updateStatus(ticket.id, status);
      refreshTickets();
    } catch (err) {
      setConfirmDialog({
        title: "Status Update Failed",
        description: errorMessage(err),
        onConfirm: () => setConfirmDialog(null),
        onCancel: () => setConfirmDialog(null),
      });
    } finally {
      setStatusBusyId(null);
    }
  };

  const columns = useMemo(
    () => [
      {
        key: "id",
        header: "ID",
        className: "w-16 font-mono text-sm",
        render: (row) => <span className="font-mono text-sm">#{row.id}</span>,
      },
      {
        key: "subject",
        header: "Subject",
        className: "min-w-[200px]",
        render: (row) => (
          <div>
            <p className="font-medium text-slate-900 truncate">{row.subject}</p>
            <p className="text-xs text-slate-500 truncate">{row.description}</p>
          </div>
        ),
      },
      {
        key: "category",
        header: "Category",
        className: "w-32",
        render: (row) => (
          <StatusBadge
            status={row.category}
            map={{
              helpdesk: "bg-sky-100 text-sky-800 ring-sky-200",
              grievance: "bg-rose-100 text-rose-800 ring-rose-200",
              request: "bg-indigo-100 text-indigo-800 ring-indigo-200",
            }}
            label={TICKET_CATEGORY_LABELS[row.category] || titleCase(row.category)}
          />
        ),
      },
      {
        key: "severity",
        header: "Severity",
        className: "w-28",
        render: (row) => (
          <StatusBadge
            status={row.severity}
            map={TICKET_SEVERITY_STYLES}
            label={TICKET_SEVERITY_LABELS[row.severity] || titleCase(row.severity)}
          />
        ),
      },
      {
        key: "status",
        header: "Status",
        className: "w-56",
        render: (row) => (
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <StatusBadge status={row.status} map={TICKET_STATUS_STYLES} />
              <select
                className="input h-8 w-32 py-1 text-xs"
                value={row.status}
                disabled={statusBusyId === row.id}
                onChange={(event) => handleStatusChange(row, event.target.value)}
                aria-label={`Change status for ticket #${row.id}`}
              >
                {STATUS_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
            {row.employee_feedback_decision ? (
              <p
                className={`text-[11px] font-medium ${
                  row.employee_feedback_decision === "disputed"
                    ? "text-rose-600"
                    : "text-emerald-600"
                }`}
              >
                Employee{" "}
                {row.employee_feedback_decision === "disputed"
                  ? "disputed this status"
                  : "approved this status"}
              </p>
            ) : null}
          </div>
        ),
      },
      {
        key: "employee_name",
        header: "Employee",
        className: "w-40",
        render: (row) => row.employee_name || "—",
      },
      {
        key: "actions",
        header: "",
        className: "w-48 text-right",
        render: (row) => (
          <div className="flex items-center justify-end gap-1">
            {row.status !== "waiting_approval" && row.status !== "escalated" && (
              <>
                <button
                  onClick={() => handleClassify(row)}
                  className="px-2 py-1 text-xs font-medium text-sky-700 bg-sky-50 rounded hover:bg-sky-100"
                  title="Classify & Auto-act"
                >
                  Classify
                </button>
                {row.severity === "high" && row.category === "grievance" && (
                  <button
                    onClick={() => handleEscalate(row)}
                    className="px-2 py-1 text-xs font-medium text-rose-700 bg-rose-50 rounded hover:bg-rose-100"
                    title="Open Escalation Gate"
                  >
                    Escalate
                  </button>
                )}
              </>
            )}
            {row.status === "waiting_approval" && (
              <StatusBadge
                status="waiting_approval"
                map={TICKET_STATUS_STYLES}
                label="Waiting Approval"
              />
            )}
            {row.status === "escalated" && (
              <StatusBadge
                status="escalated"
                map={TICKET_STATUS_STYLES}
                label="Escalated"
              />
            )}
          </div>
        ),
      },
    ],
    [statusBusyId]
  );

  if (ticketsLoading && !ticketsData) {
    return (
      <div className="flex items-center justify-center h-64">
        <LoadingSpinner size="lg" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title="Employee Relations"
        description="Helpdesk triage, grievance classification, and policy Q&amp;A with citations."
        actions={
          <button
            onClick={() => {
              setEditingTicket(null);
              setShowCreateModal(true);
            }}
            className="px-4 py-2 text-sm font-medium text-white bg-brand-600 rounded-lg hover:bg-brand-700"
          >
            New Ticket
          </button>
        }
      />

      {/* Filters */}
      <section className="card p-4 space-y-3">
        <div className="flex flex-wrap gap-4">
          <div className="flex-1 min-w-[180px]">
            <label className="block text-xs font-medium text-slate-500 mb-1">Category</label>
            <select
              value={filters.category}
              onChange={(e) => setFilters({ ...filters, category: e.target.value, page: 1 })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            >
              <option value="">All</option>
              {CATEGORY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1 min-w-[180px]">
            <label className="block text-xs font-medium text-slate-500 mb-1">Severity</label>
            <select
              value={filters.severity}
              onChange={(e) => setFilters({ ...filters, severity: e.target.value, page: 1 })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            >
              <option value="">All</option>
              {SEVERITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
          <div className="flex-1 min-w-[180px]">
            <label className="block text-xs font-medium text-slate-500 mb-1">Status</label>
            <select
              value={filters.status}
              onChange={(e) => setFilters({ ...filters, status: e.target.value, page: 1 })}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20"
            >
              <option value="">All</option>
              {STATUS_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>
        </div>
      </section>

      {/* Ticket Table */}
      <section className="card">
        {ticketsData?.items.length ? (
          <>
            <DataTable
              columns={columns}
              rows={ticketsData.items}
              rowKey={(row) => row.id}
              emptyTitle="No tickets found"
              emptyDescription="Adjust filters or create a new ticket."
            />
            {ticketsData.total > filters.page_size && (
              <div className="px-4 py-3 border-t border-slate-200 flex items-center justify-between">
                <p className="text-sm text-slate-500">
                  Showing {(filters.page - 1) * filters.page_size + 1} to{" "}
                  {Math.min(filters.page * filters.page_size, ticketsData.total)} of{" "}
                  {ticketsData.total}
                </p>
                <div className="flex gap-2">
                  <button
                    onClick={() => setFilters({ ...filters, page: filters.page - 1 })}
                    disabled={filters.page === 1}
                    className="px-3 py-1 text-sm border border-slate-300 rounded hover:bg-slate-50 disabled:opacity-50"
                  >
                    Previous
                  </button>
                  <button
                    onClick={() => setFilters({ ...filters, page: filters.page + 1 })}
                    disabled={filters.page * filters.page_size >= ticketsData.total}
                    className="px-3 py-1 text-sm border border-slate-300 rounded hover:bg-slate-50 disabled:opacity-50"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </>
        ) : (
          <EmptyState title="No tickets" description="Create your first ticket to get started." />
        )}
      </section>

      {/* Policy Q&A */}
      <PolicyQA employees={employees?.items || []} />

      {/* Create/Edit Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-2xl max-h-[90vh] overflow-auto bg-white rounded-xl shadow-xl p-6">
            <h2 className="text-xl font-semibold text-slate-900 mb-4">
              {editingTicket ? "Edit Ticket" : "Create Ticket"}
            </h2>
            <TicketForm
              initial={editingTicket}
              editing={!!editingTicket}
              employees={employees?.items || []}
              onClose={() => {
                setShowCreateModal(false);
                setEditingTicket(null);
              }}
              onSubmit={handleCreate}
            />
          </div>
        </div>
      )}

      {/* Confirm Dialog */}
      {confirmDialog && (
        <ConfirmDialog
          title={confirmDialog.title}
          description={confirmDialog.description}
          onConfirm={confirmDialog.onConfirm}
          onCancel={confirmDialog.onCancel}
          confirmLabel={confirmDialog.confirmLabel || "Confirm"}
          cancelLabel={confirmDialog.cancelLabel || "Cancel"}
          variant={confirmDialog.variant || "danger"}
        />
      )}

      {/* Ticket Detail Modal */}
      {selectedTicket && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="w-full max-w-3xl max-h-[90vh] overflow-auto bg-white rounded-xl shadow-xl p-6">
            <div className="flex items-start justify-between mb-4">
              <div>
                <h2 className="text-xl font-semibold text-slate-900">Ticket #{selectedTicket.id}</h2>
                <p className="text-sm text-slate-500">{selectedTicket.subject}</p>
              </div>
              <button
                onClick={() => setSelectedTicket(null)}
                className="text-slate-400 hover:text-slate-600"
              >
                <svg className="h-6 w-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            <dl className="grid grid-cols-2 gap-4 text-sm mb-6">
              <div>
                <dt className="text-slate-500">Category</dt>
                <dd className="font-medium capitalize">{selectedTicket.category}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Severity</dt>
                <dd className="font-medium capitalize">{selectedTicket.severity}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Status</dt>
                <dd>
                  <StatusBadge status={selectedTicket.status} map={TICKET_STATUS_STYLES} />
                </dd>
              </div>
              <div>
                <dt className="text-slate-500">Employee</dt>
                <dd>{selectedTicket.employee_name || "—"}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Created</dt>
                <dd>{formatDateTime(selectedTicket.created_at)}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Updated</dt>
                <dd>{formatDateTime(selectedTicket.updated_at)}</dd>
              </div>
              {selectedTicket.assigned_to_name && (
                <div>
                  <dt className="text-slate-500">Assigned To</dt>
                  <dd>{selectedTicket.assigned_to_name}</dd>
                </div>
              )}
              {selectedTicket.approval_id && (
                <div>
                  <dt className="text-slate-500">Approval</dt>
                  <dd>#{selectedTicket.approval_id}</dd>
                </div>
              )}
            </dl>

            <div className="space-y-3">
              <h3 className="font-medium text-slate-900">Description</h3>
              <p className="text-slate-700 whitespace-pre-wrap">{selectedTicket.description}</p>

              {selectedTicket.resolution && (
                <div className="rounded-lg bg-emerald-50 border border-emerald-200 p-4">
                  <h4 className="font-medium text-emerald-800 mb-1">Resolution</h4>
                  <p className="text-emerald-700 whitespace-pre-wrap">{selectedTicket.resolution}</p>
                </div>
              )}

              {selectedTicket.employee_feedback_decision && (
                <div
                  className={`rounded-lg border p-4 ${
                    selectedTicket.employee_feedback_decision === "disputed"
                      ? "border-rose-200 bg-rose-50"
                      : "border-emerald-200 bg-emerald-50"
                  }`}
                >
                  <h4 className="font-medium text-slate-800 mb-1">
                    Employee feedback ·{" "}
                    {selectedTicket.employee_feedback_decision === "disputed"
                      ? "Status disputed"
                      : "Status approved"}
                  </h4>
                  {selectedTicket.employee_feedback ? (
                    <p className="text-slate-700 whitespace-pre-wrap">
                      {selectedTicket.employee_feedback}
                    </p>
                  ) : (
                    <p className="text-slate-500 text-sm">
                      The employee confirmed the current status.
                    </p>
                  )}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}