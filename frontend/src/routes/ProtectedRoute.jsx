import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { ROLES } from '../utils/constants';

export function getDefaultHomeRoute(role) {
  if (role === ROLES.ADMIN || role === ROLES.OPERATOR) {
    return '/dashboard';
  }
  return '/citizen';
}

export function ProtectedRoute({ allowedRoles }) {
  const { isAuthenticated, user, loading } = useAuth();

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-100">
        <div className="text-sm font-medium text-slate-600 animate-pulse">
          Verifying session...
        </div>
      </div>
    );
  }

  if (!isAuthenticated || !user) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(user.role)) {
    return <Navigate to={getDefaultHomeRoute(user.role)} replace />;
  }

  return <Outlet />;
}
