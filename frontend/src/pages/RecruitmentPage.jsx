import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import {
  departmentsApi,
  recruitmentApi,
} from "../api/endpoints";
import ConfirmDialog from "../components/ConfirmDialog";
import DataTable from "../components/DataTable";
import EmptyState from "../components/EmptyState";
import LoadingSpinner from "../components/LoadingSpinner";
import PageHeader from "../components/PageHeader";
import StatusBadge from "../components/StatusBadge";
import { useApi } from "../hooks/useApi";
import {
  APPLICATION_STATUSES,
  APPLICATION_STATUS_STYLES,
  INTERVIEW_MODES,
  JOB_STATUSES,
  JOB_STATUS_STYLES,
  OFFER_STATUS_STYLES,
} from "../lib/constants";
import {
  errorMessage,
  formatDate,
  formatDateTime,
  titleCase,
  todayISO,
} from "../lib/format";

const SCREENING_STYLES = {
  shortlist: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  review: "bg-amber-100 text-amber-800 ring-amber-200",
  reject: "bg-rose-100 text-rose-800 ring-rose-200",
};

const CLOSED_APPLICATION_STATUSES = new Set(["hired", "rejected", "withdrawn"]);
const CLOSED_OFFER_STATUSES = new Set([
  "sent",
  "accepted",
  "declined",
  "rejected",
  "expired",
]);

function formatCtc(value) {
  if (value === null || value === undefined || value === "") return "—";
  const numeric = Number(value);
  if (Number.isNaN(numeric)) return String(value);
  return `₹${numeric.toLocaleString("en-IN")}`;
}

function defaultJoiningDate() {
  const date = new Date();
  date.setDate(date.getDate() + 30);
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60 * 1000).toISOString().slice(0, 10);
}

function defaultInterviewSlot() {
  const date = new Date();
  date.setDate(date.getDate() + 3);
  date.setHours(10, 0, 0, 0);
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60 * 1000)
    .toISOString()
    .slice(0, 16);
}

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
            <svg className="h-5 w-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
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

/* ------------------------------------------------------------------------- */
/* Forms                                                                      */
/* ------------------------------------------------------------------------- */

