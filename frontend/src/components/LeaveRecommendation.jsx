import { formatDays, titleCase } from "../lib/format";

export default function LeaveRecommendation({ recommendation }) {
  if (!recommendation) return null;
  const approved = recommendation.recommended_status === "approved";

  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50/60 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span
            className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${
              approved
                ? "bg-emerald-100 text-emerald-800 ring-emerald-200"
                : "bg-rose-100 text-rose-800 ring-rose-200"
            }`}
          >
            Agent recommends {recommendation.recommended_status}
          </span>
          <span className="text-xs text-slate-500">
            {recommendation.leave_type_code} · {formatDays(recommendation.days)}
          </span>
        </div>
        <span className="text-xs text-slate-500">
          Balance {recommendation.balance_before} → {recommendation.balance_after}
        </span>
      </div>

      <p className="mt-3 text-sm leading-relaxed text-slate-700">
        {recommendation.rationale}
      </p>

      <ul className="mt-3 grid gap-1.5 sm:grid-cols-2">
        {recommendation.checks?.map((check) => (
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

      <p className="mt-3 text-[11px] text-slate-400">
        Rationale source: {recommendation.rationale_source} · confidence{" "}
        {Math.round(Number(recommendation.confidence) * 100)}% · this is a
        recommendation only, HR must approve before any balance or attendance
        changes.
      </p>
    </div>
  );
}
