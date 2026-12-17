import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import {
  departmentsApi,
  employeesApi,
  documentsApi,
  onboardingApi,
} from "../api/endpoints";
import DataTable from "../components/DataTable";
import EmptyState from "../components/EmptyState";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import StatusBadge from "../components/StatusBadge";
import { useApi } from "../hooks/useApi";
import {
  DOCUMENT_STATUS_STYLES,
  ONBOARDING_STATUSES,
  ONBOARDING_STATUS_STYLES,
} from "../lib/constants";
import {
  errorMessage,
  formatDate,
  formatDateTime,
  titleCase,
  todayISO,
} from "../lib/format";

function Modal({ title, onClose, children, width = "max-w-2xl" }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
      <div
        className={`w-full ${width} max-h-[90vh] overflow-auto rounded-xl bg-white p-6 shadow-xl`}
      >
        <div className="mb-4 flex items-start justify-between gap-4">
          <h2 className="text-xl font-semibold text-slate-900">{title}</h2>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
            aria-label="Close dialog"
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function FormError({ children }) {
  if (!children) return null;
  return (
    <p className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
      {children}
    </p>
  );
}

function DocumentForm({ employees, document, onClose, onSubmit, submitting, error }) {
  const [form, setForm] = useState({
    employee_id: employees?.[0]?.id ? String(employees[0].id) : "",
    doc_type: "contract",
    title: document?.title || "",
    notes: document?.notes || "",
  });
  const [file, setFile] = useState(null);

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    if (!file) return;
    const data = new FormData();
    if (!document) {
      data.append("employee_id", form.employee_id);
      data.append("doc_type", form.doc_type);
    }
    data.append("title", form.title.trim());
    if (form.notes.trim()) data.append("notes", form.notes.trim());
    data.append("file", file);
    onSubmit(data);
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError>{error}</FormError>

      {!document ? (
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="label" htmlFor="doc-employee">Employee</label>
            <select
              id="doc-employee"
              className="input"
              value={form.employee_id}
              onChange={(event) => set("employee_id", event.target.value)}
              required
            >
              {(employees || []).map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.employee_code} — {employee.full_name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="label" htmlFor="doc-type">Document type</label>
            <input
              id="doc-type"
              className="input"
              value={form.doc_type}
              onChange={(event) => set("doc_type", event.target.value)}
              placeholder="e.g., contract, id_proof, policy_acknowledgement"
              required
            />
          </div>
        </div>
      ) : (
        <p className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
          New version of <span className="font-semibold">{document.title}</span>{" "}
          ({document.doc_type}, current v{document.version}).
        </p>
      )}

      <div>
        <label className="label" htmlFor="doc-title">Title</label>
        <input
          id="doc-title"
          className="input"
          value={form.title}
          onChange={(event) => set("title", event.target.value)}
          required
        />
      </div>

      <div>
        <label className="label" htmlFor="doc-notes">Notes (optional)</label>
        <textarea
          id="doc-notes"
          className="input"
          rows={3}
          value={form.notes}
          onChange={(event) => set("notes", event.target.value)}
        />
      </div>

      <div>
        <label className="label" htmlFor="doc-file">File (PDF or TXT, max 10 MB)</label>
        <input
          id="doc-file"
          type="file"
          accept=".pdf,.txt"
          className="input file:mr-3 file:rounded file:border-0 file:bg-slate-100 file:px-3 file:py-1 file:text-sm"
          onChange={(event) => setFile(event.target.files?.[0] || null)}
          required
        />
      </div>

      <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
        The version is stored as <span className="font-mono">pending_approval</span>.
        It becomes active only after HR approves the{" "}
        <span className="font-mono">document.change</span> gate.
      </p>

      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button type="submit" className="btn-primary" disabled={submitting || !file}>
          {submitting ? "Opening gate…" : "Upload and open gate"}
        </button>
      </div>
    </form>
  );
}

function ChecklistForm({ employees, onClose, onSubmit, submitting, error }) {
  const [form, setForm] = useState({
    employee_id: employees?.[0]?.id ? String(employees[0].id) : "",
    start_date: todayISO(),
  });
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    onSubmit({
      employee_id: Number(form.employee_id),
      start_date: form.start_date,
    });
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError>{error}</FormError>
      <div>
        <label className="label" htmlFor="checklist-employee">Employee</label>
        <select
          id="checklist-employee"
          className="input"
          value={form.employee_id}
          onChange={(event) => set("employee_id", event.target.value)}
          required
        >
          {(employees || []).map((employee) => (
            <option key={employee.id} value={employee.id}>
              {employee.employee_code} — {employee.full_name}
            </option>
          ))}
        </select>
      </div>
      <div>
        <label className="label" htmlFor="checklist-start">Start date</label>
        <input
          id="checklist-start"
          type="date"
          className="input"
          value={form.start_date}
          onChange={(event) => set("start_date", event.target.value)}
          required
        />
      </div>
      <p className="text-xs text-slate-500">
        The default checklist covers contract signing, IT access, payroll setup
        and policy acknowledgement.
      </p>
      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? "Creating…" : "Create checklist"}
        </button>
      </div>
    </form>
  );
}