function JobForm({ departments, onClose, onSubmit, submitting, error }) {
  const [form, setForm] = useState({
    title: "",
    department_id: departments?.[0]?.id ? String(departments[0].id) : "",
    description: "",
    requirements: "",
    openings: 1,
    status: "open",
  });

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    onSubmit({
      title: form.title.trim(),
      department_id: Number(form.department_id),
      description: form.description.trim(),
      requirements: form.requirements.trim(),
      openings: Number(form.openings),
      status: form.status,
    });
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div>
        <label className="label" htmlFor="job-title">Job title</label>
        <input
          id="job-title"
          className="input"
          value={form.title}
          onChange={(event) => set("title", event.target.value)}
          placeholder="e.g., Backend Engineer"
          required
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-3">
        <div className="sm:col-span-2">
          <label className="label" htmlFor="job-department">Department</label>
          <select
            id="job-department"
            className="input"
            value={form.department_id}
            onChange={(event) => set("department_id", event.target.value)}
            required
          >
            {(departments || []).map((department) => (
              <option key={department.id} value={department.id}>
                {department.name}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="job-openings">Openings</label>
          <input
            id="job-openings"
            type="number"
            min="1"
            max="100"
            className="input"
            value={form.openings}
            onChange={(event) => set("openings", event.target.value)}
            required
          />
        </div>
      </div>

      <div>
        <label className="label" htmlFor="job-description">Description</label>
        <textarea
          id="job-description"
          rows={4}
          className="input"
          value={form.description}
          onChange={(event) => set("description", event.target.value)}
          placeholder="What the role does and which team it joins…"
          required
        />
      </div>

      <div>
        <label className="label" htmlFor="job-requirements">Requirements</label>
        <textarea
          id="job-requirements"
          rows={4}
          className="input"
          value={form.requirements}
          onChange={(event) => set("requirements", event.target.value)}
          placeholder="Skills and experience the rubric should score against…"
          required
        />
      </div>

      <div>
        <label className="label" htmlFor="job-status">Status</label>
        <select
          id="job-status"
          className="input"
          value={form.status}
          onChange={(event) => set("status", event.target.value)}
        >
          <option value="draft">Draft</option>
          <option value="open">Open</option>
          <option value="on_hold">On hold</option>
          <option value="closed">Closed</option>
        </select>
      </div>

      <FormError>{error}</FormError>

      <div className="flex justify-end gap-2 pt-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? "Saving…" : "Create job"}
        </button>
      </div>
    </form>
  );
}

function CandidateForm({ jobs, defaultJobId, onClose, onSubmit, submitting, error }) {
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone: "",
    job_id: defaultJobId ? String(defaultJobId) : jobs?.[0]?.id ? String(jobs[0].id) : "",
    source: "",
    resume_text: "",
  });
  const [resumeFile, setResumeFile] = useState(null);

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    const data = new FormData();
    data.append("full_name", form.full_name.trim());
    data.append("email", form.email.trim());
    data.append("job_id", form.job_id);
    if (form.phone.trim()) data.append("phone", form.phone.trim());
    if (form.source.trim()) data.append("source", form.source.trim());
    if (resumeFile) {
      data.append("resume_file", resumeFile);
    } else if (form.resume_text.trim()) {
      data.append("resume_text", form.resume_text);
    }
    onSubmit(data);
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="candidate-name">Full name</label>
          <input
            id="candidate-name"
            className="input"
            value={form.full_name}
            onChange={(event) => set("full_name", event.target.value)}
            required
          />
        </div>
        <div>
          <label className="label" htmlFor="candidate-email">Email</label>
          <input
            id="candidate-email"
            type="email"
            className="input"
            value={form.email}
            onChange={(event) => set("email", event.target.value)}
            required
          />
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="candidate-job">Applied for</label>
          <select
            id="candidate-job"
            className="input"
            value={form.job_id}
            onChange={(event) => set("job_id", event.target.value)}
            required
          >
            {(jobs || []).map((job) => (
              <option key={job.id} value={job.id}>
                {job.title} (#{job.id})
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className="label" htmlFor="candidate-phone">Phone (optional)</label>
          <input
            id="candidate-phone"
            className="input"
            value={form.phone}
            onChange={(event) => set("phone", event.target.value)}
          />
        </div>
      </div>

      <div>
        <label className="label" htmlFor="candidate-source">Source (optional)</label>
        <input
          id="candidate-source"
          className="input"
          value={form.source}
          onChange={(event) => set("source", event.target.value)}
          placeholder="e.g., referral, careers page, campus"
        />
      </div>

      <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 space-y-3">
        <p className="text-sm font-medium text-slate-700">Resume</p>
        <p className="text-xs text-slate-500">
          Upload a PDF/TXT file or paste the resume text. It is parsed locally and
          only the extracted text is stored.
        </p>
        <input
          type="file"
          accept=".pdf,.txt,text/plain,application/pdf"
          className="block w-full text-sm text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-brand-600 file:px-3 file:py-2 file:text-sm file:font-semibold file:text-white hover:file:bg-brand-700"
          onChange={(event) => setResumeFile(event.target.files?.[0] || null)}
        />
        {resumeFile ? (
          <p className="text-xs text-emerald-700">
            Using file: {resumeFile.name}
          </p>
        ) : (
          <textarea
            rows={7}
            className="input"
            value={form.resume_text}
            onChange={(event) => set("resume_text", event.target.value)}
            placeholder="Paste the resume text here…"
          />
        )}
      </div>

      <FormError>{error}</FormError>

      <div className="flex justify-end gap-2 pt-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button
          type="submit"
          className="btn-primary"
          disabled={submitting || (!resumeFile && !form.resume_text.trim())}
        >
          {submitting ? "Saving…" : "Add candidate"}
        </button>
      </div>
    </form>
  );
}

function InterviewForm({ application, onClose, onSubmit, submitting, error }) {
  const [form, setForm] = useState({
    scheduled_at: defaultInterviewSlot(),
    mode: "video",
    interviewer_name: "",
  });

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    onSubmit({
      job_id: application.job_id,
      scheduled_at: new Date(form.scheduled_at).toISOString(),
      mode: form.mode,
      interviewer_name: form.interviewer_name.trim(),
    });
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-sm text-slate-500">
        Scheduling an interview for{" "}
        <span className="font-medium text-slate-700">{application.candidate_name}</span>{" "}
        on {application.job_title} (#{application.job_id}).
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="interview-time">Date and time</label>
          <input
            id="interview-time"
            type="datetime-local"
            className="input"
            value={form.scheduled_at}
            onChange={(event) => set("scheduled_at", event.target.value)}
            required
          />
        </div>
        <div>
          <label className="label" htmlFor="interview-mode">Mode</label>
          <select
            id="interview-mode"
            className="input"
            value={form.mode}
            onChange={(event) => set("mode", event.target.value)}
          >
            {INTERVIEW_MODES.map((mode) => (
              <option key={mode.value} value={mode.value}>
                {mode.label}
              </option>
            ))}
          </select>
        </div>
      </div>

      <div>
        <label className="label" htmlFor="interviewer">Interviewer</label>
        <input
          id="interviewer"
          className="input"
          value={form.interviewer_name}
          onChange={(event) => set("interviewer_name", event.target.value)}
          placeholder="Full name"
          required
        />
      </div>

      <FormError>{error}</FormError>

      <div className="flex justify-end gap-2 pt-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? "Scheduling…" : "Schedule interview"}
        </button>
      </div>
    </form>
  );
}

function OfferForm({ application, offer, onClose, onSubmit, submitting, error }) {
  const [form, setForm] = useState({
    ctc: offer?.ctc ? String(Math.round(Number(offer.ctc))) : "",
    joining_date: offer?.joining_date || defaultJoiningDate(),
    draft_text: "",
  });

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));

  const submit = (event) => {
    event.preventDefault();
    onSubmit({
      ctc: Number(form.ctc),
      joining_date: form.joining_date,
      draft_text: form.draft_text.trim() || null,
    });
  };

  return (
    <form onSubmit={submit} className="space-y-4">
      <p className="text-sm text-slate-500">
        {offer
          ? `Update the draft offer for ${application.candidate_name} (offer #${offer.id}).`
          : `Draft an offer for ${application.candidate_name} on ${application.job_title}.`}{" "}
        Drafting is automatic; sending requires HR approval.
      </p>

      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <label className="label" htmlFor="offer-ctc">Annual CTC (INR)</label>
          <input
            id="offer-ctc"
            type="number"
            min="1"
            step="1000"
            className="input"
            value={form.ctc}
            onChange={(event) => set("ctc", event.target.value)}
            placeholder="e.g., 1800000"
            required
          />
        </div>
        <div>
          <label className="label" htmlFor="offer-joining">Joining date</label>
          <input
            id="offer-joining"
            type="date"
            min={todayISO()}
            className="input"
            value={form.joining_date}
            onChange={(event) => set("joining_date", event.target.value)}
            required
          />
        </div>
      </div>

      <div>
        <label className="label" htmlFor="offer-text">Custom draft text (optional)</label>
        <textarea
          id="offer-text"
          rows={6}
          className="input"
          value={form.draft_text}
          onChange={(event) => set("draft_text", event.target.value)}
          placeholder="Leave blank to generate the standard offer letter."
        />
      </div>

      <FormError>{error}</FormError>

      <div className="flex justify-end gap-2 pt-2">
        <button type="button" className="btn-secondary" onClick={onClose} disabled={submitting}>
          Cancel
        </button>
        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? "Saving…" : offer ? "Update draft" : "Create draft"}
        </button>
      </div>
    </form>
  );
}

