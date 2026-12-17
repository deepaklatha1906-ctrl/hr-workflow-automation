import { useState } from "react";
import { Link } from "react-router-dom";

import { meApi } from "../api/endpoints";
import InlineAlert from "../components/InlineAlert";
import PageHeader from "../components/PageHeader";
import {
  TICKET_CATEGORIES,
  TICKET_CATEGORY_LABELS,
} from "../lib/constants";
import { errorMessage } from "../lib/format";

const INITIAL = { category: "grievance", subject: "", description: "" };

export default function EmployeeRaiseComplaintPage() {
  const [form, setForm] = useState(INITIAL);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [created, setCreated] = useState(null);

  const update = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setCreated(null);
    try {
      const ticket = await meApi.raiseTicket(form);
      setCreated(ticket);
      setForm((current) => ({ ...INITIAL, category: current.category }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="Employee self-service"
        title="Raise a complaint"
        description="Send a complaint, helpdesk issue or request to HR. It is queued for the Employee Relations agent and only high-severity grievances need an HR approval before escalation."
      />

      <div className="grid gap-6 xl:grid-cols-3">
        <section className="card xl:col-span-2">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">Complaint details</h2>
            <p className="text-xs text-slate-500">
              Describe what happened and where. HR and the employee relations team
              can see it.
            </p>
          </div>
          <form className="grid gap-4 px-5 py-4" onSubmit={submit}>
            <div>
              <label className="label" htmlFor="ticket-category">
                Category
              </label>
              <select
                id="ticket-category"
                className="input"
                value={form.category}
                onChange={update("category")}
              >
                {TICKET_CATEGORIES.map((category) => (
                  <option key={category} value={category}>
                    {TICKET_CATEGORY_LABELS[category] ?? category}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="ticket-subject">
                Subject
              </label>
              <input
                id="ticket-subject"
                className="input"
                value={form.subject}
                onChange={update("subject")}
                minLength={3}
                maxLength={200}
                required
                placeholder="Short summary of the complaint"
              />
            </div>
            <div>
              <label className="label" htmlFor="ticket-description">
                Description
              </label>
              <textarea
                id="ticket-description"
                className="input min-h-[120px]"
                value={form.description}
                onChange={update("description")}
                minLength={10}
                maxLength={5000}
                required
                placeholder="What happened? Include dates, people involved and any evidence you have."
              />
            </div>
            <InlineAlert>{error}</InlineAlert>
            {created ? (
              <InlineAlert tone="success">
                Complaint #{created.id} raised with status “{created.status}”.{" "}
                <Link
                  to="/me/complaints"
                  className="font-semibold underline"
                >
                  Track it in My Complaints
                </Link>
                .
              </InlineAlert>
            ) : null}
            <div>
              <button type="submit" className="btn-primary" disabled={busy}>
                {busy ? "Sending to HR..." : "Raise complaint"}
              </button>
            </div>
          </form>
        </section>

        <section className="card h-fit">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">What happens next</h2>
          </div>
          <ol className="space-y-3 px-5 py-4 text-sm text-slate-600">
            <li>
              <span className="font-semibold text-slate-800">1. Queued.</span> Your
              complaint is stored with status <em>open</em>.
            </li>
            <li>
              <span className="font-semibold text-slate-800">2. Triaged.</span> HR or
              the Employee Relations agent classifies the category and severity.
            </li>
            <li>
              <span className="font-semibold text-slate-800">3. Decided.</span> A
              high-severity grievance opens an HR approval before escalation; other
              complaints are answered or resolved directly.
            </li>
            <li>
              <span className="font-semibold text-slate-800">4. Tracked.</span> The
              status and any resolution appear on{" "}
              <Link to="/me/complaints" className="font-semibold text-brand-600">
                My Complaints
              </Link>
              .
            </li>
          </ol>
        </section>
      </div>
    </>
  );
}
