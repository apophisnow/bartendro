import { Navigate, Outlet } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import Waiting from "@/components/Waiting";

/**
 * A route somebody has to be logged in for.
 *
 * `staffOnly` is the important half. A guest who taps a glass is
 * authenticated -- that is the whole design, and it is what lets them reach
 * their own account -- but authenticated is not authorised, and without this
 * every page under /admin would open for them. The endpoints behind those
 * pages refuse a guest anyway, so what it prevents is not a breach but a
 * screenful of red toasts and a menu that lies about what somebody can do.
 */
export default function ProtectedRoute({ staffOnly = false }: { staffOnly?: boolean }) {
  const { isAuthenticated, isStaff, isLoading } = useAuth();

  if (isLoading) {
    return <Waiting />;
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  // Sent to their own account rather than to the login page: they are logged
  // in, and being told to log in when you already are is a dead end.
  if (staffOnly && !isStaff) {
    return <Navigate to="/me" replace />;
  }

  return <Outlet />;
}