/* ------------------------------------------------------------------------- */
/* Result / preview dialogs                                                   */
/* ------------------------------------------------------------------------- */

function ScreeningResult({ result, onClose }) {
  const screening = result.screening;
  const breakdown = screening.breakdown;

  return (
    <Modal title="Screening result" onClose={onClose} width="max-w-3xl">
      <div className="space-y-5">
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-3xl font-bold text-slate-900">
            {Number(screening.score).toFixed(1)}
          </span>
          <span className="text-sm text-slate-500">/ 100</span>
          <StatusBadge
            status={screening.recommendation}
            map={SCREENING_STYLES}
            label={titleCase(screening.recommendation)}
          />
          <span className="text-xs text-slate-400">
            rationale: {screening.rationale_source === "llm" ? "LLM-written" : "deterministic rules"}
          </span>
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          {Object.entries(breakdown).map(([key, value]) => (
            <div key={key} className="rounded-lg border border-slate-200 p-3">
              <div className="flex items-center justify-between text-sm">
                <span className="font-medium text-slate-700">{titleCase(key)}</span>
                <span className="text-slate-500">{Number(value).toFixed(1)}</span>
              </div>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full rounded-full bg-brand-500"
                  style={{ width: `${Math.max(0, Math.min(100, Number(value)))}%` }}
                />
              </div>
            </div>
          ))}
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Matched skills</h3>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {screening.matched_skills.length ? (
                screening.matched_skills.map((skill) => (
                  <span
                    key={skill}
                    className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700 ring-1 ring-inset ring-emerald-200"
                  >
                    {skill}
                  </span>
                ))
              ) : (
                <span className="text-sm text-slate-500">None detected</span>
              )}
            </div>
          </div>
          <div>
            <h3 className="text-sm font-semibold text-slate-900">Missing skills</h3>
            <div className="mt-2 flex flex-wrap gap-1.5">
              {screening.missing_skills.length ? (
                screening.missing_skills.map((skill) => (
                  <span
                    key={skill}
                    className="rounded-full bg-rose-50 px-2 py-0.5 text-xs font-medium text-rose-700 ring-1 ring-inset ring-rose-200"
                  >
                    {skill}
                  </span>
                ))
              ) : (
                <span className="text-sm text-slate-500">None</span>
              )}
            </div>
          </div>
        </div>

        <div>
          <h3 className="text-sm font-semibold text-slate-900">Reasoning</h3>
          <p className="mt-1 whitespace-pre-wrap text-sm text-slate-600">
            {screening.reasoning}
          </p>
        </div>

        <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
          Application #{result.application.id} is now{" "}
          <span className="font-semibold">{titleCase(result.application.status)}</span>.
          Scores are deterministic; an LLM may only rewrite the reasoning.
        </p>

        <div className="flex justify-end">
          <button type="button" className="btn-primary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </Modal>
  );
}

