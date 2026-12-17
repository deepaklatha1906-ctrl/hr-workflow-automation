import { titleCase } from "../lib/format";

export default function StatusBadge({ status, map = {}, label }) {
  const style =
    map[status] || "bg-slate-100 text-slate-700 ring-slate-200";
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${style}`}
    >
      {label || titleCase(status) || "Unknown"}
    </span>
  );
}
