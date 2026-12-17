import { useMemo } from "react";

import { meApi } from "../api/endpoints";
import AttendanceTable from "../components/AttendanceTable";
import InlineAlert from "../components/InlineAlert";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import { useApi } from "../hooks/useApi";
import { ATTENDANCE_STATUSES } from "../lib/constants";
import { errorMessage, titleCase } from "../lib/format";

const PAGE_SIZE = 200;

export default function EmployeeAttendancePage() {
  const attendance = useApi(
    () => meApi.attendance({ page: 1, page_size: PAGE_SIZE }),
    [],
  );

  const records = useMemo(
    () => attendance.data?.items ?? [],
    [attendance.data],
  );

  const summary = useMemo(() => {
    const counts = {};
    for (const record of records) {
      counts[record.status] = (counts[record.status] ?? 0) + 1;
    }
    return ATTENDANCE_STATUSES.map((status) => ({
      status,
      count: counts[status] ?? 0,
    }));
  }, [records]);

  return (
    <>
      <PageHeader
        eyebrow="Employee self-service"
        title="My attendance"
        description="Your own attendance records only. Approved leave is marked here automatically by HR."
      />

      {attendance.error ? (
        <InlineAlert>{errorMessage(attendance.error)}</InlineAlert>
      ) : null}

      {attendance.loading ? (
        <LoadingSpinner label="Loading your attendance..." />
      ) : (
        <>
          <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
            {summary.map(({ status, count }) => (
              <div key={status} className="card px-4 py-3">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
                  {titleCase(status)}
                </p>
                <p className="mt-1 text-xl font-bold text-slate-900">{count}</p>
              </div>
            ))}
          </section>

          <section className="card">
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  Attendance history
                </h2>
                <p className="text-xs text-slate-500">
                  Latest {Math.min(records.length, PAGE_SIZE)} records, newest first.
                </p>
              </div>
              <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
                {attendance.data?.total ?? 0} total
              </span>
            </div>
            <AttendanceTable
              records={records}
              emptyTitle="No attendance records yet"
              emptyDescription="Records appear here once HR marks attendance or leave is approved."
            />
          </section>
        </>
      )}
    </>
  );
}