function OfferPreview({ offer, onClose, onSend, canSend, busy }) {
  return (
    <Modal title={`Offer #${offer.id}`} onClose={onClose} width="max-w-3xl">
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3 text-sm text-slate-600">
          <StatusBadge status={offer.status} map={OFFER_STATUS_STYLES} />
          <span>{offer.candidate_name}</span>
          <span className="text-slate-400">·</span>
          <span>{offer.job_title}</span>
          <span className="text-slate-400">·</span>
          <span>{formatCtc(offer.ctc)}</span>
          <span className="text-slate-400">·</span>
          <span>Joining {formatDate(offer.joining_date)}</span>
        </div>

        <div className="rounded-lg border border-slate-200 bg-slate-50 p-4">
          <pre className="whitespace-pre-wrap font-sans text-sm text-slate-700">
            {offer.draft_text || "No draft text stored."}
          </pre>
        </div>

        {offer.status === "pending_approval" && offer.approval_id ? (
          <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-800">
            Awaiting HR approval #{offer.approval_id}. The offer is not sent until it
            is approved in the{" "}
            <Link to="/approvals" className="font-semibold underline">
              approval inbox
            </Link>
            .
          </p>
        ) : null}

        <div className="flex justify-end gap-2">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Close
          </button>
          {canSend ? (
            <button type="button" className="btn-primary" onClick={onSend} disabled={busy}>
              {busy ? "Opening gate…" : "Send for HR approval"}
            </button>
          ) : null}
        </div>
      </div>
    </Modal>
  );
}

/* ------------------------------------------------------------------------- */
/* Page                                                                       */
/* ------------------------------------------------------------------------- */

