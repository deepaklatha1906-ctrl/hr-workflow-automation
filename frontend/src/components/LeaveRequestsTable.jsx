import EmptyState from "./EmptyState";
import StatusBadge from "./StatusBadge";

import { LEAVE_STATUS_STYLES } from "../lib/constants";
import { formatDate, formatDateTime, formatDays } from "../lib/format";

const HEADERS = ["Type", "Dates", "Days", "Status", "Applied"];

export default function LeaveRequestsTable({
  requests,
  emptyTitle = "No leave requests",
  emptyDescription = "Leave requests will appear here.",
}) {
  if (!requests?.length) {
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
          {requests.map((request) => (
            <tr key={request.id}>
              <td className="px-5 py-3 font-medium text-slate-800">
                {request.leave_type?.name ?? "Leave"}
              </td>
              <td className="px-5 py-3 text-slate-600">
                {formatDate(request.start_date)} → {formatDate(request.end_date)}
              </td>
              <td className="px-5 py-3 text-slate-600">
                {formatDays(request.days)}
              </td>
              <td className="px-5 py-3">
                <StatusBadge status={request.status} map={LEAVE_STATUS_STYLES} />
              </td>
              <td className="px-5 py-3 text-slate-500">
                {formatDateTime(request.created_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
