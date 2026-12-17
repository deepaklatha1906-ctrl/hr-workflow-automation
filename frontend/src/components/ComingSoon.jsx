import { Link } from "react-router-dom";

import PageHeader from "./PageHeader";

export default function ComingSoon({ title, phase, description }) {
  return (
    <>
      <PageHeader
        eyebrow={`Planned for ${phase}`}
        title={title}
        description={description}
        actions={
          <Link to="/" className="btn-secondary">
            Back to dashboard
          </Link>
        }
      />
      <div className="card p-8 text-center">
        <span className="inline-flex rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
          {phase}
        </span>
        <h2 className="mt-3 text-lg font-semibold text-slate-900">
          This surface arrives in a later phase
        </h2>
        <p className="mx-auto mt-2 max-w-xl text-sm text-slate-500">
          P3 intentionally ships one complete vertical slice: the Attendance
          &amp; Leave agent with a human approval gate, an audit timeline and the
          React shell around them. {title} is scaffolded for the next phases.
        </p>
      </div>
    </>
  );
}
