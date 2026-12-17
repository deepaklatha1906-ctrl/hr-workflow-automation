import { meApi } from "../api/endpoints";
import InlineAlert from "../components/InlineAlert";
import LeaveRequestsTable from "../components/LeaveRequestsTable";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import { useApi } from "../hooks/useApi";
import { errorMessage } from "../lib/format";

const PAGE_CONFIG = {
  pending: {
    title: "Pending requests",
    description:
      "Requests you have sent that are still waiting for an HR decision. You can track them here; HR approves or rejects them from the Approvals inbox.",
    emptyTitle: "No pending requests",
    emptyDescription:
      "All your requests are decided. Apply for leave to send a new one.",
  },
  approved: {
    title: "Approved requests",
    description:
      "Leave that HR has approved. Approved days are deducted from your balance and marked in your attendance.",
    emptyTitle: "No approved requests",
    emptyDescription:
      "Once HR approves one of your requests it will be listed here.",
  },
};

const PAGE_SIZE = 100;

export default function EmployeeLeaveListPage({ status }) {
  const config = PAGE_CONFIG[status];
  const requests = useApi(
    () => meApi.leaveRequests({ status, page: 1, page_size: PAGE_SIZE }),
    [status],
  );

  return (
    <>
      <PageHeader
        eyebrow="Employee self-service"
        title={config.title}
        description={config.description}
      />

      {requests.error ? <InlineAlert>{errorMessage(requests.error)}</InlineAlert> : null}

      {requests.loading ? (
        <LoadingSpinner label={`Loading ${status} requests...`} />
      ) : (
        <section className="card">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
            <h2 className="text-sm font-semibold text-slate-900">
              {config.title}
            </h2>
            <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-600">
              {requests.data?.total ?? 0} request
              {(requests.data?.total ?? 0) === 1 ? "" : "s"}
            </span>
          </div>
          <LeaveRequestsTable
            requests={requests.data?.items ?? []}
            emptyTitle={config.emptyTitle}
            emptyDescription={config.emptyDescription}
          />
        </section>
      )}
    </>
  );
}
