import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import {
  attendanceApi,
  employeesApi,
  leaveApi,
} from "../api/endpoints";
import DataTable from "../components/DataTable";
import EmptyState from "../components/EmptyState";
import LeaveRecommendation from "../components/LeaveRecommendation";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import StatusBadge from "../components/StatusBadge";
import { useApi } from "../hooks/useApi";
import {
  ATTENDANCE_STATUSES,
  ATTENDANCE_STATUS_STYLES,
  LEAVE_STATUS_STYLES,
} from "../lib/constants";
import {
  daysAgoISO,
  errorMessage,
  formatDate,
  formatDays,
  formatTime,
  titleCase,
  todayISO,
} from "../lib/format";

function dayCount(start, end) {
  if (!start || !end) return null;
  const from = new Date(`${start}T00:00:00`);
  const to = new Date(`${end}T00:00:00`);
  if (Number.isNaN(from.getTime()) || Number.isNaN(to.getTime()) || to < from) {
    return null;
  }
  return Math.round((to - from) / 86400000) + 1;
}

function ErrorAlert({ children }) {
  if (!children) return null;
  return (
    <p
      role="alert"
      className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"
    >
      {children}
    </p>
  );
}

function SuccessAlert({ children }) {
  if (!children) return null;
  return (
    <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
      {children}
    </p>
  );
}

