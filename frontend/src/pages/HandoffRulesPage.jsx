import { useMemo, useState } from "react";

import { handoffRulesApi } from "../api/endpoints";
import DataTable from "../components/DataTable";
import EmptyState from "../components/EmptyState";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import { useApi } from "../hooks/useApi";
import { useAuth } from "../hooks/useAuth";
import { errorMessage, titleCase } from "../lib/format";

const AGENT_LABELS = {
  recruitment: "Recruitment",
  hr_operations: "HR Operations",
  attendance_leave: "Attendance & Leave",
  employee_relations: "Employee Relations",
};

const AGENT_STYLES = {
  recruitment: "bg-indigo-100 text-indigo-800 ring-indigo-200",
  hr_operations: "bg-sky-100 text-sky-800 ring-sky-200",
  attendance_leave: "bg-violet-100 text-violet-800 ring-violet-200",
  employee_relations: "bg-amber-100 text-amber-800 ring-amber-200",
};

function agentLabel(agent) {
  return AGENT_LABELS[agent] || titleCase(agent);
}

function ConditionCell({ condition }) {
  const keys = condition ? Object.keys(condition) : [];
  if (!keys.length) {
    return <span className="text-xs text-slate-500">Always matches</span>;
  }
  return (
    <code className="block max-w-[280px] overflow-x-auto whitespace-nowrap rounded bg-slate-100 px-2 py-1 text-[11px] text-slate-700">
      {JSON.stringify(condition)}
    </code>
  );
}

