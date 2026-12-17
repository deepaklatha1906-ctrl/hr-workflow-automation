import { Navigate } from "react-router-dom";

import { useAuth } from "../hooks/useAuth";

/**
 * Restrict a route to the given roles.
 *
 * Must be nested inside ProtectedRoute so a user is always present.
 * Unauthorized users are sent to the home page for their own role.
 */
export default function RoleRoute({ roles, children }) {
  const { user } = useAuth();

  if (!roles.includes(user?.role)) {
    return <Navigate to={user?.role === "employee" ? "/me" : "/"} replace />;
  }

  return children;
}