export default function AttendanceLeavePage() {
  const employees = useApi(
    () => employeesApi.list({ page: 1, page_size: 100 }),
    [],
  );

  const [employeeId, setEmployeeId] = useState("");
  const [year, setYear] = useState(() => new Date().getFullYear());
  const [dateFrom, setDateFrom] = useState(() => daysAgoISO(30));
  const [dateTo, setDateTo] = useState(() => todayISO());

  const [leaveForm, setLeaveForm] = useState({
    leave_type_id: "",
    start_date: todayISO(),
    end_date: todayISO(),
    reason: "",
  });
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState(null);
  const [submission, setSubmission] = useState(null);

  const [gateBusyId, setGateBusyId] = useState(null);
  const [gateError, setGateError] = useState(null);
  const [gateSuccess, setGateSuccess] = useState(null);

  const [attendanceForm, setAttendanceForm] = useState({
    date: todayISO(),
    status: "present",
    check_in: "09:00",
    check_out: "18:00",
    notes: "",
  });
  const [attendanceBusy, setAttendanceBusy] = useState(false);
  const [attendanceError, setAttendanceError] = useState(null);
  const [attendanceSuccess, setAttendanceSuccess] = useState(null);

  useEffect(() => {
    if (employeeId || !employees.data?.items?.length) return;
    setEmployeeId(String(employees.data.items[0].id));
  }, [employees.data, employeeId]);

  const numericEmployeeId = employeeId ? Number(employeeId) : null;
  const selectedEmployee = useMemo(
    () =>
      employees.data?.items?.find((item) => item.id === numericEmployeeId) ??
      null,
    [employees.data, numericEmployeeId],
  );

  const balances = useApi(
    () =>
      numericEmployeeId
        ? leaveApi.balances(numericEmployeeId, year)
        : Promise.resolve([]),
    [numericEmployeeId, year],
  );

  const requests = useApi(
    () =>
      numericEmployeeId
        ? leaveApi.list({
            employee_id: numericEmployeeId,
            page: 1,
            page_size: 50,
          })
        : Promise.resolve({ items: [], total: 0, page: 1, page_size: 50 }),
    [numericEmployeeId],
  );

  const attendance = useApi(
    () =>
      numericEmployeeId
        ? attendanceApi.list({
            employee_id: numericEmployeeId,
            date_from: dateFrom,
            date_to: dateTo,
            page_size: 200,
          })
        : Promise.resolve({ items: [], total: 0, page: 1, page_size: 200 }),
    [numericEmployeeId, dateFrom, dateTo],
  );

  useEffect(() => {
    const options = balances.data ?? [];
    if (!options.length) return;
    setLeaveForm((current) => {
      if (
        current.leave_type_id &&
        options.some(
          (balance) =>
            String(balance.leave_type_id) === String(current.leave_type_id),
        )
      ) {
        return current;
      }
      return { ...current, leave_type_id: String(options[0].leave_type_id) };
    });
  }, [balances.data]);

  const requestedDays = dayCount(leaveForm.start_date, leaveForm.end_date);

  const submitLeave = async (event) => {
    event.preventDefault();
    setSubmitError(null);
    setGateSuccess(null);
    if (!numericEmployeeId) {
      setSubmitError("Select an employee first.");
      return;
    }
    if (!leaveForm.leave_type_id) {
      setSubmitError("Select a leave type.");
      return;
    }
    if (!requestedDays) {
      setSubmitError("End date must be on or after start date.");
      return;
    }
    setSubmitting(true);
    try {
      const result = await leaveApi.submit({
        employee_id: numericEmployeeId,
        leave_type_id: Number(leaveForm.leave_type_id),
        start_date: leaveForm.start_date,
        end_date: leaveForm.end_date,
        reason: leaveForm.reason.trim(),
      });
      setSubmission(result);
      setLeaveForm((current) => ({ ...current, reason: "" }));
      requests.reload();
      balances.reload();
    } catch (error) {
      setSubmitError(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  };

  const openGate = async (request) => {
    setGateBusyId(request.id);
    setGateError(null);
    setGateSuccess(null);
    try {
      const result = await leaveApi.openGate(request.id);
      setGateSuccess(result);
      requests.reload();
    } catch (error) {
      setGateError(errorMessage(error));
    } finally {
      setGateBusyId(null);
    }
  };

  const markAttendance = async (event) => {
    event.preventDefault();
    setAttendanceError(null);
    setAttendanceSuccess(null);
    if (!numericEmployeeId) {
      setAttendanceError("Select an employee first.");
      return;
    }
    setAttendanceBusy(true);
    try {
      const result = await attendanceApi.mark({
        employee_id: numericEmployeeId,
        date: attendanceForm.date,
        status: attendanceForm.status,
        check_in:
          attendanceForm.status === "present" ||
          attendanceForm.status === "late" ||
          attendanceForm.status === "remote" ||
          attendanceForm.status === "half_day"
            ? attendanceForm.check_in || null
            : null,
        check_out:
          attendanceForm.status === "present" ||
          attendanceForm.status === "late" ||
          attendanceForm.status === "remote" ||
          attendanceForm.status === "half_day"
            ? attendanceForm.check_out || null
            : null,
        notes: attendanceForm.notes.trim() || null,
      });
      setAttendanceSuccess(
        `Attendance for ${formatDate(result.date)} saved as ${titleCase(
          result.status,
        )}.`,
      );
      setAttendanceForm((current) => ({ ...current, notes: "" }));
      attendance.reload();
    } catch (error) {
      setAttendanceError(errorMessage(error));
    } finally {
      setAttendanceBusy(false);
    }
  };

  const requestColumns = [
    {
      key: "dates",
      header: "Dates",
      render: (row) => (
        <div>
          <p className="font-medium text-slate-800">
            {formatDate(row.start_date)} → {formatDate(row.end_date)}
          </p>
          <p className="text-xs text-slate-500">{formatDays(row.days)}</p>
        </div>
      ),
    },
    {
      key: "leave_type",
      header: "Leave type",
      render: (row) => row.leave_type?.name ?? "—",
    },
    {
      key: "reason",
      header: "Reason",
      className: "table-td max-w-xs whitespace-normal",
      render: (row) => <span className="text-slate-600">{row.reason}</span>,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <StatusBadge status={row.status} map={LEAVE_STATUS_STYLES} />
      ),
    },
    {
      key: "approval",
      header: "Approval",
      render: (row) =>
        row.approval_id ? (
          <span className="text-xs text-slate-600">#{row.approval_id}</span>
        ) : (
          <span className="text-xs text-slate-400">Not opened</span>
        ),
    },
    {
      key: "actions",
      header: "",
      render: (row) =>
        row.status === "pending" ? (
          <button
            type="button"
            className="btn-secondary px-2.5 py-1.5 text-xs"
            onClick={() => openGate(row)}
            disabled={gateBusyId === row.id}
          >
            {gateBusyId === row.id ? "Opening..." : "Open approval gate"}
          </button>
        ) : null,
    },
  ];

  const attendanceColumns = [
    {
      key: "date",
      header: "Date",
      render: (row) => (
        <div>
          <p className="font-medium text-slate-800">{formatDate(row.date)}</p>
          <p className="text-xs text-slate-500">
            {new Date(`${row.date}T00:00:00`).toLocaleDateString(undefined, {
              weekday: "long",
            })}
          </p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <StatusBadge status={row.status} map={ATTENDANCE_STATUS_STYLES} />
      ),
    },
    { key: "check_in", header: "Check in", render: (row) => formatTime(row.check_in) },
    {
      key: "check_out",
      header: "Check out",
      render: (row) => formatTime(row.check_out),
    },
    { key: "source", header: "Source", render: (row) => titleCase(row.source) },
    {
      key: "notes",
      header: "Notes",
      className: "table-td max-w-xs whitespace-normal",
      render: (row) => row.notes ?? "—",
    },
  ];

  const activeSubmission = gateSuccess || submission;

  return (
    <>
      <PageHeader
        eyebrow="Attendance & Leave agent"
        title="Attendance & leave"
        description="Rules validate balances and overlaps; the LLM (when configured) only drafts rationale. Every decision passes through the approval inbox before balances or attendance change."
        actions={
          <Link to="/approvals" className="btn-primary">
            Approval inbox
          </Link>
        }
      />

      <section className="card p-5">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <label className="label" htmlFor="employee">
              Employee
            </label>
            <select
              id="employee"
              className="input"
              value={employeeId}
              onChange={(event) => {
                setEmployeeId(event.target.value);
                setSubmission(null);
                setGateSuccess(null);
              }}
              disabled={employees.loading}
            >
              {!employees.data?.items?.length ? (
                <option value="">Loading employees...</option>
              ) : null}
              {employees.data?.items?.map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.full_name} · {employee.employee_code}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="year">
              Balance year
            </label>
            <select
              id="year"
              className="input"
              value={year}
              onChange={(event) => setYear(Number(event.target.value))}
            >
              {[0, -1, 1].map((offset) => {
                const value = new Date().getFullYear() + offset;
                return (
                  <option key={value} value={value}>
                    {value}
                  </option>
                );
              })}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="attendance-from">
              Attendance from
            </label>
            <input
              id="attendance-from"
              type="date"
              className="input"
              value={dateFrom}
              max={dateTo}
              onChange={(event) => setDateFrom(event.target.value)}
            />
          </div>
          <div>
            <label className="label" htmlFor="attendance-to">
              Attendance to
            </label>
            <input
              id="attendance-to"
              type="date"
              className="input"
              value={dateTo}
              min={dateFrom}
              onChange={(event) => setDateTo(event.target.value)}
            />
          </div>
        </div>
        {employees.error ? (
          <div className="mt-3">
            <ErrorAlert>{errorMessage(employees.error)}</ErrorAlert>
          </div>
        ) : null}
        {selectedEmployee ? (
          <p className="mt-3 text-xs text-slate-500">
            Viewing {selectedEmployee.full_name} ({selectedEmployee.email}) ·{" "}
            {selectedEmployee.department?.name ?? "No department"} ·{" "}
            {titleCase(selectedEmployee.status)}
          </p>
        ) : null}
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="card lg:col-span-1">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">Leave balances</h2>
            <p className="text-xs text-slate-500">
              Read-only until an approval is applied.
            </p>
          </div>
          <div className="space-y-4 px-5 py-4">
            {balances.loading ? (
              <LoadingSpinner label="Loading balances..." />
            ) : balances.error ? (
              <ErrorAlert>{errorMessage(balances.error)}</ErrorAlert>
            ) : balances.data?.length ? (
              balances.data.map((balance) => {
                const entitled = Number(balance.entitled) || 0;
                const remaining = Number(balance.remaining) || 0;
                const used = Number(balance.used) || 0;
                const percent = entitled
                  ? Math.max(0, Math.min(100, (remaining / entitled) * 100))
                  : 0;
                return (
                  <div key={balance.id}>
                    <div className="flex items-baseline justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-slate-800">
                          {balance.leave_type?.name ?? "Leave"}
                        </p>
                        <p className="text-xs text-slate-500">
                          {balance.leave_type?.code} · {balance.year}
                        </p>
                      </div>
                      <p className="text-lg font-bold text-slate-900">
                        {remaining}
                        <span className="ml-1 text-xs font-medium text-slate-400">
                          / {entitled}
                        </span>
                      </p>
                    </div>
                    <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
                      <div
                        className="h-full rounded-full bg-brand-500"
                        style={{ width: `${percent}%` }}
                      />
                    </div>
                    <p className="mt-1 text-[11px] text-slate-400">
                      Used {used} day(s) · remaining {remaining}
                    </p>
                  </div>
                );
              })
            ) : (
              <EmptyState
                title="No balances"
                description="This employee has no leave balances for the selected year."
              />
            )}
          </div>
        </section>

        <section className="card lg:col-span-2">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">
              Submit a leave request
            </h2>
            <p className="text-xs text-slate-500">
              Submission only opens the approval gate. No balance or attendance
              changes happen yet.
            </p>
          </div>
          <form className="space-y-4 px-5 py-4" onSubmit={submitLeave}>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className="label" htmlFor="leave-type">
                  Leave type
                </label>
                <select
                  id="leave-type"
                  className="input"
                  value={leaveForm.leave_type_id}
                  onChange={(event) =>
                    setLeaveForm((current) => ({
                      ...current,
                      leave_type_id: event.target.value,
                    }))
                  }
                  disabled={!balances.data?.length}
                  required
                >
                  {!balances.data?.length ? (
                    <option value="">No tracked leave types</option>
                  ) : null}
                  {balances.data?.map((balance) => (
                    <option
                      key={balance.leave_type_id}
                      value={balance.leave_type_id}
                    >
                      {balance.leave_type?.name} ({balance.leave_type?.code}) ·{" "}
                      {balance.remaining} left
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="label" htmlFor="reason">
                  Reason
                </label>
                <input
                  id="reason"
                  className="input"
                  value={leaveForm.reason}
                  onChange={(event) =>
                    setLeaveForm((current) => ({
                      ...current,
                      reason: event.target.value,
                    }))
                  }
                  placeholder="Family function"
                  minLength={3}
                  maxLength={2000}
                  required
                />
              </div>
              <div>
                <label className="label" htmlFor="start-date">
                  Start date
                </label>
                <input
                  id="start-date"
                  type="date"
                  className="input"
                  value={leaveForm.start_date}
                  onChange={(event) =>
                    setLeaveForm((current) => ({
                      ...current,
                      start_date: event.target.value,
                    }))
                  }
                  required
                />
              </div>
              <div>
                <label className="label" htmlFor="end-date">
                  End date
                </label>
                <input
                  id="end-date"
                  type="date"
                  className="input"
                  value={leaveForm.end_date}
                  min={leaveForm.start_date}
                  onChange={(event) =>
                    setLeaveForm((current) => ({
                      ...current,
                      end_date: event.target.value,
                    }))
                  }
                  required
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-slate-50 px-3 py-2">
              <p className="text-sm text-slate-600">
                Calendar days requested:{" "}
                <span className="font-semibold text-slate-900">
                  {requestedDays ?? "—"}
                </span>
              </p>
              <button
                type="submit"
                className="btn-primary"
                disabled={submitting || !balances.data?.length}
              >
                {submitting ? "Running agent..." : "Submit & open approval gate"}
              </button>
            </div>

            {submitError ? <ErrorAlert>{submitError}</ErrorAlert> : null}
          </form>
        </section>
      </div>

      {activeSubmission ? (
        <section className="card border-brand-100 p-5">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Approval gate opened
              </h2>
              <p className="text-xs text-slate-500">
                Leave request #{activeSubmission.request.id} is still pending. An
                HR decision is required before any side effect.
              </p>
            </div>
            <div className="flex flex-wrap gap-2">
              <Link to="/approvals" className="btn-primary">
                Decide in inbox
              </Link>
              {activeSubmission.workflow?.thread_id ? (
                <Link
                  to={`/workflows/${activeSubmission.workflow.thread_id}`}
                  className="btn-secondary"
                >
                  Workflow timeline
                </Link>
              ) : null}
            </div>
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-3">
            <div className="rounded-xl border border-slate-200 p-4 lg:col-span-1">
              <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                Request summary
              </p>
              <p className="mt-2 text-lg font-semibold text-slate-900">
                {activeSubmission.request.leave_type?.name}
              </p>
              <p className="text-sm text-slate-600">
                {formatDate(activeSubmission.request.start_date)} →{" "}
                {formatDate(activeSubmission.request.end_date)}
              </p>
              <p className="text-sm text-slate-600">
                {formatDays(activeSubmission.request.days)} ·{" "}
                {activeSubmission.request.employee_name}
              </p>
              <div className="mt-3 flex items-center gap-2">
                <StatusBadge
                  status={activeSubmission.request.status}
                  map={LEAVE_STATUS_STYLES}
                />
                <span className="text-xs text-slate-500">
                  Approval #{activeSubmission.approval.id} ·{" "}
                  {activeSubmission.approval.status}
                </span>
              </div>
              <p className="mt-3 rounded-lg bg-slate-50 p-2 text-xs text-slate-600">
                {activeSubmission.request.reason}
              </p>
            </div>
            <div className="lg:col-span-2">
              <LeaveRecommendation
                recommendation={activeSubmission.recommendation}
              />
            </div>
          </div>
        </section>
      ) : null}

      <section className="card">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Leave requests
            </h2>
            <p className="text-xs text-slate-500">
              Pending requests can open (or reuse) their approval gate.
            </p>
          </div>
          <button
            type="button"
            className="btn-ghost text-xs"
            onClick={requests.reload}
          >
            Refresh
          </button>
        </div>
        <div className="px-5 py-4">
          {gateError ? (
            <div className="mb-3">
              <ErrorAlert>{gateError}</ErrorAlert>
            </div>
          ) : null}
          {requests.loading ? (
            <LoadingSpinner label="Loading leave requests..." />
          ) : requests.error ? (
            <ErrorAlert>{errorMessage(requests.error)}</ErrorAlert>
          ) : (
            <DataTable
              columns={requestColumns}
              rows={requests.data?.items ?? []}
              emptyTitle="No leave requests"
              emptyDescription="Submit a request above to open the first approval gate."
            />
          )}
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="card lg:col-span-1">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">
              Mark attendance
            </h2>
            <p className="text-xs text-slate-500">
              Manual HR corrections are audited immediately.
            </p>
          </div>
          <form className="space-y-3 px-5 py-4" onSubmit={markAttendance}>
            <div>
              <label className="label" htmlFor="attendance-date">
                Date
              </label>
              <input
                id="attendance-date"
                type="date"
                className="input"
                value={attendanceForm.date}
                onChange={(event) =>
                  setAttendanceForm((current) => ({
                    ...current,
                    date: event.target.value,
                  }))
                }
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="attendance-status">
                Status
              </label>
              <select
                id="attendance-status"
                className="input"
                value={attendanceForm.status}
                onChange={(event) =>
                  setAttendanceForm((current) => ({
                    ...current,
                    status: event.target.value,
                  }))
                }
              >
                {ATTENDANCE_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {titleCase(status)}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="label" htmlFor="check-in">
                  Check in
                </label>
                <input
                  id="check-in"
                  type="time"
                  className="input"
                  value={attendanceForm.check_in}
                  onChange={(event) =>
                    setAttendanceForm((current) => ({
                      ...current,
                      check_in: event.target.value,
                    }))
                  }
                />
              </div>
              <div>
                <label className="label" htmlFor="check-out">
                  Check out
                </label>
                <input
                  id="check-out"
                  type="time"
                  className="input"
                  value={attendanceForm.check_out}
                  onChange={(event) =>
                    setAttendanceForm((current) => ({
                      ...current,
                      check_out: event.target.value,
                    }))
                  }
                />
              </div>
            </div>
            <div>
              <label className="label" htmlFor="attendance-notes">
                Notes
              </label>
              <input
                id="attendance-notes"
                className="input"
                value={attendanceForm.notes}
                onChange={(event) =>
                  setAttendanceForm((current) => ({
                    ...current,
                    notes: event.target.value,
                  }))
                }
                maxLength={500}
                placeholder="Optional"
              />
            </div>
            {attendanceError ? (
              <ErrorAlert>{attendanceError}</ErrorAlert>
            ) : null}
            {attendanceSuccess ? (
              <SuccessAlert>{attendanceSuccess}</SuccessAlert>
            ) : null}
            <button
              type="submit"
              className="btn-primary w-full"
              disabled={attendanceBusy}
            >
              {attendanceBusy ? "Saving..." : "Save attendance"}
            </button>
          </form>
        </section>

        <section className="card lg:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 px-5 py-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900">
                Attendance records
              </h2>
              <p className="text-xs text-slate-500">
                {formatDate(dateFrom)} → {formatDate(dateTo)}
              </p>
            </div>
            <button
              type="button"
              className="btn-ghost text-xs"
              onClick={attendance.reload}
            >
              Refresh
            </button>
          </div>
          <div className="px-5 py-4">
            {attendance.loading ? (
              <LoadingSpinner label="Loading attendance..." />
            ) : attendance.error ? (
              <ErrorAlert>{errorMessage(attendance.error)}</ErrorAlert>
            ) : (
              <DataTable
                columns={attendanceColumns}
                rows={attendance.data?.items ?? []}
                emptyTitle="No attendance records"
                emptyDescription="Try a wider date range or mark attendance manually."
              />
            )}
          </div>
        </section>
      </div>
    </>
  );
}
