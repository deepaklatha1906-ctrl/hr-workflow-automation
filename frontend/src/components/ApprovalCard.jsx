import {
  ACTION_LABELS,
  APPROVAL_STATUS_STYLES,
} from "../lib/constants";
import { formatDateTime, formatDays, titleCase } from "../lib/format";
import StatusBadge from "./StatusBadge";

function payloadFacts(payload) {
  if (!payload) return [];
  const preferred = [
    ["leave_request_id", "Leave request"],
    ["employee_id", "Employee"],
    ["leave_type_code", "Leave type"],
    ["start_date", "Start"],
    ["end_date", "End"],
    ["days", "Days"],
    ["recommended_status", "Agent recommendation"],
    ["balance_before", "Balance before"],
    ["balance_after", "Balance after"],
  ];
  const facts = preferred
    .filter(([key]) => payload[key] !== undefined && payload[key] !== null)
    .map(([key, label]) => ({
      key,
      label,
      value: key === "days" ? formatDays(payload[key]) : payload[key],
    }));

  if (facts.length > 0) return facts;

  return Object.entries(payload)
    .filter(([, value]) => ["string", "number", "boolean"].includes(typeof value))
    .slice(0, 8)
    .map(([key, value]) => ({ key, label: titleCase(key), value: String(value) }));
}

export default function ApprovalCard({
  approval,
  busy = false,
  onApprove,
  onReject,
  onEdit,
}) {
  const facts = payloadFacts(approval.effective_payload);
  const checks = Array.isArray(approval.payload_json?.checks)
    ? approval.payload_json.checks
    : [];
  const isPending = approval.status === "pending";
  const wasEdited = Boolean(approval.edited_payload_json);

  return (
    <article className="card overflow-hidden">
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 px-5 py-4">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-md bg-slate-900 px-2 py-0.5 text-xs font-semibold text-white">
              {ACTION_LABELS[approval.action_type] ?? approval.action_type}
            </span>
            <StatusBadge
              status={approval.status}
              map={APPROVAL_STATUS_STYLES}
            />
            {wasEdited ? (
              <span className="rounded-full bg-sky-50 px-2.5 py-0.5 text-xs font-semibold text-sky-700 ring-1 ring-inset ring-sky-200">
                HR edited
              </span>
            ) : null}
          </div>
          <p className="mt-2 text-xs text-slate-500">
            Approval #{approval.id} · {approval.requested_by_agent} ·{" "}
            {formatDateTime(approval.created_at)}
          </p>
        </div>
        <div className="text-right text-xs text-slate-500">
          <p>
            Entity:{" "}
            <span className="font-medium text-slate-700">
              {approval.entity_type ?? "—"} #{approval.entity_id ?? "—"}
            </span>
          </p>
          <p>Workflow run #{approval.workflow_run_id}</p>
        </div>
      </div>

      <div className="grid gap-4 px-5 py-4 sm:grid-cols-2">
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
          {facts.map((fact) => (
            <div key={fact.key} className="min-w-0">
              <dt className="text-xs font-medium uppercase tracking-wide text-slate-400">
                {fact.label}
              </dt>
              <dd className="truncate font-medium text-slate-800">{fact.value}</dd>
            </div>
          ))}
        </dl>

        <div className="space-y-3">
          {approval.payload_json?.rationale ? (
            <div className="rounded-lg bg-slate-50 p-3">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                Agent rationale
              </p>
              <p className="mt-1 text-sm leading-relaxed text-slate-700">
                {approval.payload_json.rationale}
              </p>
              {approval.payload_json.rationale_source ? (
                <p className="mt-1 text-[11px] text-slate-400">
                  Source: {approval.payload_json.rationale_source}
                  {approval.payload_json.confidence !== undefined
                    ? ` · confidence ${Math.round(
                        Number(approval.payload_json.confidence) * 100,
                      )}%`
                    : ""}
                </p>
              ) : null}
            </div>
          ) : null}

          {checks.length ? (
            <ul className="space-y-1.5">
              {checks.map((check) => (
                <li
                  key={check.name}
                  className="flex items-start gap-2 text-xs text-slate-600"
                >
                  <span
                    className={`mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-[10px] font-bold ${
                      check.passed
                        ? "bg-emerald-100 text-emerald-700"
                        : "bg-rose-100 text-rose-700"
                    }`}
                  >
                    {check.passed ? "✓" : "✕"}
                  </span>
                  <span>
                    <span className="font-medium text-slate-700">
                      {titleCase(check.name)}:
                    </span>{" "}
                    {check.detail}
                  </span>
                </li>
              ))}
            </ul>
          ) : null}
        </div>
      </div>

      {wasEdited ? (
        <div className="border-t border-sky-100 bg-sky-50/60 px-5 py-3">
          <p className="text-xs font-semibold uppercase tracking-wide text-sky-700">
            Edited payload applied
          </p>
          <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap break-words text-xs text-sky-900">
            {JSON.stringify(approval.edited_payload_json, null, 2)}
          </pre>
        </div>
      ) : null}

      {approval.comment ? (
        <div className="border-t border-slate-100 px-5 py-3 text-sm text-slate-600">
          <span className="font-semibold text-slate-700">Decision note:</span>{" "}
          {approval.comment}
        </div>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 px-5 py-3">
        <p className="text-xs text-slate-500">
          {approval.decided_at
            ? `Decided ${formatDateTime(approval.decided_at)} by user #${
                approval.decided_by ?? "?"
              }`
            : "Waiting for a human decision"}
        </p>
        {isPending ? (
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => onEdit?.(approval)}
              disabled={busy}
            >
              Edit &amp; approve
            </button>
            <button
              type="button"
              className="btn-danger"
              onClick={() => onReject?.(approval)}
              disabled={busy}
            >
              Reject
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={() => onApprove?.(approval)}
              disabled={busy}
            >
              Approve
            </button>
          </div>
        ) : null}
      </div>
    </article>
  );
}
