import { formatDays } from "../lib/format";

export default function LeaveBalanceCard({ balance }) {
  const remaining = Number(balance.remaining);
  const entitled = Number(balance.entitled) || 1;
  const pct = Math.max(0, Math.min(100, Math.round((remaining / entitled) * 100)));
  return (
    <div className="card px-5 py-4">
      <div className="flex items-center justify-between">
        <p className="text-sm font-semibold text-slate-800">
          {balance.leave_type?.name ?? "Leave"}
        </p>
        <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-semibold text-slate-600">
          {balance.leave_type?.code}
        </span>
      </div>
      <p className="mt-2 text-2xl font-bold text-slate-900">
        {formatDays(remaining)}
      </p>
      <p className="text-xs text-slate-500">
        remaining of {formatDays(balance.entitled)} · {formatDays(balance.used)} used
      </p>
      <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
        <div
          className="h-full rounded-full bg-brand-500"
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
