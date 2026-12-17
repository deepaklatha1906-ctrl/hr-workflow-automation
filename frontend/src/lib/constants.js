export const APP_NAME = "HR Workflow Automation";

export const DEMO_ACCOUNTS = [
  {
    label: "HR Admin",
    email: "admin@hrdemo.com",
    password: "HrAdmin@123",
    note: "Full access incl. audit trail",
  },
  {
    label: "HR Executive",
    email: "hr@hrdemo.com",
    password: "HrExec@123",
    note: "Day-to-day HR operations",
  },
  {
    label: "Employee",
    email: "employee@hrdemo.com",
    password: "Employee@123",
    note: "Self-service leave & attendance",
  },
];

export const HR_ROLES = ["hr_admin", "hr_executive"];

export const NAV_ITEMS = [
  { to: "/", label: "Dashboard", end: true, icon: "grid", roles: HR_ROLES },
  { to: "/leave", label: "Attendance & Leave", icon: "calendar", roles: HR_ROLES },
  { to: "/recruitment", label: "Recruitment", icon: "users", roles: HR_ROLES },
  { to: "/approvals", label: "Approvals", icon: "check", roles: HR_ROLES },
  { to: "/operations", label: "HR Operations", icon: "building", roles: HR_ROLES },
  { to: "/relations", label: "Employee Relations", icon: "ticket", roles: HR_ROLES },
  { to: "/handoff-rules", label: "Handoff Rules", icon: "workflow", roles: HR_ROLES },
  { to: "/audit", label: "Audit Log", icon: "search", roles: ["hr_admin"] },
  { to: "/me", label: "My Dashboard", end: true, icon: "grid", roles: ["employee"] },
  { to: "/me/apply", label: "Apply Leave", icon: "plus", roles: ["employee"] },
  { to: "/me/attendance", label: "Attendance", icon: "calendar", roles: ["employee"] },
  { to: "/me/pending", label: "Pending", icon: "clock", roles: ["employee"] },
  { to: "/me/approved", label: "Approved", icon: "check", roles: ["employee"] },
  { to: "/me/complaints", label: "My Complaints", end: true, icon: "ticket", roles: ["employee"] },
  { to: "/me/complaints/new", label: "Raise Complaint", icon: "plus", roles: ["employee"] },
];

export const UPCOMING_NAV = [];

export const ROLE_LABELS = {
  hr_admin: "HR Admin",
  hr_executive: "HR Executive",
  employee: "Employee",
};

export const ACTION_LABELS = {
  "offer.send": "Send offer",
  "leave.decision": "Leave decision",
  "grievance.escalate": "Grievance escalation",
  "document.change": "Document change",
  "employee.record.change": "Employee record change",
};

export const APPROVAL_STATUS_STYLES = {
  pending: "bg-amber-100 text-amber-800 ring-amber-200",
  approved: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  rejected: "bg-rose-100 text-rose-800 ring-rose-200",
  edited: "bg-sky-100 text-sky-800 ring-sky-200",
};

export const LEAVE_STATUS_STYLES = {
  pending: "bg-amber-100 text-amber-800 ring-amber-200",
  approved: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  rejected: "bg-rose-100 text-rose-800 ring-rose-200",
  cancelled: "bg-slate-100 text-slate-700 ring-slate-200",
};

export const WORKFLOW_STATUS_STYLES = {
  running: "bg-sky-100 text-sky-800 ring-sky-200",
  waiting_approval: "bg-amber-100 text-amber-800 ring-amber-200",
  completed: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  failed: "bg-rose-100 text-rose-800 ring-rose-200",
  cancelled: "bg-slate-100 text-slate-700 ring-slate-200",
};

export const ATTENDANCE_STATUS_STYLES = {
  present: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  absent: "bg-rose-100 text-rose-800 ring-rose-200",
  late: "bg-amber-100 text-amber-800 ring-amber-200",
  half_day: "bg-sky-100 text-sky-800 ring-sky-200",
  on_leave: "bg-indigo-100 text-indigo-800 ring-indigo-200",
  holiday: "bg-slate-100 text-slate-700 ring-slate-200",
  remote: "bg-teal-100 text-teal-800 ring-teal-200",
};

export const ATTENDANCE_STATUSES = [
  "present",
  "late",
  "remote",
  "half_day",
  "absent",
  "on_leave",
  "holiday",
];

export const HUMAN_APPROVAL_ACTIONS = new Set([
  "offer.send",
  "leave.decision",
  "grievance.escalate",
  "document.change",
  "employee.record.change",
]);

