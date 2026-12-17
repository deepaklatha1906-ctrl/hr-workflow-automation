import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { workflowsApi } from "../api/endpoints";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import WorkflowTimeline from "../components/WorkflowTimeline";
import { useApi } from "../hooks/useApi";
import { errorMessage } from "../lib/format";

export default function WorkflowPage() {
  const { threadId } = useParams();
  const navigate = useNavigate();
  const [lookup, setLookup] = useState(threadId ?? "");
  const [copied, setCopied] = useState(false);

  const timeline = useApi(
    () => (threadId ? workflowsApi.timeline(threadId) : Promise.resolve(null)),
    [threadId],
  );

  useEffect(() => {
    setLookup(threadId ?? "");
  }, [threadId]);

  const submitLookup = (event) => {
    event.preventDefault();
    const next = lookup.trim();
    if (next) navigate(`/workflows/${encodeURIComponent(next)}`);
  };

  const copy = async () => {
    if (!threadId) return;
    try {
      await navigator.clipboard.writeText(threadId);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      setCopied(false);
    }
  };

  return (
    <>
      <PageHeader
        eyebrow="Audit-ready workflow"
        title="Workflow timeline"
        description="The checkpointed LangGraph state, its approvals and every masked audit event for this thread."
        actions={
          threadId ? (
            <button type="button" className="btn-secondary" onClick={copy}>
              {copied ? "Copied" : "Copy thread ID"}
            </button>
          ) : null
        }
      />

      <form
        className="card flex flex-col gap-3 p-5 sm:flex-row sm:items-end"
        onSubmit={submitLookup}
      >
        <div className="flex-1">
          <label className="label" htmlFor="thread-lookup">
            Thread ID
          </label>
          <input
            id="thread-lookup"
            className="input font-mono text-xs"
            value={lookup}
            onChange={(event) => setLookup(event.target.value)}
            placeholder="leave_request-..."
          />
        </div>
        <button type="submit" className="btn-primary" disabled={!lookup.trim()}>
          Open timeline
        </button>
      </form>

      {!threadId ? (
        <p className="text-sm text-slate-500">
          Paste a thread ID from a leave submission to inspect its timeline.
        </p>
      ) : timeline.loading ? (
        <LoadingSpinner label="Loading workflow..." />
      ) : timeline.error ? (
        <div className="card p-5">
          <p className="text-sm text-rose-700">
            {timeline.error?.status === 404
              ? `No workflow found for thread ${threadId}.`
              : errorMessage(timeline.error)}
          </p>
          <button
            type="button"
            className="btn-secondary mt-3"
            onClick={timeline.reload}
          >
            Retry
          </button>
        </div>
      ) : (
        <WorkflowTimeline timeline={timeline.data} />
      )}
    </>
  );
}
