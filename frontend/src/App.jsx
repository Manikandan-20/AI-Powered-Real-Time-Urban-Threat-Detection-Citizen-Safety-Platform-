import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Toaster } from 'react-hot-toast';
import { AppLayout } from './components/layout/AppLayout';
import { AlertSocketProvider } from './context/AlertSocketContext';
import { AuthProvider, useAuth } from './context/AuthContext';
import { AlertsPage } from './pages/admin/AlertsPage';
import { AnalyticsPage } from './pages/admin/AnalyticsPage';
import { CamerasPage } from './pages/admin/CamerasPage';
import { DashboardPage } from './pages/admin/DashboardPage';
import { EmergencyManagementPage } from './pages/admin/EmergencyManagementPage';
import { IncidentsPage } from './pages/admin/IncidentsPage';
import { MapPage } from './pages/admin/MapPage';
import { UsersPage } from './pages/admin/UsersPage';
import { VideoDetectionPage } from './pages/admin/VideoDetectionPage';
import { LoginPage } from './pages/auth/LoginPage';
import { RegisterPage } from './pages/auth/RegisterPage';
import { CitizenPortalPage } from './pages/citizen/CitizenPortalPage';
import { ProtectedRoute, getDefaultHomeRoute } from './routes/ProtectedRoute';
import { ROLES } from './utils/constants';

function HomeRedirect() {
  const { isAuthenticated, user, loading } = useAuth();
  if (loading) return null;
  if (!isAuthenticated || !user) return <Navigate to="/login" replace />;
  return <Navigate to={getDefaultHomeRoute(user.role)} replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <AlertSocketProvider>
          <Toaster position="top-right" />
          <Routes>
            <Route path="/" element={<HomeRedirect />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/register" element={<RegisterPage />} />

            {/* ADMIN & OPERATOR surveillance dashboard routes */}
            <Route element={<ProtectedRoute allowedRoles={[ROLES.ADMIN, ROLES.OPERATOR]} />}>
              <Route element={<AppLayout />}>
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/cameras" element={<CamerasPage />} />
                <Route path="/video" element={<VideoDetectionPage />} />
                <Route path="/incidents" element={<IncidentsPage />} />
                <Route path="/alerts" element={<AlertsPage />} />
                <Route path="/emergencies" element={<EmergencyManagementPage />} />
                <Route path="/map" element={<MapPage />} />
                <Route path="/analytics" element={<AnalyticsPage />} />
              </Route>
            </Route>

            {/* ADMIN-only routes */}
            <Route element={<ProtectedRoute allowedRoles={[ROLES.ADMIN]} />}>
              <Route element={<AppLayout />}>
                <Route path="/users" element={<UsersPage />} />
              </Route>
            </Route>

            {/* CITIZEN routes (also reachable if an Admin/Operator visits explicitly) */}
            <Route
              element={
                <ProtectedRoute allowedRoles={[ROLES.CITIZEN, ROLES.ADMIN, ROLES.OPERATOR]} />
              }
            >
              <Route element={<AppLayout />}>
                <Route path="/citizen" element={<CitizenPortalPage />} />
              </Route>
            </Route>

            <Route path="*" element={<HomeRedirect />} />
          </Routes>
        </AlertSocketProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