export const TICKET_CATEGORIES = [
  "helpdesk",
  "grievance",
  "request",
];

export const TICKET_SEVERITIES = [
  "low",
  "medium",
  "high",
];

export const TICKET_STATUSES = [
  "open",
  "in_progress",
  "waiting_approval",
  "escalated",
  "resolved",
  "closed",
];

export const TICKET_STATUS_STYLES = {
  open: "bg-sky-100 text-sky-800 ring-sky-200",
  in_progress: "bg-indigo-100 text-indigo-800 ring-indigo-200",
  waiting_approval: "bg-amber-100 text-amber-800 ring-amber-200",
  escalated: "bg-rose-100 text-rose-800 ring-rose-200",
  resolved: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  closed: "bg-slate-100 text-slate-700 ring-slate-200",
};

export const TICKET_SEVERITY_STYLES = {
  low: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  medium: "bg-amber-100 text-amber-800 ring-amber-200",
  high: "bg-rose-100 text-rose-800 ring-rose-200",
};

export const TICKET_CATEGORY_LABELS = {
  helpdesk: "Helpdesk",
  grievance: "Grievance",
  request: "Request",
};

export const TICKET_SEVERITY_LABELS = {
  low: "Low",
  medium: "Medium",
  high: "High",
};

export const JOB_STATUSES = ["draft", "open", "on_hold", "closed"];

export const JOB_STATUS_STYLES = {
  draft: "bg-slate-100 text-slate-700 ring-slate-200",
  open: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  on_hold: "bg-amber-100 text-amber-800 ring-amber-200",
  closed: "bg-slate-200 text-slate-700 ring-slate-300",
};

export const APPLICATION_STATUSES = [
  "applied",
  "screening",
  "shortlisted",
  "interview",
  "offer",
  "hired",
  "rejected",
  "withdrawn",
];

export const APPLICATION_STATUS_STYLES = {
  applied: "bg-sky-100 text-sky-800 ring-sky-200",
  screening: "bg-indigo-100 text-indigo-800 ring-indigo-200",
  shortlisted: "bg-teal-100 text-teal-800 ring-teal-200",
  interview: "bg-violet-100 text-violet-800 ring-violet-200",
  offer: "bg-amber-100 text-amber-800 ring-amber-200",
  hired: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  rejected: "bg-rose-100 text-rose-800 ring-rose-200",
  withdrawn: "bg-slate-100 text-slate-700 ring-slate-200",
};

export const OFFER_STATUSES = [
  "draft",
  "pending_approval",
  "approved",
  "sent",
  "accepted",
  "declined",
  "rejected",
  "expired",
];

export const OFFER_STATUS_STYLES = {
  draft: "bg-slate-100 text-slate-700 ring-slate-200",
  pending_approval: "bg-amber-100 text-amber-800 ring-amber-200",
  approved: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  sent: "bg-sky-100 text-sky-800 ring-sky-200",
  accepted: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  declined: "bg-rose-100 text-rose-800 ring-rose-200",
  rejected: "bg-rose-100 text-rose-800 ring-rose-200",
  expired: "bg-slate-200 text-slate-700 ring-slate-300",
};

export const INTERVIEW_STATUS_STYLES = {
  scheduled: "bg-sky-100 text-sky-800 ring-sky-200",
  completed: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  cancelled: "bg-slate-100 text-slate-700 ring-slate-200",
  no_show: "bg-rose-100 text-rose-800 ring-rose-200",
};

export const INTERVIEW_MODES = [
  { value: "video", label: "Video call" },
  { value: "onsite", label: "Onsite" },
  { value: "phone", label: "Phone" },
];

export const DOCUMENT_STATUS_STYLES = {
  active: "bg-emerald-100 text-emerald-800 ring-emerald-200",
  pending_approval: "bg-amber-100 text-amber-800 ring-amber-200",
  archived: "bg-slate-100 text-slate-700 ring-slate-200",
  rejected: "bg-rose-100 text-rose-800 ring-rose-200",
};

export const ONBOARDING_STATUSES = [
  "not_started",
  "in_progress",
  "completed",
];

export const ONBOARDING_STATUS_STYLES = {
  not_started: "bg-slate-100 text-slate-700 ring-slate-200",
  in_progress: "bg-sky-100 text-sky-800 ring-sky-200",
  completed: "bg-emerald-100 text-emerald-800 ring-emerald-200",
};