export default function RecruitmentPage() {
  const [filters, setFilters] = useState({
    job_id: "",
    status: "",
    page: 1,
    page_size: 20,
  });
  const [dialog, setDialog] = useState(null);
  const [busyKey, setBusyKey] = useState(null);
  const [dialogError, setDialogError] = useState(null);
  const [pageError, setPageError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [screening, setScreening] = useState(null);
  const [previewOffer, setPreviewOffer] = useState(null);
  const [lastGate, setLastGate] = useState(null);

  const jobs = useApi(
    () => recruitmentApi.listJobs({ page_size: 100 }),
    [],
  );
  const departments = useApi(() => departmentsApi.list(), []);
  const candidates = useApi(
    () =>
      recruitmentApi.listCandidates({
        page: filters.page,
        page_size: filters.page_size,
        job_id: filters.job_id || undefined,
        status: filters.status || undefined,
      }),
    [filters],
  );
  const offers = useApi(
    () => recruitmentApi.listOffers({ page_size: 100 }),
    [],
  );

  useEffect(() => {
    if (!notice) return undefined;
    const timer = window.setTimeout(() => setNotice(null), 8000);
    return () => window.clearTimeout(timer);
  }, [notice]);

  const jobItems = jobs.data?.items || [];

  const rows = useMemo(() => {
    const items = candidates.data?.items || [];
    const result = [];
    for (const candidate of items) {
      for (const application of candidate.applications || []) {
        if (filters.job_id && String(application.job_id) !== String(filters.job_id)) {
          continue;
        }
        if (filters.status && application.status !== filters.status) {
          continue;
        }
        result.push({
          ...application,
          candidate_id: candidate.id,
          candidate_name: candidate.full_name,
          candidate_email: candidate.email,
          resume_path: candidate.resume_path,
        });
      }
    }
    return result;
  }, [candidates.data, filters.job_id, filters.status]);

  const offersByApplication = useMemo(() => {
    const map = new Map();
    for (const offer of offers.data?.items || []) {
      map.set(offer.application_id, offer);
    }
    return map;
  }, [offers.data]);

  const refreshAll = () => {
    candidates.reload();
    offers.reload();
    jobs.reload();
  };

  const closeDialog = () => {
    if (busyKey) return;
    setDialog(null);
    setDialogError(null);
  };

  const perform = async (key, action, { success, refresh = true, close = true } = {}) => {
    setBusyKey(key);
    setDialogError(null);
    setPageError(null);
    try {
      const result = await action();
      if (success) setNotice(success(result));
      if (refresh) refreshAll();
      if (close) setDialog(null);
      return result;
    } catch (error) {
      if (close) {
        setDialogError(errorMessage(error));
      } else {
        setPageError(errorMessage(error));
      }
      return null;
    } finally {
      setBusyKey(null);
    }
  };

  const openJobDialog = () => {
    setDialogError(null);
    setDialog({ type: "job" });
  };

  const openCandidateDialog = () => {
    setDialogError(null);
    setDialog({ type: "candidate" });
  };

  const handleCreateJob = (payload) =>
    perform("job", () => recruitmentApi.createJob(payload), {
      success: (job) => `Job #${job.id} “${job.title}” created.`,
    });

  const handleUpdateJobStatus = (job, status) => {
    if (status === job.status) return;
    perform(
      `job-status-${job.id}`,
      () => recruitmentApi.updateJob(job.id, { status }),
      {
        success: () =>
          `Job #${job.id} “${job.title}” is now ${titleCase(status)}.`,
        close: false,
      },
    );
  };

  const handleCreateCandidate = (formData) =>
    perform("candidate", () => recruitmentApi.createCandidate(formData), {
      success: (created) =>
        `${created.candidate.full_name} added and linked to job #${created.application.job_id}.`,
    });

  const handleScreen = (row) =>
    perform(
      `screen-${row.id}`,
      () => recruitmentApi.screenCandidate(row.candidate_id, row.job_id),
      {
        success: () => null,
        close: false,
      },
    ).then((result) => {
      if (result) setScreening(result);
    });

  const handleScheduleInterview = (payload) => {
    if (!dialog?.row) return;
    return perform(
      "interview",
      () => recruitmentApi.scheduleInterview(dialog.row.candidate_id, payload),
      {
        success: (interview) =>
          `Interview #${interview.id} scheduled for ${formatDateTime(interview.scheduled_at)}.`,
      },
    );
  };

  const handleDraftOffer = (payload) => {
    if (!dialog?.row) return;
    return perform(
      "draft",
      () => recruitmentApi.draftOffer(dialog.row.id, payload),
      {
        success: (offer) =>
          `Draft offer #${offer.id} saved for ${offer.candidate_name}.`,
      },
    ).then((offer) => {
      if (offer) setPreviewOffer(offer);
    });
  };

  const openSendConfirm = (offer) => {
    setDialogError(null);
    setDialog({ type: "send", offer });
  };

  const handleSendOffer = () => {
    if (!dialog?.offer) return;
    const offer = dialog.offer;
    return perform(
      "send",
      () => recruitmentApi.sendOffer(offer.id),
      {
        success: (result) => {
          setLastGate(result);
          return `Offer #${result.offer.id} is awaiting approval #${result.approval.id}. It has not been sent.`;
        },
      },
    ).then((result) => {
      if (result) setPreviewOffer(null);
    });
  };

  const columns = useMemo(
    () => [
      {
        key: "candidate_name",
        header: "Candidate",
        className: "min-w-[200px]",
        render: (row) => (
          <div>
            <p className="font-medium text-slate-900">{row.candidate_name || "—"}</p>
            <p className="text-xs text-slate-500">{row.candidate_email}</p>
          </div>
        ),
      },
      {
        key: "job_title",
        header: "Job",
        className: "w-56",
        render: (row) => (
          <div>
            <p className="text-sm text-slate-800">{row.job_title || "—"}</p>
            <p className="text-xs text-slate-500">#{row.job_id}</p>
          </div>
        ),
      },
      {
        key: "status",
        header: "Application",
        className: "w-36",
        render: (row) => (
          <StatusBadge status={row.status} map={APPLICATION_STATUS_STYLES} />
        ),
      },
      {
        key: "ai_score",
        header: "Screen score",
        className: "w-28",
        render: (row) =>
          row.ai_score === null || row.ai_score === undefined
            ? "—"
            : Number(row.ai_score).toFixed(1),
      },
      {
        key: "offer",
        header: "Offer",
        className: "w-40",
        render: (row) => {
          const offer = offersByApplication.get(row.id);
          if (!offer) return <span className="text-slate-400">Not drafted</span>;
          return (
            <button
              type="button"
              onClick={() => setPreviewOffer(offer)}
              className="inline-flex items-center gap-1"
              title="View offer"
            >
              <StatusBadge status={offer.status} map={OFFER_STATUS_STYLES} />
            </button>
          );
        },
      },
      {
        key: "actions",
        header: "",
        className: "w-64 text-right",
        render: (row) => {
          const offer = offersByApplication.get(row.id);
          const closed = CLOSED_APPLICATION_STATUSES.has(row.status);
          const offerClosed = offer && CLOSED_OFFER_STATUSES.has(offer.status);
          const screenBusy = busyKey === `screen-${row.id}`;
          return (
            <div className="flex flex-wrap items-center justify-end gap-1">
              <button
                type="button"
                onClick={() => handleScreen(row)}
                disabled={screenBusy}
                className="rounded bg-sky-50 px-2 py-1 text-xs font-medium text-sky-700 hover:bg-sky-100 disabled:opacity-50"
              >
                {screenBusy ? "Screening…" : "Screen"}
              </button>
              <button
                type="button"
                onClick={() => {
                  setDialogError(null);
                  setDialog({ type: "interview", row });
                }}
                disabled={closed}
                className="rounded bg-violet-50 px-2 py-1 text-xs font-medium text-violet-700 hover:bg-violet-100 disabled:opacity-40"
              >
                Interview
              </button>
              <button
                type="button"
                onClick={() => {
                  setDialogError(null);
                  setDialog({ type: "draft", row, offer });
                }}
                disabled={closed || offerClosed || offer?.status === "pending_approval"}
                className="rounded bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-200 disabled:opacity-40"
              >
                {offer ? "Edit draft" : "Draft offer"}
              </button>
              {offer?.status === "draft" ? (
                <button
                  type="button"
                  onClick={() => openSendConfirm(offer)}
                  className="rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-100"
                >
                  Send
                </button>
              ) : null}
              {offer?.status === "pending_approval" ? (
                <Link
                  to="/approvals"
                  className="rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-100"
                >
                  Approval #{offer.approval_id}
                </Link>
              ) : null}
            </div>
          );
        },
      },
    ],
    [busyKey, offersByApplication],
  );

  const offerColumns = useMemo(
    () => [
      {
        key: "id",
        header: "Offer",
        className: "w-20 font-mono text-sm",
        render: (row) => <span className="font-mono text-sm">#{row.id}</span>,
      },
      {
        key: "candidate_name",
        header: "Candidate",
        className: "min-w-[180px]",
        render: (row) => (
          <div>
            <p className="font-medium text-slate-900">{row.candidate_name || "—"}</p>
            <p className="text-xs text-slate-500">{row.job_title || "—"}</p>
          </div>
        ),
      },
      {
        key: "ctc",
        header: "CTC",
        className: "w-32",
        render: (row) => formatCtc(row.ctc),
      },
      {
        key: "joining_date",
        header: "Joining",
        className: "w-32",
        render: (row) => formatDate(row.joining_date),
      },
      {
        key: "status",
        header: "Status",
        className: "w-40",
        render: (row) => <StatusBadge status={row.status} map={OFFER_STATUS_STYLES} />,
      },
      {
        key: "actions",
        header: "",
        className: "w-48 text-right",
        render: (row) => (
          <div className="flex items-center justify-end gap-1">
            <button
              type="button"
              onClick={() => setPreviewOffer(row)}
              className="rounded bg-slate-100 px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-200"
            >
              View
            </button>
            {row.status === "draft" ? (
              <button
                type="button"
                onClick={() => openSendConfirm(row)}
                className="rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-100"
              >
                Send for approval
              </button>
            ) : null}
            {row.status === "pending_approval" ? (
              <Link
                to="/approvals"
                className="rounded bg-amber-50 px-2 py-1 text-xs font-medium text-amber-700 hover:bg-amber-100"
              >
                Decide #{row.approval_id}
              </Link>
            ) : null}
          </div>
        ),
      },
    ],
    [],
  );

  const loading =
    jobs.loading || departments.loading || candidates.loading || offers.loading;

  if (loading && !candidates.data && !jobs.data) {
    return (
      <div className="flex h-64 items-center justify-center">
        <LoadingSpinner label="Loading recruitment…" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Recruitment"
        title="Recruitment"
        description="Manpower requests, resume screening with a deterministic rubric, interview scheduling and offers that cannot be sent without HR approval."
        actions={
          <>
            <button type="button" className="btn-secondary" onClick={openJobDialog}>
              New job
            </button>
            <button
              type="button"
              className="btn-primary"
              onClick={openCandidateDialog}
              disabled={!jobItems.length}
            >
              New candidate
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

      {lastGate ? (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-3 text-sm text-amber-900">
          <p className="font-semibold">
            Gate opened for offer #{lastGate.offer.id} — approval #{lastGate.approval.id}
          </p>
          <p className="mt-1">
            Workflow thread <span className="font-mono text-xs">{lastGate.workflow.thread_id}</span>{" "}
            is waiting for a human decision.{" "}
            <Link to="/approvals" className="font-semibold underline">
              Open the approval inbox
            </Link>
            .
          </p>
          <button
            type="button"
            className="mt-2 text-xs font-semibold text-amber-800 underline"
            onClick={() => setLastGate(null)}
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {pageError ? <FormError>{pageError}</FormError> : null}

      {/* Jobs */}
      <section className="card">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Manpower requests</h2>
            <p className="text-xs text-slate-500">
              {jobs.data?.total ?? 0} job{jobs.data?.total === 1 ? "" : "s"} · screening uses the
              requirements text as the rubric
            </p>
          </div>
          <button type="button" className="btn-ghost text-xs" onClick={jobs.reload}>
            Refresh
          </button>
        </div>
        <DataTable
          columns={[
            {
              key: "title",
              header: "Title",
              className: "min-w-[200px]",
              render: (row) => (
                <div>
                  <p className="font-medium text-slate-900">{row.title}</p>
                  <p className="text-xs text-slate-500">
                    {row.department?.name || "—"} · {row.openings} opening
                    {row.openings === 1 ? "" : "s"}
                  </p>
                </div>
              ),
            },
            {
              key: "status",
              header: "Status",
              className: "w-52",
              render: (row) => (
                <div className="flex items-center gap-2">
                  <StatusBadge status={row.status} map={JOB_STATUS_STYLES} />
                  <select
                    className="input h-8 w-28 py-1 text-xs"
                    value={row.status}
                    disabled={busyKey === `job-status-${row.id}`}
                    onChange={(event) => handleUpdateJobStatus(row, event.target.value)}
                    aria-label={`Change status for ${row.title}`}
                  >
                    {JOB_STATUSES.map((status) => (
                      <option key={status} value={status}>
                        {titleCase(status)}
                      </option>
                    ))}
                  </select>
                </div>
              ),
            },
            {
              key: "created",
              header: "Created",
              className: "w-36",
              render: (row) => formatDateTime(row.created_at),
            },
          ]}
          rows={jobItems}
          rowKey={(row) => row.id}
          emptyTitle="No jobs yet"
          emptyDescription="Create a manpower request to start screening candidates."
        />
      </section>

      {/* Candidates */}
      <section className="card">
        <div className="flex flex-col gap-3 border-b border-slate-200 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Candidates</h2>
            <p className="text-xs text-slate-500">
              Screening is deterministic and audited; the LLM may only rewrite the rationale.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              className="input w-48"
              value={filters.job_id}
              onChange={(event) =>
                setFilters({ ...filters, job_id: event.target.value, page: 1 })
              }
            >
              <option value="">All jobs</option>
              {jobItems.map((job) => (
                <option key={job.id} value={job.id}>
                  {job.title} (#{job.id})
                </option>
              ))}
            </select>
            <select
              className="input w-40"
              value={filters.status}
              onChange={(event) =>
                setFilters({ ...filters, status: event.target.value, page: 1 })
              }
            >
              <option value="">All statuses</option>
              {APPLICATION_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {titleCase(status)}
                </option>
              ))}
            </select>
            <button type="button" className="btn-ghost text-xs" onClick={candidates.reload}>
              Refresh
            </button>
          </div>
        </div>

        <DataTable
          columns={columns}
          rows={rows}
          rowKey={(row) => row.id}
          emptyTitle="No candidates match"
          emptyDescription="Add a candidate with a resume to start screening."
        />

        {candidates.data?.total > filters.page_size ? (
          <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3">
            <p className="text-sm text-slate-500">
              Showing {(filters.page - 1) * filters.page_size + 1} to{" "}
              {Math.min(filters.page * filters.page_size, candidates.data.total)} of{" "}
              {candidates.data.total}
            </p>
            <div className="flex gap-2">
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={() => setFilters({ ...filters, page: filters.page - 1 })}
                disabled={filters.page === 1}
              >
                Previous
              </button>
              <button
                type="button"
                className="btn-secondary text-xs"
                onClick={() => setFilters({ ...filters, page: filters.page + 1 })}
                disabled={filters.page * filters.page_size >= candidates.data.total}
              >
                Next
              </button>
            </div>
          </div>
        ) : null}
      </section>

      {/* Offers */}
      <section className="card">
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">Offers</h2>
            <p className="text-xs text-slate-500">
              A draft can be sent only by opening the <span className="font-mono">offer.send</span>{" "}
              approval gate; approval applies the send exactly once.
            </p>
          </div>
          <button type="button" className="btn-ghost text-xs" onClick={offers.reload}>
            Refresh
          </button>
        </div>

        {offers.error ? (
          <div className="p-4">
            <EmptyState
              title="Could not load offers"
              description={errorMessage(offers.error)}
            />
          </div>
        ) : (
          <DataTable
            columns={offerColumns}
            rows={offers.data?.items || []}
            rowKey={(row) => row.id}
            emptyTitle="No offers yet"
            emptyDescription="Draft an offer from a candidate row to begin the gated send flow."
          />
        )}
      </section>

      {/* Dialogs */}
      {dialog?.type === "job" ? (
        <Modal title="New manpower request" onClose={closeDialog}>
          <JobForm
            departments={departments.data || []}
            onClose={closeDialog}
            onSubmit={handleCreateJob}
            submitting={busyKey === "job"}
            error={dialogError}
          />
        </Modal>
      ) : null}

      {dialog?.type === "candidate" ? (
        <Modal title="Add candidate" onClose={closeDialog}>
          <CandidateForm
            jobs={jobItems}
            defaultJobId={filters.job_id || undefined}
            onClose={closeDialog}
            onSubmit={handleCreateCandidate}
            submitting={busyKey === "candidate"}
            error={dialogError}
          />
        </Modal>
      ) : null}

      {dialog?.type === "interview" ? (
        <Modal title="Schedule interview" onClose={closeDialog}>
          <InterviewForm
            application={dialog.row}
            onClose={closeDialog}
            onSubmit={handleScheduleInterview}
            submitting={busyKey === "interview"}
            error={dialogError}
          />
        </Modal>
      ) : null}

      {dialog?.type === "draft" ? (
        <Modal title={dialog.offer ? "Edit draft offer" : "Draft offer"} onClose={closeDialog}>
          <OfferForm
            application={dialog.row}
            offer={dialog.offer}
            onClose={closeDialog}
            onSubmit={handleDraftOffer}
            submitting={busyKey === "draft"}
            error={dialogError}
          />
        </Modal>
      ) : null}

      {screening ? (
        <ScreeningResult result={screening} onClose={() => setScreening(null)} />
      ) : null}

      {previewOffer ? (
        <OfferPreview
          offer={previewOffer}
          onClose={() => setPreviewOffer(null)}
          canSend={previewOffer.status === "draft"}
          onSend={() => {
            setPreviewOffer(null);
            openSendConfirm(previewOffer);
          }}
          busy={busyKey === "send"}
        />
      ) : null}

      <ConfirmDialog
        open={dialog?.type === "send"}
        title="Open the offer.send approval gate?"
        description={
          dialog?.offer
            ? `Offer #${dialog.offer.id} for ${dialog.offer.candidate_name} will move to “Pending approval”. It is NOT sent until HR approves the gate, and the approval can be applied only once.`
            : ""
        }
        confirmLabel="Open approval gate"
        tone="primary"
        busy={busyKey === "send"}
        onCancel={closeDialog}
        onConfirm={handleSendOffer}
      >
        {dialogError ? <FormError>{dialogError}</FormError> : null}
      </ConfirmDialog>
    </div>
  );
}
