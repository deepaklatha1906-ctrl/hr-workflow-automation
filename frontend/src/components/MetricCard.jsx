import Icon from "./Icon";

const TONES = {
  brand: "bg-brand-50 text-brand-700",
  amber: "bg-amber-50 text-amber-700",
  emerald: "bg-emerald-50 text-emerald-700",
  rose: "bg-rose-50 text-rose-700",
  slate: "bg-slate-100 text-slate-700",
  sky: "bg-sky-50 text-sky-700",
};

export default function MetricCard({ label, value, hint, tone = "brand", icon }) {
  return (
    <div className="card p-5">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
            {label}
          </p>
          <p className="mt-2 text-3xl font-bold tracking-tight text-slate-900">
            {value ?? "—"}
          </p>
        </div>
        {icon ? (
          <span
            className={`inline-flex h-10 w-10 items-center justify-center rounded-lg ${TONES[tone]}`}
          >
            <Icon name={icon} className="h-5 w-5" />
          </span>
        ) : null}
      </div>
      {hint ? <p className="mt-3 text-xs text-slate-500">{hint}</p> : null}
    </div>
  );
}