function EmployeeChangeForm({ employees, departments, onClose, onSubmit, submitting, error }) {
  const [form, setForm] = useState({
    employee_id: employees?.[0]?.id ? String(employees[0].id) : "",
    first_name: "",
    last_name: "",
    designation: "",
    phone: "",
    department_id: "",
    status: "",
  });
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    const changes = {};
    if (form.first_name.trim()) changes.first_name = form.first_name.trim();
    if (form.last_name.trim()) changes.last_name = form.last_name.trim();
    if (form.designation.trim()) changes.designation = form.designation.trim();
    if (form.phone.trim()) changes.phone = form.phone.trim();
    if (form.department_id) changes.department_id = Number(form.department_id);
    if (form.status) changes.status = form.status;
    onSubmit(Number(form.employee_id), changes);
  };

  const hasChange =
    form.first_name.trim() ||
    form.last_name.trim() ||
    form.designation.trim() ||
    form.phone.trim() ||
    form.department_id ||
    form.status;

  return (
    <form onSubmit={submit} className="space-y-4">
      <FormError>{error}</FormError>
      <div>
        <label className="label" htmlFor="change-employee">Employee</label>
        <select
          id="change-employee"
          className="input"
          value={form.employee_id}
          onChange={(event) => set("employee_id", event.target.value)}
          required
        >
          {(employees || []).map((employee) => (
            <option key={employee.id} value={employee.id}>
              {employee.employee_code} — {employee.full_name}
            </option>
          ))}
        </select>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="change-first">First name</label>
          <input id="change-first" className="input" value={form.first_name}
            onChange={(event) => set("first_name", event.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="change-last">Last name</label>
          <input id="change-last" className="input" value={form.last_name}
            onChange={(event) => set("last_name", event.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="change-designation">Designation</label>
          <input id="change-designation" className="input" value={form.designation}
            onChange={(event) => set("designation", event.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="change-phone">Phone</label>
          <input id="change-phone" className="input" value={form.phone}
            onChange={(event) => set("phone", event.target.value)} />
        </div>
        <div>
          <label className="label" htmlFor="change-department">Department</label>
          <select id="change-department" className="input" value={form.department_id}
            onChange={(event) => set("department_id", event.target.value)}>
            <option value="">No change</option>
            {(departments || []).map((department) => (
              <option key={department.id} value={department.id}>{department.name}</option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="change-status">Status</label>
          <select id="change-status" className="input" value={form.status}
            onChange={(event) => set("status", event.target.value)}>
            <option value="">No change</option>
            {["active", "probation", "on_leave", "terminated"].map((status) => (
              <option key={status} value={status}>{titleCase(status)}</option>
            ))}
          </select>
        </div>
      </div>

      <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
        The proposal is stored on the approval payload and applied only after HR
        approves the <span className="font-mono">employee.record.change</span> gate.
      </p>

      <div className="flex justify-end gap-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button type="submit" className="btn-primary" disabled={submitting || !hasChange}>
          {submitting ? "Opening gate…" : "Propose change"}
        </button>
      </div>
    </form>
  );
}

export default function HrOpsPage() {
  const employees = useApi(() => employeesApi.list({ page: 1, page_size: 100 }), []);
  const departments = useApi(() => departmentsApi.list(), []);
  const documents = useApi(() => documentsApi.list({ page_size: 100 }), []);
  const checklists = useApi(() => onboardingApi.listChecklists({ page_size: 100 }), []);

  const [dialog, setDialog] = useState(null);
  const [dialogError, setDialogError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);
  const [pageError, setPageError] = useState(null);
  const [gate, setGate] = useState(null);
  const [taskBusyId, setTaskBusyId] = useState(null);

  useEffect(() => {
    if (!notice) return undefined;
    const timer = window.setTimeout(() => setNotice(null), 8000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const reload = () => {
    documents.reload();
    checklists.reload();
    employees.reload();
  };

  const open = (type, row = null) => {
    setDialogError(null);
    setDialog({ type, row });
  };

  const closeDialog = () => {
    if (busy) return;
    setDialog(null);
    setDialogError(null);
  };

  const submitGate = async (action, success) => {
    setBusy(true);
    setDialogError(null);
    setPageError(null);
    try {
      const result = await action();
      setGate(result);
      setNotice(success(result));
      setDialog(null);
      reload();
    } catch (error) {
      setDialogError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const createDocument = (formData) =>
    submitGate(
      () => documentsApi.create(formData),
      (result) =>
        `Document #${result.document.id} stored as pending and approval #${result.approval.id} opened.`,
    );

  const changeDocument = (formData) =>
    submitGate(
      () => documentsApi.change(dialog.row.id, formData),
      (result) =>
        `Version ${result.document.version} stored as pending and approval #${result.approval.id} opened.`,
    );

  const createChecklist = async (payload) => {
    setBusy(true);
    setDialogError(null);
    setPageError(null);
    try {
      const checklist = await onboardingApi.createChecklist(payload);
      setNotice(`Onboarding checklist #${checklist.id} created.`);
      setDialog(null);
      checklists.reload();
    } catch (error) {
      setDialogError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const proposeEmployeeChange = async (employeeId, changes) => {
    setBusy(true);
    setDialogError(null);
    setPageError(null);
    try {
      const result = await employeesApi.change(employeeId, changes);
      setGate(result);
      setNotice(`Employee change approval #${result.approval.id} opened.`);
      setDialog(null);
    } catch (error) {
      setDialogError(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const updateTask = async (task, status) => {
    setTaskBusyId(task.id);
    setPageError(null);
    try {
      const updated = await onboardingApi.updateTask(task.id, status);
      setNotice(`Task “${updated.title}” set to ${titleCase(updated.status)}.`);
      checklists.reload();
    } catch (error) {
      setPageError(errorMessage(error));
    } finally {
      setTaskBusyId(null);
    }
  };

  const employeeItems = employees.data?.items || [];

  const documentColumns = useMemo(
    () => [
      {
        key: "employee",
        header: "Employee",
        className: "min-w-[190px]",
        render: (row) => (
          <div>
            <p className="font-medium text-slate-900">{row.employee_name || "—"}</p>
            <p className="text-xs text-slate-500">{row.employee_code || ""}</p>
          </div>
        ),
      },
      {
        key: "doc_type",
        header: "Type",
        render: (row) => <span className="font-mono text-xs">{row.doc_type}</span>,
      },
      {
        key: "title",
        header: "Title",
        className: "min-w-[180px]",
      },
      {
        key: "version",
        header: "Version",
        className: "w-24",
        render: (row) => `v${row.version}`,
      },
      {
        key: "status",
        header: "Status",
        className: "w-40",
        render: (row) => (
          <StatusBadge status={row.status} map={DOCUMENT_STATUS_STYLES} />
        ),
      },
      {
        key: "updated_at",
        header: "Updated",
        className: "w-40",
        render: (row) => formatDateTime(row.updated_at),
      },
      {
        key: "actions",
        header: "",
        className: "w-36 text-right",
        render: (row) => (
          <button
            type="button"
            onClick={() => open("change", row)}
            disabled={row.status !== "active"}
            className="rounded bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-200 disabled:opacity-40"
          >
            New version
          </button>
        ),
      },
    ],
    [],
  );

  const loading = employees.loading || documents.loading || checklists.loading;
  const checklistItems = checklists.data?.items || [];

  if (loading && !employees.data) {
    return (
      <div className="flex h-64 items-center justify-center">
        <LoadingSpinner label="Loading HR operations…" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="HR Operations"
        title="HR Operations"
        description="Employee records, versioned documents and onboarding checklists. Every document or record change opens an approval gate before it is applied."
        actions={
          <>
            <button type="button" className="btn-secondary" onClick={() => open("employee")}>
              Propose record change
            </button>
            <button type="button" className="btn-secondary" onClick={() => open("checklist")}>
              New checklist
            </button>
            <button type="button" className="btn-primary" onClick={() => open("document")}>
              Upload document
            </button>
          </>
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
        <FormError>{pageError}</FormError>
      ) : null}

      {gate ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-3 text-sm text-amber-900">
          <p className="font-semibold">Approval gate opened — nothing has been applied yet.</p>
          <p className="mt-1">
            Approval #{gate.approval.id} is pending.{" "}
            <Link to="/approvals" className="font-semibold underline">
              Decide it in the approval inbox
            </Link>
            ; the approved handler applies the change exactly once.
          </p>
        </div>
      ) : null}

      <section className="card">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Employee documents</h2>
            <p className="text-xs text-slate-500">
              Uploads and new versions stay pending until the{" "}
              <span className="font-mono">document.change</span> gate is approved.
            </p>
          </div>
          <button type="button" className="btn-ghost text-xs" onClick={documents.reload}>
            Refresh
          </button>
        </div>
        <div className="mt-4">
          {documents.error ? (
            <EmptyState title="Could not load documents" description={errorMessage(documents.error)} />
          ) : (
            <DataTable
              columns={documentColumns}
              rows={documents.data?.items || []}
              emptyTitle="No documents yet"
              emptyDescription="Upload a contract or ID proof to open the first document gate."
            />
          )}
        </div>
      </section>

      <section className="card">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Onboarding checklists</h2>
            <p className="text-xs text-slate-500">
              Completing every task marks onboarding done and routes{" "}
              <span className="font-mono">onboarding.completed</span> through the
              declarative rules to create paid leave balances.
            </p>
          </div>
          <button type="button" className="btn-ghost text-xs" onClick={checklists.reload}>
            Refresh
          </button>
        </div>

        {checklists.error ? (
          <div className="mt-4">
            <EmptyState title="Could not load checklists" description={errorMessage(checklists.error)} />
          </div>
        ) : !checklistItems.length ? (
          <div className="mt-4">
            <EmptyState
              title="No onboarding checklists"
              description="Accepted offers create one automatically, or start one manually."
            />
          </div>
        ) : (
          <div className="mt-4 space-y-4">
            {checklistItems.map((checklist) => (
              <div key={checklist.id} className="rounded-xl border border-slate-200 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-medium text-slate-900">
                      {checklist.employee_name || `Employee #${checklist.employee_id}`}
                    </p>
                    <p className="text-xs text-slate-500">
                      {checklist.employee_code || ""} · starts {formatDate(checklist.start_date)}
                    </p>
                  </div>
                  <StatusBadge
                    status={checklist.status}
                    map={ONBOARDING_STATUS_STYLES}
                  />
                </div>
                <ul className="mt-3 divide-y divide-slate-100">
                  {(checklist.tasks || []).map((task) => (
                    <li key={task.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                      <div>
                        <p className="text-sm text-slate-800">{task.title}</p>
                        <p className="text-xs text-slate-500">
                          {task.owner}
                          {task.due_date ? ` · due ${formatDate(task.due_date)}` : ""}
                        </p>
                      </div>
                      <select
                        className="input w-40 py-1 text-xs"
                        value={task.status}
                        disabled={
                          taskBusyId === task.id ||
                          checklist.status === "completed"
                        }
                        onChange={(event) => updateTask(task, event.target.value)}
                      >
                        {ONBOARDING_STATUSES.map((status) => (
                          <option key={status} value={status}>
                            {titleCase(status)}
                          </option>
                        ))}
                      </select>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </section>

      {dialog?.type === "document" ? (
        <Modal title="Upload employee document" onClose={closeDialog}>
          <DocumentForm
            employees={employeeItems}
            onClose={closeDialog}
            onSubmit={createDocument}
            submitting={busy}
            error={dialogError}
          />
        </Modal>
      ) : null}

      {dialog?.type === "change" ? (
        <Modal title="Upload a new document version" onClose={closeDialog}>
          <DocumentForm
            employees={employeeItems}
            document={dialog.row}
            onClose={closeDialog}
            onSubmit={changeDocument}
            submitting={busy}
            error={dialogError}
          />
        </Modal>
      ) : null}

      {dialog?.type === "checklist" ? (
        <Modal title="New onboarding checklist" onClose={closeDialog}>
          <ChecklistForm
            employees={employeeItems}
            onClose={closeDialog}
            onSubmit={createChecklist}
            submitting={busy}
            error={dialogError}
          />
        </Modal>
      ) : null}

      {dialog?.type === "employee" ? (
        <Modal title="Propose an employee record change" onClose={closeDialog}>
          <EmployeeChangeForm
            employees={employeeItems}
            departments={departments.data || []}
            onClose={closeDialog}
            onSubmit={proposeEmployeeChange}
            submitting={busy}
            error={dialogError}
          />
        </Modal>
      ) : null}

    </div>
  );
}
