import { useMemo } from "react";
import { Link } from "react-router-dom";

import { meApi } from "../api/endpoints";
import AttendanceTable from "../components/AttendanceTable";
import EmptyState from "../components/EmptyState";
import InlineAlert from "../components/InlineAlert";
import LeaveBalanceCard from "../components/LeaveBalanceCard";
import LeaveRequestsTable from "../components/LeaveRequestsTable";
import LoadingSpinner from "../components/LoadingSpinner";
import MetricCard from "../components/MetricCard";
import PageHeader from "../components/PageHeader";
import { useApi } from "../hooks/useApi";
import { errorMessage, formatDays } from "../lib/format";

export default function EmployeeDashboardPage() {
  const dashboard = useApi(() => meApi.dashboard(), []);
  const data = dashboard.data;

  const totalRemaining = useMemo(
    () =>
      (data?.balances ?? []).reduce(
        (sum, balance) => sum + Number(balance.remaining || 0),
        0,
      ),
    [data],
  );

  return (
    <>
      <PageHeader
        eyebrow="Employee self-service"
        title={data ? `Hello, ${data.profile.full_name}` : "My dashboard"}
        description={
          data
            ? `${data.profile.designation ?? "Employee"} · ${data.profile.department ?? "—"} · ${data.profile.employee_code}`
            : "Your leave, balances and attendance in one place."
        }
        actions={
          <>
            <Link to="/me/apply" className="btn-primary">
              Apply for leave
            </Link>
            <Link to="/me/pending" className="btn-secondary">
              Pending requests
            </Link>
          </>
        }
      />

      {dashboard.error ? <InlineAlert>{errorMessage(dashboard.error)}</InlineAlert> : null}

      {dashboard.loading ? (
        <LoadingSpinner label="Loading your dashboard..." />
      ) : data ? (
        <>
          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <MetricCard
              label="Pending requests"
              value={data.pending_leave_requests}
              hint="Waiting for an HR decision"
              tone="amber"
              icon="check"
            />
            <MetricCard
              label="Leave remaining"
              value={formatDays(totalRemaining)}
              hint="Across all leave types this year"
              tone="brand"
              icon="calendar"
            />
            <MetricCard
              label="On leave (30 days)"
              value={data.attendance_summary.on_leave}
              hint="Days marked on leave"
              tone="sky"
              icon="clock"
            />
            <MetricCard
              label="Attendance marked (30 days)"
              value={data.attendance_summary.total}
              hint="Present, absent, leave and more"
              tone="emerald"
              icon="grid"
            />
            <MetricCard
              label="My complaints"
              value={data.tickets_total}
              hint={`${data.tickets_open} open`}
              tone="rose"
              icon="ticket"
            />
          </section>

          <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {data.balances.length ? (
              data.balances.map((balance) => (
                <LeaveBalanceCard key={balance.id} balance={balance} />
              ))
            ) : (
              <div className="card sm:col-span-2 xl:col-span-4">
                <EmptyState
                  title="No leave balances yet"
                  description="Balances for this year have not been created for your employee record."
                />
              </div>
            )}
          </section>

          <section className="card">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Recent leave requests
                </h2>
                <p className="text-xs text-slate-500">
                  Status updates as soon as HR approves or rejects a request.
                </p>
              </div>
              <Link
                to="/me/pending"
                className="text-xs font-semibold text-brand-600 hover:text-brand-700"
              >
                View pending
              </Link>
            </div>
            <LeaveRequestsTable
              requests={data.leave_requests.slice(0, 5)}
              emptyTitle="No leave requests yet"
              emptyDescription="Apply for leave and it will appear here."
            />
          </section>

          <section className="card">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Recent attendance
                </h2>
                <p className="text-xs text-slate-500">
                  Last 30 days, updated by HR and approved leave.
                </p>
              </div>
              <Link
                to="/me/attendance"
                className="text-xs font-semibold text-brand-600 hover:text-brand-700"
              >
                View attendance
              </Link>
            </div>
            <AttendanceTable
              records={data.recent_attendance.slice(0, 5)}
              emptyTitle="No attendance in the last 30 days"
              emptyDescription="Records appear here once HR marks attendance or leave is approved."
            />
          </section>
        </>
      ) : null}
    </>
  );
}
