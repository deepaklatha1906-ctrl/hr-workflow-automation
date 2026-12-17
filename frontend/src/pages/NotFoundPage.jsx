import { Link } from "react-router-dom";

export default function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center text-center">
      <p className="text-sm font-semibold uppercase tracking-wide text-brand-600">
        404
      </p>
      <h1 className="mt-2 text-3xl font-bold text-slate-900">Page not found</h1>
      <p className="mt-2 max-w-md text-sm text-slate-500">
        That route does not exist. Head back to the dashboard to explore the
        four HR agents, approval gates and the audit trail.
      </p>
      <Link to="/" className="btn-primary mt-5">
        Back to dashboard
      </Link>
    </div>
  );
}
