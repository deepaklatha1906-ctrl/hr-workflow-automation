import { useState } from "react";
import { Link } from "react-router-dom";

import { meApi } from "../api/endpoints";
import InlineAlert from "../components/InlineAlert";
import LeaveBalanceCard from "../components/LeaveBalanceCard";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import { useApi } from "../hooks/useApi";
import { errorMessage, formatDays, todayISO } from "../lib/format";

function dayCount(start, end) {
  if (!start || !end) return null;
  const from = new Date(`${start}T00:00:00`);
  const to = new Date(`${end}T00:00:00`);
  if (Number.isNaN(from.getTime()) || Number.isNaN(to.getTime()) || to < from) {
    return null;
  }
  return Math.round((to - from) / 86400000) + 1;
}

export default function EmployeeApplyLeavePage() {
  const year = new Date().getFullYear();
  const balances = useApi(() => meApi.balances(year), [year]);

  const [form, setForm] = useState({
    leave_type_id: "",
    start_date: todayISO(),
    end_date: todayISO(),
    reason: "",
  });
  const [busy, setBusy] = useState(false);
  const [formError, setFormError] = useState(null);
  const [success, setSuccess] = useState(null);

  const leaveTypes = balances.data ?? [];
  const days = dayCount(form.start_date, form.end_date);

  const update = (field) => (event) =>
    setForm((current) => ({ ...current, [field]: event.target.value }));

  const submit = async (event) => {
    event.preventDefault();
    if (!form.leave_type_id) {
      setFormError("Choose a leave type first.");
      return;
    }
    setBusy(true);
    setFormError(null);
    setSuccess(null);
    try {
      const submission = await meApi.applyLeave({
        leave_type_id: Number(form.leave_type_id),
        start_date: form.start_date,
        end_date: form.end_date,
        reason: form.reason,
      });
      setSuccess(
        `Leave request #${submission.request.id} sent to HR for approval.` +
          (submission.recommendation?.rationale
            ? ` Agent note: ${submission.recommendation.rationale}`
            : ""),
      );
      setForm((current) => ({ ...current, reason: "" }));
    } catch (error) {
      setFormError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="Employee self-service"
        title="Apply for leave"
        description="Your request goes to HR for approval. The Attendance & Leave agent checks your balance first; nothing changes until HR decides."
      />

      {balances.error ? <InlineAlert>{errorMessage(balances.error)}</InlineAlert> : null}

      <div className="grid gap-6 xl:grid-cols-3">
        <section className="card xl:col-span-2">
          <div className="border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">Leave request</h2>
            <p className="text-xs text-slate-500">
              All fields are required. Overlapping pending or approved leave is
              rejected automatically.
            </p>
          </div>
          <form className="grid gap-4 px-5 py-4 sm:grid-cols-2" onSubmit={submit}>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="leave-type">
                Leave type
              </label>
              <select
                id="leave-type"
                className="input"
                value={form.leave_type_id}
                onChange={update("leave_type_id")}
                required
              >
                <option value="">Select a leave type</option>
                {leaveTypes.map((balance) => (
                  <option key={balance.id} value={balance.leave_type_id}>
                    {balance.leave_type?.name} ({formatDays(balance.remaining)}{" "}
                    left)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="leave-start">
                From
              </label>
              <input
                id="leave-start"
                type="date"
                className="input"
                value={form.start_date}
                onChange={update("start_date")}
                required
              />
            </div>
            <div>
              <label className="label" htmlFor="leave-end">
                To
              </label>
              <input
                id="leave-end"
                type="date"
                className="input"
                value={form.end_date}
                onChange={update("end_date")}
                required
              />
            </div>
            <div className="sm:col-span-2">
              <label className="label" htmlFor="leave-reason">
                Reason
              </label>
              <textarea
                id="leave-reason"
                className="input min-h-[72px]"
                value={form.reason}
                onChange={update("reason")}
                minLength={3}
                maxLength={2000}
                required
                placeholder="Tell HR why you need this leave"
              />
            </div>
            <div className="sm:col-span-2 flex items-center justify-between gap-3">
              <p className="text-xs text-slate-500">
                {days ? `${days} day${days === 1 ? "" : "s"} requested` : "Pick a valid date range"}
              </p>
              <button type="submit" className="btn-primary" disabled={busy}>
                {busy ? "Sending to HR..." : "Apply for leave"}
              </button>
            </div>
            <div className="sm:col-span-2 space-y-2">
              <InlineAlert>{formError}</InlineAlert>
              <InlineAlert tone="success">{success}</InlineAlert>
              {success ? (
                <p className="text-xs text-slate-500">
                  Track it on the{" "}
                  <Link
                    to="/me/pending"
                    className="font-semibold text-brand-600 hover:text-brand-700"
                  >
                    pending requests
                  </Link>{" "}
                  page.
                </p>
              ) : null}
            </div>
          </form>
        </section>

        <section className="space-y-4">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">
              Your balances
            </h2>
            <p className="text-xs text-slate-500">
              Remaining leave for {year}.
            </p>
          </div>
          {balances.loading ? (
            <LoadingSpinner label="Loading balances..." />
          ) : leaveTypes.length ? (
            leaveTypes.map((balance) => (
              <LeaveBalanceCard key={balance.id} balance={balance} />
            ))
          ) : (
            <InlineAlert tone="info">
              No leave balances exist for your employee record yet. Contact HR.
            </InlineAlert>
          )}
        </section>
      </div>
    </>
  );
}
