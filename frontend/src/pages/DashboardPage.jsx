import { Link } from "react-router-dom";

import { approvalsApi, dashboardApi, leaveApi } from "../api/endpoints";
import EmptyState from "../components/EmptyState";
import LoadingSpinner from "../components/LoadingSpinner";
import MetricCard from "../components/MetricCard";
import PageHeader from "../components/PageHeader";
import StatusBadge from "../components/StatusBadge";
import { useApi } from "../hooks/useApi";
import {
  APPROVAL_STATUS_STYLES,
  LEAVE_STATUS_STYLES,
} from "../lib/constants";
import { errorMessage, formatDate, formatDateTime } from "../lib/format";

export default function DashboardPage() {
  const summary = useApi(() => dashboardApi.summary(), []);
  const approvals = useApi(
    () => approvalsApi.list({ status: "pending", page_size: 5 }),
    [],
  );
  const leaveRequests = useApi(
    () => leaveApi.list({ status: "pending", page_size: 5 }),
    [],
  );

  const data = summary.data;

  return (
    <>
      <PageHeader
        eyebrow="Overview"
        title="Dashboard"
        description="Human-in-the-loop HR operations. Agent output is a proposal until an HR decision is recorded."
        actions={
          <>
            <Link to="/leave" className="btn-secondary">
              Attendance &amp; leave
            </Link>
            <Link to="/approvals" className="btn-primary">
              Open approval inbox
            </Link>
          </>
        }
      />

      {summary.error ? (
        <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          {errorMessage(summary.error)}
        </p>
      ) : null}

      {summary.loading ? (
        <LoadingSpinner label="Loading dashboard..." />
      ) : (
        <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
          <MetricCard
            label="Pending approvals"
            value={data?.pending_approvals}
            hint="Every gated action waits here"
            tone="amber"
            icon="check"
          />
          <MetricCard
            label="Active workflows"
            value={data?.active_workflows}
            hint="Running or paused at the gate"
            tone="brand"
            icon="workflow"
          />
          <MetricCard
            label="Employees"
            value={data?.employees}
            hint="Seeded employee directory"
            tone="sky"
            icon="users"
          />
          <MetricCard
            label="Departments"
            value={data?.departments}
            hint="Organisation structure"
            tone="emerald"
            icon="building"
          />
          <MetricCard
            label="Open tickets"
            value={data?.open_tickets}
            hint="Employee relations queue"
            tone="rose"
            icon="ticket"
          />
        </section>
      )}

      <div className="grid gap-6 xl:grid-cols-2">
        <section className="card">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Pending approvals
              </h2>
              <p className="text-xs text-slate-500">
                Oldest decisions are not shown first here — the inbox is.
              </p>
            </div>
            <Link
              to="/approvals"
              className="text-xs font-semibold text-brand-600 hover:text-brand-700"
            >
              View inbox
            </Link>
          </div>
          <div className="px-5 py-4">
            {approvals.loading ? (
              <LoadingSpinner label="Loading approvals..." />
            ) : approvals.error ? (
              <p className="text-sm text-rose-700">
                {errorMessage(approvals.error)}
              </p>
            ) : approvals.data?.items?.length ? (
              <ul className="divide-y divide-slate-100">
                {approvals.data.items.map((approval) => (
                  <li
                    key={approval.id}
                    className="flex items-center justify-between gap-3 py-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800">
                        {approval.action_type} · #{approval.id}
                      </p>
                      <p className="text-xs text-slate-500">
                        {approval.entity_type ?? "entity"} #{approval.entity_id ?? "—"} ·{" "}
                        {formatDateTime(approval.created_at)}
                      </p>
                    </div>
                    <StatusBadge
                      status={approval.status}
                      map={APPROVAL_STATUS_STYLES}
                    />
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState
                title="No pending approvals"
                description="Submit a leave request to open the first approval gate."
              />
            )}
          </div>
        </section>

        <section className="card">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Pending leave requests
              </h2>
              <p className="text-xs text-slate-500">
                Status changes only after a human decision.
              </p>
            </div>
            <Link
              to="/leave"
              className="text-xs font-semibold text-brand-600 hover:text-brand-700"
            >
              View leave
            </Link>
          </div>
          <div className="px-5 py-4">
            {leaveRequests.loading ? (
              <LoadingSpinner label="Loading leave requests..." />
            ) : leaveRequests.error ? (
              <p className="text-sm text-rose-700">
                {errorMessage(leaveRequests.error)}
              </p>
            ) : leaveRequests.data?.items?.length ? (
              <ul className="divide-y divide-slate-100">
                {leaveRequests.data.items.map((request) => (
                  <li
                    key={request.id}
                    className="flex items-center justify-between gap-3 py-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-800">
                        {request.employee_name ?? `Employee #${request.employee_id}`} ·{" "}
                        {request.leave_type?.code}
                      </p>
                      <p className="text-xs text-slate-500">
                        {formatDate(request.start_date)} →{" "}
                        {formatDate(request.end_date)} · {request.days} day(s)
                      </p>
                    </div>
                    <StatusBadge
                      status={request.status}
                      map={LEAVE_STATUS_STYLES}
                    />
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState
                title="No pending leave"
                description="Everything is decided. Submit a new request from the leave page."
              />
            )}
          </div>
        </section>
      </div>
    </>
  );
}
