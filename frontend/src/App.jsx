import { Navigate, Route, Routes } from "react-router-dom";

import ProtectedRoute from "./auth/ProtectedRoute";
import RoleRoute from "./auth/RoleRoute";
import AppLayout from "./components/AppLayout";
import ApprovalsPage from "./pages/ApprovalsPage";
import AttendanceLeavePage from "./pages/AttendanceLeavePage";
import AuditLogPage from "./pages/AuditLogPage";
import DashboardPage from "./pages/DashboardPage";
import EmployeeApplyLeavePage from "./pages/EmployeeApplyLeavePage";
import EmployeeAttendancePage from "./pages/EmployeeAttendancePage";
import EmployeeComplaintsPage from "./pages/EmployeeComplaintsPage";
import EmployeeDashboardPage from "./pages/EmployeeDashboardPage";
import EmployeeLeaveListPage from "./pages/EmployeeLeaveListPage";
import EmployeeRaiseComplaintPage from "./pages/EmployeeRaiseComplaintPage";
import EmployeeRelationsPage from "./pages/EmployeeRelationsPage";
import HandoffRulesPage from "./pages/HandoffRulesPage";
import HrOpsPage from "./pages/HrOpsPage";
import LoginPage from "./pages/LoginPage";
import NotFoundPage from "./pages/NotFoundPage";
import RecruitmentPage from "./pages/RecruitmentPage";
import WorkflowPage from "./pages/WorkflowPage";
import { HR_ROLES } from "./lib/constants";

const hrOnly = (element) => <RoleRoute roles={HR_ROLES}>{element}</RoleRoute>;
const employeeOnly = (element) => (
  <RoleRoute roles={["employee"]}>{element}</RoleRoute>
);

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={hrOnly(<DashboardPage />)} />
        <Route path="/dashboard" element={<Navigate to="/" replace />} />
        <Route path="/leave" element={hrOnly(<AttendanceLeavePage />)} />
        <Route path="/approvals" element={hrOnly(<ApprovalsPage />)} />
        <Route path="/workflows/:threadId" element={hrOnly(<WorkflowPage />)} />
        <Route path="/recruitment" element={hrOnly(<RecruitmentPage />)} />
        <Route path="/operations" element={hrOnly(<HrOpsPage />)} />
        <Route path="/relations" element={hrOnly(<EmployeeRelationsPage />)} />
        <Route
          path="/audit"
          element={
            <RoleRoute roles={["hr_admin"]}>
              <AuditLogPage />
            </RoleRoute>
          }
        />
        <Route path="/handoff-rules" element={hrOnly(<HandoffRulesPage />)} />
        <Route path="/me" element={employeeOnly(<EmployeeDashboardPage />)} />
        <Route path="/me/apply" element={employeeOnly(<EmployeeApplyLeavePage />)} />
        <Route
          path="/me/attendance"
          element={employeeOnly(<EmployeeAttendancePage />)}
        />
        <Route
          path="/me/pending"
          element={employeeOnly(<EmployeeLeaveListPage status="pending" />)}
        />
        <Route
          path="/me/approved"
          element={employeeOnly(<EmployeeLeaveListPage status="approved" />)}
        />
        <Route
          path="/me/complaints"
          element={employeeOnly(<EmployeeComplaintsPage />)}
        />
        <Route
          path="/me/complaints/new"
          element={employeeOnly(<EmployeeRaiseComplaintPage />)}
        />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
