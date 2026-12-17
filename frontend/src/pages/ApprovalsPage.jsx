import { useState } from "react";
import { Link } from "react-router-dom";

import { approvalsApi } from "../api/endpoints";
import ApprovalCard from "../components/ApprovalCard";
import ConfirmDialog from "../components/ConfirmDialog";
import EmptyState from "../components/EmptyState";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import { useApi } from "../hooks/useApi";
import { errorMessage } from "../lib/format";

const FILTERS = [
  { value: "pending", label: "Pending" },
  { value: "all", label: "All" },
  { value: "approved", label: "Approved" },
  { value: "edited", label: "Edited" },
  { value: "rejected", label: "Rejected" },
];

function dialogTitle(type) {
  if (type === "approve") return "Approve this action?";
  if (type === "reject") return "Reject this action?";
  return "Edit the payload and approve";
}

function dialogDescription(type, approval) {
  if (type === "approve") {
    return `Approval #${approval.id} will be recorded and the workflow resumes, applying the gated side effect exactly once.`;
  }
  if (type === "reject") {
    return `Approval #${approval.id} will be rejected. No balance, attendance or other side effect will be applied.`;
  }
  return "The edited JSON replaces the original proposal when the action is applied. The edit is recorded in the approval and audit trail.";
}

export default function ApprovalsPage() {
  const [filter, setFilter] = useState("pending");
  const [dialog, setDialog] = useState(null);
  const [comment, setComment] = useState("");
  const [editPayload, setEditPayload] = useState("");
  const [busy, setBusy] = useState(false);
  const [dialogError, setDialogError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [pageError, setPageError] = useState(null);

  const approvals = useApi(
    () =>
      approvalsApi.list({
        status: filter === "all" ? undefined : filter,
        page_size: 100,
      }),
    [filter],
  );

  const openDialog = (type, approval) => {
    setDialog({ type, approval });
    setComment("");
    setDialogError(null);
    setEditPayload(JSON.stringify(approval.effective_payload, null, 2));
  };

  const closeDialog = () => {
    if (busy) return;
    setDialog(null);
    setDialogError(null);
  };

  const confirm = async () => {
    if (!dialog) return;
    setBusy(true);
    setDialogError(null);
    setPageError(null);
    try {
      const { type, approval } = dialog;
      if (type === "approve") {
        await approvalsApi.approve(approval.id, comment.trim());
        setNotice(`Approval #${approval.id} approved and workflow resumed.`);
      } else if (type === "reject") {
        await approvalsApi.reject(approval.id, comment.trim());
        setNotice(
          `Approval #${approval.id} rejected. No side effect was applied.`,
        );
      } else {
        let parsed;
        try {
          parsed = JSON.parse(editPayload);
        } catch {
          throw new Error("The edited payload is not valid JSON.");
        }
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error("The edited payload must be a JSON object.");
        }
        await approvalsApi.editApprove(approval.id, parsed, comment.trim());
        setNotice(`Approval #${approval.id} edited and applied.`);
      }
      setDialog(null);
      approvals.reload();
    } catch (error) {
      setDialogError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const items = approvals.data?.items ?? [];

  return (
    <>
      <PageHeader
        eyebrow="Human-in-the-loop"
        title="Approval inbox"
        description="Approve, reject or edit-and-approve gated actions. The workflow resumes only after the decision is recorded; replays cannot apply the same action twice."
        actions={
          <Link to="/leave" className="btn-secondary">
            Submit leave
          </Link>
        }
      />

      {notice ? (
        <div className="flex items-start justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-800">
          <span>{notice}</span>
          <button
            type="button"
            className="text-xs font-semibold text-emerald-700 hover:text-emerald-900"
            onClick={() => setNotice(null)}
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {pageError ? (
        <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          {pageError}
        </p>
      ) : null}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1 rounded-lg border border-slate-200 bg-white p-1">
          {FILTERS.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => setFilter(option.value)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium transition-colors ${
                filter === option.value
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-3 text-xs text-slate-500">
          <span>
            {approvals.data?.total ?? "—"} approval
            {approvals.data?.total === 1 ? "" : "s"}
          </span>
          <button
            type="button"
            className="btn-ghost text-xs"
            onClick={approvals.reload}
          >
            Refresh
          </button>
        </div>
      </div>

      {approvals.loading ? (
        <LoadingSpinner label="Loading approvals..." />
      ) : approvals.error ? (
        <div className="card p-5">
          <p className="text-sm text-rose-700">
            {errorMessage(approvals.error)}
          </p>
          <button
            type="button"
            className="btn-secondary mt-3"
            onClick={approvals.reload}
          >
            Retry
          </button>
        </div>
      ) : items.length === 0 ? (
        <EmptyState
          title="Inbox is clear"
          description={
            filter === "pending"
              ? "No decisions are waiting. Submit a leave request to create one."
              : "No approvals match this filter."
          }
        />
      ) : (
        <div className="space-y-4">
          {items.map((approval) => (
            <ApprovalCard
              key={approval.id}
              approval={approval}
              busy={busy && dialog?.approval?.id === approval.id}
              onApprove={(item) => openDialog("approve", item)}
              onReject={(item) => openDialog("reject", item)}
              onEdit={(item) => openDialog("edit", item)}
            />
          ))}
        </div>
      )}

      <ConfirmDialog
        open={Boolean(dialog)}
        title={dialog ? dialogTitle(dialog.type) : ""}
        description={
          dialog ? dialogDescription(dialog.type, dialog.approval) : ""
        }
        confirmLabel={
          dialog?.type === "reject"
            ? "Reject action"
            : dialog?.type === "edit"
              ? "Save edit & approve"
              : "Approve action"
        }
        tone={dialog?.type === "reject" ? "danger" : "primary"}
        busy={busy}
        onCancel={closeDialog}
        onConfirm={confirm}
      >
        {dialog?.type === "edit" ? (
          <div>
            <label className="label" htmlFor="edited-payload">
              Edited payload (JSON)
            </label>
            <textarea
              id="edited-payload"
              className="input h-56 font-mono text-xs"
              value={editPayload}
              onChange={(event) => setEditPayload(event.target.value)}
              spellCheck={false}
            />
          </div>
        ) : null}

        <div className={dialog?.type === "edit" ? "mt-3" : ""}>
          <label className="label" htmlFor="decision-comment">
            Comment (optional)
          </label>
          <textarea
            id="decision-comment"
            className="input h-20"
            maxLength={2000}
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder="Why are you making this decision?"
          />
        </div>

        {dialogError ? (
          <p className="mt-3 rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
            {dialogError}
          </p>
        ) : null}
      </ConfirmDialog>
    </>
  );
}
