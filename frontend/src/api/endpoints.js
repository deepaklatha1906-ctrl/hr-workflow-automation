// Typed-ish endpoint helpers: every path used by the P3 UI lives here so the
// API contract is easy to audit against docs/api.md.

import { request } from "./client";

export const authApi = {
  login: (email, password) =>
    request("/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    }),
  me: () => request("/auth/me"),
};

export const dashboardApi = {
  summary: () => request("/dashboard/summary"),
};

export const employeesApi = {
  list: (params = { page: 1, page_size: 100 }) => request("/employees", { params }),
  get: (employeeId) => request(`/employees/${employeeId}`),
  change: (employeeId, payload) =>
    request(`/employees/${employeeId}/change`, {
      method: "POST",
      body: payload,
    }),
};

export const departmentsApi = {
  list: () => request("/departments"),
};

export const leaveApi = {
  list: (params) => request("/leave/requests", { params }),
  get: (requestId) => request(`/leave/requests/${requestId}`),
  submit: (payload) =>
    request("/leave/requests", { method: "POST", body: payload }),
  openGate: (requestId, comment) =>
    request(`/leave/requests/${requestId}/decide`, {
      method: "POST",
      body: comment ? { comment } : {},
    }),
  balances: (employeeId, year) =>
    request(`/leave/balances/${employeeId}`, { params: { year } }),
};

export const attendanceApi = {
  list: (params) => request("/attendance", { params }),
  mark: (payload) => request("/attendance/mark", { method: "POST", body: payload }),
};

export const meApi = {
  dashboard: () => request("/me/dashboard"),
  leaveRequests: (params) => request("/me/leave/requests", { params }),
  balances: (year) => request("/me/leave/balances", { params: { year } }),
  applyLeave: (payload) =>
    request("/me/leave/requests", { method: "POST", body: payload }),
  attendance: (params) => request("/me/attendance", { params }),
  tickets: (params) => request("/me/tickets", { params }),
  raiseTicket: (payload) =>
    request("/me/tickets", { method: "POST", body: payload }),
  ticketFeedback: (ticketId, payload) =>
    request(`/me/tickets/${ticketId}/feedback`, { method: "POST", body: payload }),
};

export const approvalsApi = {
  list: (params) => request("/approvals", { params }),
  get: (approvalId) => request(`/approvals/${approvalId}`),
  approve: (approvalId, comment) =>
    request(`/approvals/${approvalId}/approve`, {
      method: "POST",
      body: { comment: comment || null },
    }),
  reject: (approvalId, comment) =>
    request(`/approvals/${approvalId}/reject`, {
      method: "POST",
      body: { comment: comment || null },
    }),
  editApprove: (approvalId, payload, comment) =>
    request(`/approvals/${approvalId}/edit-approve`, {
      method: "POST",
      body: { payload, comment: comment || null },
    }),
};

export const workflowsApi = {
  timeline: (threadId) =>
    request(`/workflows/${encodeURIComponent(threadId)}`),
};

export const ticketsApi = {
  list: (params) => request("/tickets", { params }),
  get: (ticketId) => request(`/tickets/${ticketId}`),
  create: (payload) => request("/tickets", { method: "POST", body: payload }),
  classify: (ticketId, override) =>
    request(`/tickets/${ticketId}/classify`, { method: "POST", body: override || {} }),
  escalate: (ticketId, comment) =>
    request(`/tickets/${ticketId}/escalate`, {
      method: "POST",
      body: comment ? { comment } : {},
    }),
  updateStatus: (ticketId, status) =>
    request(`/tickets/${ticketId}/status`, {
      method: "PATCH",
      body: { status },
    }),
};

export const policiesApi = {
  ask: (question) => request("/policies/ask", { method: "POST", body: { question } }),
};

export const recruitmentApi = {
  listJobs: (params) => request("/recruitment/jobs", { params }),
  createJob: (payload) =>
    request("/recruitment/jobs", { method: "POST", body: payload }),
  updateJob: (jobId, payload) =>
    request(`/recruitment/jobs/${jobId}`, { method: "PATCH", body: payload }),
  listCandidates: (params) => request("/recruitment/candidates", { params }),
  createCandidate: (formData) =>
    request("/recruitment/candidates", { method: "POST", formData }),
  screenCandidate: (candidateId, jobId) =>
    request(`/recruitment/candidates/${candidateId}/screen`, {
      method: "POST",
      body: { job_id: jobId },
    }),
  scheduleInterview: (candidateId, payload) =>
    request(`/recruitment/candidates/${candidateId}/interviews`, {
      method: "POST",
      body: payload,
    }),
  listOffers: (params) => request("/recruitment/offers", { params }),
  draftOffer: (applicationId, payload) =>
    request(`/recruitment/offers/${applicationId}/draft`, {
      method: "POST",
      body: payload,
    }),
  sendOffer: (offerId) =>
    request(`/recruitment/offers/${offerId}/send`, { method: "POST" }),
  respondToOffer: (offerId, response) =>
    request(`/recruitment/offers/${offerId}/respond`, {
      method: "POST",
      body: { response },
    }),
};

export const documentsApi = {
  list: (params) => request("/documents", { params }),
  get: (documentId) => request(`/documents/${documentId}`),
  create: (formData) =>
    request("/documents", { method: "POST", formData }),
  change: (documentId, formData) =>
    request(`/documents/${documentId}/change`, { method: "POST", formData }),
};

export const onboardingApi = {
  listChecklists: (params) => request("/onboarding/checklists", { params }),
  getChecklist: (checklistId) =>
    request(`/onboarding/checklists/${checklistId}`),
  createChecklist: (payload) =>
    request("/onboarding/checklists", { method: "POST", body: payload }),
  updateTask: (taskId, status) =>
    request(`/onboarding/tasks/${taskId}`, {
      method: "PATCH",
      body: { status },
    }),
};

export const handoffRulesApi = {
  list: (params) => request("/handoff-rules", { params }),
  update: (ruleId, active) =>
    request(`/handoff-rules/${ruleId}`, {
      method: "PATCH",
      body: { active },
    }),
};

export const auditApi = {
  list: (params) => request("/audit", { params }),
};
