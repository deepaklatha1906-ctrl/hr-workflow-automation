import EmptyState from "./EmptyState";
import StatusBadge from "./StatusBadge";

import { ATTENDANCE_STATUS_STYLES } from "../lib/constants";
import { formatDate, formatTime, titleCase } from "../lib/format";

const HEADERS = ["Date", "Status", "Check in", "Check out", "Source"];

export default function AttendanceTable({
  records,
  emptyTitle = "No attendance records",
  emptyDescription = "Attendance will appear here once it is marked.",
}) {
  if (!records?.length) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }
  return (
    <div className="overflow-x-auto">
      <table className="min-w-full text-sm">
        <thead>
          <tr className="border-b border-slate-100 text-left text-xs uppercase tracking-wide text-slate-400">
            {HEADERS.map((header) => (
              <th key={header} className="px-5 py-3">
                {header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {records.map((record) => (
            <tr key={record.id}>
              <td className="px-5 py-3 font-medium text-slate-800">
                {formatDate(record.date)}
              </td>
              <td className="px-5 py-3">
                <StatusBadge
                  status={record.status}
                  map={ATTENDANCE_STATUS_STYLES}
                />
              </td>
              <td className="px-5 py-3 text-slate-600">
                {formatTime(record.check_in)}
              </td>
              <td className="px-5 py-3 text-slate-600">
                {formatTime(record.check_out)}
              </td>
              <td className="px-5 py-3 text-slate-500">
                {titleCase(record.source)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
