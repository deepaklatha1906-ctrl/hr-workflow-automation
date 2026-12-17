import { APPROVAL_STATUS_STYLES, WORKFLOW_STATUS_STYLES } from "../lib/constants";
import { formatDateTime, titleCase } from "../lib/format";
import StatusBadge from "./StatusBadge";

const DOT_TONES = {
  "approval.requested": "bg-amber-400",
  "workflow.waiting_approval": "bg-amber-400",
  "approval.approved": "bg-emerald-500",
  "approval.edited": "bg-sky-500",
  "approval.rejected": "bg-rose-500",
  "approval.applied": "bg-emerald-600",
  "approval.apply_failed": "bg-rose-600",
  "workflow.side_effect_skipped": "bg-slate-400",
  "workflow.completed": "bg-emerald-600",
  "workflow.failed": "bg-rose-600",
  "workflow.resumed": "bg-brand-500",
  "agent.recommendation": "bg-indigo-400",
  "leave.status.changed": "bg-emerald-500",
  "attendance.updated": "bg-teal-500",
};

export default function WorkflowTimeline({ timeline }) {
  if (!timeline) return null;
  const { run, approvals = [], events = [] } = timeline;

  return (
    <div className="space-y-6">
      <section className="card p-5">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-lg font-semibold text-slate-900">
                {titleCase(run.workflow_type)}
              </h2>
              <StatusBadge status={run.status} map={WORKFLOW_STATUS_STYLES} />
            </div>
            <p className="mt-1 break-all font-mono text-xs text-slate-500">
              {run.thread_id}
            </p>
          </div>
          <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-xs text-slate-500">
            <dt>Current node</dt>
            <dd className="font-medium text-slate-700">{run.current_node ?? "—"}</dd>
            <dt>Created</dt>
            <dd className="font-medium text-slate-700">
              {formatDateTime(run.created_at)}
            </dd>
            <dt>Completed</dt>
            <dd className="font-medium text-slate-700">
              {formatDateTime(run.completed_at)}
            </dd>
          </dl>
        </div>

        {approvals.length ? (
          <div className="mt-4 flex flex-wrap gap-2 border-t border-slate-100 pt-4">
            {approvals.map((approval) => (
              <span
                key={approval.id}
                className="inline-flex items-center gap-2 rounded-lg border border-slate-200 px-2.5 py-1 text-xs text-slate-600"
              >
                Approval #{approval.id}
                <StatusBadge
                  status={approval.status}
                  map={APPROVAL_STATUS_STYLES}
                />
              </span>
            ))}
          </div>
        ) : null}
      </section>

      <section className="card p-5">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
          Audit timeline
        </h3>
        {events.length === 0 ? (
          <p className="mt-3 text-sm text-slate-500">No events recorded yet.</p>
        ) : (
          <ol className="mt-4 space-y-4">
            {events.map((event, index) => (
              <li key={event.id} className="relative flex gap-3">
                <div className="flex flex-col items-center">
                  <span
                    className={`mt-1.5 h-2.5 w-2.5 rounded-full ${
                      DOT_TONES[event.action] ?? "bg-slate-300"
                    }`}
                  />
                  {index < events.length - 1 ? (
                    <span className="mt-1 w-px flex-1 bg-slate-200" />
                  ) : null}
                </div>
                <div className="min-w-0 flex-1 pb-1">
                  <div className="flex flex-wrap items-baseline gap-x-2">
                    <p className="text-sm font-semibold text-slate-800">
                      {titleCase(event.action)}
                    </p>
                    <p className="text-xs text-slate-400">
                      {formatDateTime(event.created_at)}
                    </p>
                  </div>
                  <p className="text-xs text-slate-500">
                    {event.actor_role ? `${titleCase(event.actor_role)} · ` : ""}
                    {event.entity_type ?? "system"}
                    {event.entity_id ? ` #${event.entity_id}` : ""}
                  </p>
                  {event.details_json ? (
                    <details className="mt-1">
                      <summary className="cursor-pointer text-xs font-medium text-brand-600 hover:text-brand-700">
                        Details
                      </summary>
                      <pre className="mt-1 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-2 text-[11px] text-slate-600">
                        {JSON.stringify(event.details_json, null, 2)}
                      </pre>
                    </details>
                  ) : null}
                </div>
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
