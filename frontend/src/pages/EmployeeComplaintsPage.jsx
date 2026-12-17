import { useState } from "react";
import { Link } from "react-router-dom";

import { meApi } from "../api/endpoints";
import EmptyState from "../components/EmptyState";
import InlineAlert from "../components/InlineAlert";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import StatusBadge from "../components/StatusBadge";
import { useApi } from "../hooks/useApi";
import {
  TICKET_CATEGORY_LABELS,
  TICKET_SEVERITY_STYLES,
  TICKET_STATUS_STYLES,
} from "../lib/constants";
import { errorMessage, formatDateTime, titleCase } from "../lib/format";

function ComplaintCard({ ticket, busy, onFeedback }) {
  const [mode, setMode] = useState(null);
  const [comment, setComment] = useState(ticket.employee_feedback ?? "");

  const send = async (decision) => {
    const ok = await onFeedback(ticket.id, {
      decision,
      comment: decision === "disputed" ? comment.trim() : undefined,
    });
    if (ok) setMode(null);
  };

  const disputed = ticket.employee_feedback_decision === "disputed";

  return (
    <article className="card">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
        <div className="min-w-0">
          <p className="font-semibold text-slate-900">
            #{ticket.id} · {ticket.subject}
          </p>
          <p className="text-xs text-slate-500">
            {TICKET_CATEGORY_LABELS[ticket.category] ?? titleCase(ticket.category)}{" "}
            · raised {formatDateTime(ticket.created_at)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={ticket.severity} map={TICKET_SEVERITY_STYLES} />
          <StatusBadge status={ticket.status} map={TICKET_STATUS_STYLES} />
        </div>
      </div>

      <div className="space-y-3 px-5 py-4">
        <p className="whitespace-pre-wrap text-sm text-slate-600">
          {ticket.description}
        </p>

        {ticket.resolution ? (
          <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
            <span className="font-semibold">Resolution:</span> {ticket.resolution}
          </p>
        ) : null}

        {ticket.employee_feedback_decision ? (
          <p
            className={`text-xs font-medium ${
              disputed ? "text-rose-600" : "text-emerald-600"
            }`}
          >
            You {disputed ? "reported a problem with this status" : "approved this status"}
            {ticket.employee_feedback ? `: “${ticket.employee_feedback}”` : "."}
          </p>
        ) : null}

        <div className="flex flex-wrap items-center gap-2 pt-1">
          <button
            type="button"
            className="btn-secondary text-xs"
            disabled={busy}
            onClick={() => send("approved")}
          >
            Status is correct
          </button>
          <button
            type="button"
            className="btn-ghost text-xs"
            disabled={busy}
            onClick={() => setMode(mode === "disputed" ? null : "disputed")}
          >
            Report a problem
          </button>
        </div>

        {mode === "disputed" ? (
          <div className="space-y-2">
            <textarea
              className="input min-h-[72px]"
              value={comment}
              onChange={(event) => setComment(event.target.value)}
              maxLength={2000}
              placeholder="What is wrong with the status? e.g. the status update was not correct…"
            />
            <div className="flex gap-2">
              <button
                type="button"
                className="btn-primary text-xs"
                disabled={busy || comment.trim().length < 3}
                onClick={() => send("disputed")}
              >
                Send to HR
              </button>
              <button
                type="button"
                className="btn-ghost text-xs"
                onClick={() => setMode(null)}
              >
                Cancel
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </article>
  );
}

export default function EmployeeComplaintsPage() {
  const tickets = useApi(() => meApi.tickets({ page_size: 100 }), []);
  const [busyId, setBusyId] = useState(null);
  const [feedbackError, setFeedbackError] = useState(null);

  const items = tickets.data?.items ?? [];

  const sendFeedback = async (ticketId, payload) => {
    setBusyId(ticketId);
    setFeedbackError(null);
    try {
      await meApi.ticketFeedback(ticketId, payload);
      tickets.reload();
      return true;
    } catch (err) {
      setFeedbackError(errorMessage(err));
      return false;
    } finally {
      setBusyId(null);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="Employee self-service"
        title="My complaints"
        description="Every complaint you raised and its current status. If a status looks wrong, report it to HR or confirm it is correct."
        actions={
          <Link to="/me/complaints/new" className="btn-primary">
            Raise complaint
          </Link>
        }
      />

      {tickets.error ? <InlineAlert>{errorMessage(tickets.error)}</InlineAlert> : null}
      <InlineAlert>{feedbackError}</InlineAlert>

      {tickets.loading ? (
        <LoadingSpinner label="Loading your complaints..." />
      ) : items.length ? (
        <div className="space-y-4">
          {items.map((ticket) => (
            <ComplaintCard
              key={ticket.id}
              ticket={ticket}
              busy={busyId === ticket.id}
              onFeedback={sendFeedback}
            />
          ))}
        </div>
      ) : (
        <section className="card">
          <EmptyState
            title="No complaints yet"
            description="Raise a complaint and it will be listed here with its status."
          />
        </section>
      )}
    </>
  );
}