function AgentBadge({ agent }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${
        AGENT_STYLES[agent] || "bg-slate-100 text-slate-700 ring-slate-200"
      }`}
    >
      {agentLabel(agent)}
    </span>
  );
}

function GateBadge({ required }) {
  return required ? (
    <span className="inline-flex items-center rounded-full bg-rose-100 px-2.5 py-0.5 text-xs font-semibold text-rose-800 ring-1 ring-inset ring-rose-200">
      Human approval
    </span>
  ) : (
    <span className="inline-flex items-center rounded-full bg-emerald-100 px-2.5 py-0.5 text-xs font-semibold text-emerald-800 ring-1 ring-inset ring-emerald-200">
      Automatic
    </span>
  );
}

function Toggle({ rule, enabled, busy, onChange }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={rule.active}
      aria-label={`${rule.active ? "Disable" : "Enable"} rule ${rule.id}`}
      disabled={!enabled || busy}
      onClick={() => onChange(rule, !rule.active)}
      className={`relative inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors ${
        rule.active ? "bg-emerald-500" : "bg-slate-300"
      } ${!enabled ? "cursor-not-allowed opacity-50" : ""} ${
        busy ? "opacity-60" : ""
      }`}
    >
      <span
        className={`inline-block h-4 w-4 transform rounded-full bg-white shadow transition-transform ${
          rule.active ? "translate-x-6" : "translate-x-1"
        }`}
      />
    </button>
  );
}

export default function HandoffRulesPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === "hr_admin";

  const [triggerEvent, setTriggerEvent] = useState("");
  const [activeFilter, setActiveFilter] = useState("all");
  const [busyId, setBusyId] = useState(null);
  const [notice, setNotice] = useState(null);
  const [error, setError] = useState(null);

  const rules = useApi(
    () =>
      handoffRulesApi.list({
        trigger_event: triggerEvent || undefined,
        active:
          activeFilter === "all" ? undefined : activeFilter === "active",
      }),
    [triggerEvent, activeFilter],
  );

  const allRules = useApi(() => handoffRulesApi.list(), []);

  const items = rules.data?.items || [];
  const everything = allRules.data?.items || [];

  const triggerOptions = useMemo(() => {
    const unique = new Set(everything.map((rule) => rule.trigger_event));
    return Array.from(unique).sort();
  }, [everything]);

  const stats = useMemo(() => {
    const active = everything.filter((rule) => rule.active).length;
    const gated = everything.filter((rule) => rule.requires_approval).length;
    return {
      total: everything.length,
      active,
      disabled: everything.length - active,
      gated,
    };
  }, [everything]);

  const toggle = async (rule, nextActive) => {
    setBusyId(rule.id);
    setError(null);
    setNotice(null);
    try {
      const updated = await handoffRulesApi.update(rule.id, nextActive);
      setNotice(
        `Rule #${updated.id} (${updated.trigger_event}) ${
          updated.active ? "enabled" : "disabled"
        }. Routing changes apply to the next matching event.`,
      );
      rules.reload();
      allRules.reload();
    } catch (toggleError) {
      setError(errorMessage(toggleError));
    } finally {
      setBusyId(null);
    }
  };

  const columns = useMemo(
    () => [
      {
        key: "trigger_event",
        header: "Trigger event",
        className: "min-w-[200px]",
        render: (row) => (
          <span className="font-mono text-xs text-slate-800">{row.trigger_event}</span>
        ),
      },
      {
        key: "condition",
        header: "Condition",
        className: "min-w-[200px]",
        render: (row) => <ConditionCell condition={row.condition_json} />,
      },
      {
        key: "target_agent",
        header: "Target agent",
        className: "w-52",
        render: (row) => <AgentBadge agent={row.target_agent} />,
      },
      {
        key: "requires_approval",
        header: "Gate",
        className: "w-40",
        render: (row) => <GateBadge required={row.requires_approval} />,
      },
      {
        key: "priority",
        header: "Priority",
        className: "w-20",
        render: (row) => (
          <span className="font-mono text-xs text-slate-600">{row.priority}</span>
        ),
      },
      {
        key: "description",
        header: "Description",
        className: "min-w-[240px]",
        render: (row) => (
          <span className="text-sm text-slate-600">{row.description || "—"}</span>
        ),
      },
      {
        key: "active",
        header: "Enabled",
        className: "w-24",
        render: (row) => (
          <Toggle
            rule={row}
            enabled={isAdmin}
            busy={busyId === row.id}
            onChange={toggle}
          />
        ),
      },
    ],
    [busyId, isAdmin],
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Declarative Routing"
        title="Handoff Rules"
        description="Cross-agent handoffs are decided only by this database table, never by an LLM. Each event is matched against active rules in priority order; the winning rule's target agent and approval gate are recorded in the audit trail."
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {[
          { label: "Rules", value: stats.total },
          { label: "Enabled", value: stats.active },
          { label: "Disabled", value: stats.disabled },
          { label: "Approval-gated", value: stats.gated },
        ].map((metric) => (
          <div key={metric.label} className="card">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">
              {metric.label}
            </p>
            <p className="mt-2 text-2xl font-bold text-slate-900">{metric.value}</p>
          </div>
        ))}
      </div>

      {!isAdmin ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
          You are signed in as an HR Executive. The routing table is read-only for
          your role; only an HR Admin can enable or disable a rule.
        </div>
      ) : null}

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

      {error ? (
        <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
          {error}
        </p>
      ) : null}

      <section className="card">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
          <div className="flex flex-wrap items-end gap-3">
            <div>
              <label className="label" htmlFor="rule-trigger">
                Trigger event
              </label>
              <select
                id="rule-trigger"
                className="input w-64"
                value={triggerEvent}
                onChange={(event) => setTriggerEvent(event.target.value)}
              >
                <option value="">All events</option>
                {triggerOptions.map((event) => (
                  <option key={event} value={event}>
                    {event}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="label" htmlFor="rule-active">
                Status
              </label>
              <select
                id="rule-active"
                className="input w-40"
                value={activeFilter}
                onChange={(event) => setActiveFilter(event.target.value)}
              >
                <option value="all">All</option>
                <option value="active">Enabled</option>
                <option value="disabled">Disabled</option>
              </select>
            </div>
          </div>
          <button type="button" className="btn-ghost text-xs" onClick={rules.reload}>
            Refresh
          </button>
        </div>

        {rules.loading && !items.length ? (
          <LoadingSpinner label="Loading handoff rules…" />
        ) : rules.error ? (
          <EmptyState
            title="Could not load handoff rules"
            description={errorMessage(rules.error)}
          />
        ) : (
          <DataTable
            columns={columns}
            rows={items}
            emptyTitle="No rules match this filter"
            emptyDescription="Seeded rules arrive with the demo database; clear the filters to see them all."
          />
        )}
      </section>

      <section className="card">
        <h2 className="text-sm font-semibold text-slate-900">How routing resolves</h2>
        <ol className="mt-3 list-decimal space-y-2 pl-5 text-sm text-slate-600">
          <li>An agent publishes a domain event, e.g. <span className="font-mono text-xs">offer.accepted</span>.</li>
          <li>Active rules for that event are filtered by their JSON condition and sorted by priority, then id.</li>
          <li>The matching rule decides the target agent and whether a human approval gate is required.</li>
          <li>The outcome is written to the audit trail as <span className="font-mono text-xs">handoff.executed</span>, <span className="font-mono text-xs">handoff.no_match</span> or <span className="font-mono text-xs">handoff.unrouted</span>.</li>
        </ol>
      </section>
    </div>
  );
}
