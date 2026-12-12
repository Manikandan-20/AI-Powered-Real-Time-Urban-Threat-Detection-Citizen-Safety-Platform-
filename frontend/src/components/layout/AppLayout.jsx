import { useState } from 'react';
import { NavLink, Outlet, useNavigate } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bell,
  Camera,
  LogOut,
  MapPin,
  Menu,
  Radio,
  Shield,
  ShieldAlert,
  Users,
  Video,
  X,
} from 'lucide-react';
import { useAlertSocket } from '../../context/AlertSocketContext';
import { useAuth } from '../../context/AuthContext';
import { ROLES } from '../../utils/constants';

export function AppLayout() {
  const { user, logout } = useAuth();
  const { wsStatus, unreadCount } = useAlertSocket();
  const navigate = useNavigate();
  const [sidebarOpen, setSidebarOpen] = useState(false);

  const isAdmin = user?.role === ROLES.ADMIN;
  const isOperator = user?.role === ROLES.OPERATOR;
  const isStaff = isAdmin || isOperator;

  const navItems = isStaff
    ? [
        { to: '/dashboard', label: 'Command Dashboard', icon: Activity },
        { to: '/cameras', label: 'CCTV Cameras', icon: Camera },
        { to: '/video', label: 'Video & AI Detection', icon: Video },
        { to: '/incidents', label: 'Incidents', icon: AlertTriangle },
        {
          to: '/alerts',
          label: 'Smart Alerts',
          icon: Bell,
          badge: unreadCount > 0 ? unreadCount : null,
        },
        { to: '/emergencies', label: 'Citizen Emergencies', icon: ShieldAlert },
        { to: '/map', label: 'Surveillance Map', icon: MapPin },
        { to: '/analytics', label: 'Analytics & Reports', icon: BarChart3 },
        ...(isAdmin ? [{ to: '/users', label: 'User Access', icon: Users }] : []),
      ]
    : [
        { to: '/citizen', label: 'Citizen Safety Portal', icon: Shield },
      ];

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const wsBadge =
    wsStatus === 'connected'
      ? { dot: 'bg-emerald-500', text: 'WS Live', pill: 'bg-emerald-50 text-emerald-700 border-emerald-200' }
      : wsStatus === 'connecting'
      ? { dot: 'bg-amber-500 animate-pulse', text: 'WS Connecting', pill: 'bg-amber-50 text-amber-700 border-amber-200' }
      : { dot: 'bg-red-500', text: 'WS Offline', pill: 'bg-red-50 text-red-700 border-red-200' };

  const sidebarContent = (
    <div className="flex flex-col h-full bg-slate-950 text-slate-200">
      <div className="flex items-center justify-between px-5 py-5 border-b border-slate-800/80">
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-blue-600 flex items-center justify-center shadow-lg shadow-blue-600/30">
            <Shield className="w-5 h-5 text-white" />
          </div>
          <div>
            <div className="text-sm font-bold text-white tracking-tight">UrbanGuard AI</div>
            <div className="text-[11px] text-slate-400">Threat & Safety Ops</div>
          </div>
        </div>
        <button
          type="button"
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
          aria-label="Close navigation menu"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto" aria-label="Main navigation">
        {navItems.map(({ to, label, icon: Icon, badge }) => (
          <NavLink
            key={to}
            to={to}
            end={to === '/citizen'}
            onClick={() => setSidebarOpen(false)}
            className={({ isActive }) =>
              `flex items-center justify-between px-3.5 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                isActive
                  ? 'bg-blue-600 text-white shadow-sm'
                  : 'text-slate-300 hover:bg-slate-900 hover:text-white'
              }`
            }
          >
            <span className="flex items-center gap-3">
              <Icon className="w-4 h-4 shrink-0" />
              <span>{label}</span>
            </span>
            {badge !== null && badge !== undefined && (
              <span className="ml-2 px-2 py-0.5 text-xs font-bold rounded-full bg-red-600 text-white">
                {badge > 99 ? '99+' : badge}
              </span>
            )}
          </NavLink>
        ))}
      </nav>

      <div className="p-4 border-t border-slate-800/80 bg-slate-900/50">
        <div className="text-xs text-slate-400 mb-1">Signed in as</div>
        <div className="text-sm font-semibold text-white truncate">{user?.full_name}</div>
        <div className="text-xs text-slate-400 truncate mb-3">{user?.email}</div>
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center px-2 py-0.5 rounded text-[11px] font-semibold bg-blue-950 text-blue-300 border border-blue-800">
            {user?.role}
          </span>
          <button
            type="button"
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium text-slate-300 hover:text-white hover:bg-slate-800"
          >
            <LogOut className="w-3.5 h-3.5" />
            Logout
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-100 text-slate-900">
      {/* Desktop sidebar */}
      <aside className="hidden lg:block w-64 shrink-0 border-r border-slate-800">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile drawer */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60"
            onClick={() => setSidebarOpen(false)}
          />
          <aside className="relative w-72 max-w-full h-full z-10 shadow-2xl">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main content area */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="sticky top-0 z-30 bg-white border-b border-slate-200 px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setSidebarOpen(true)}
              className="lg:hidden p-2 rounded-lg text-slate-600 hover:bg-slate-100"
              aria-label="Open navigation menu"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="hidden sm:flex items-center gap-2 text-xs font-medium text-slate-500">
              <span className="inline-block w-2 h-2 rounded-full bg-blue-600" />
              <span>AI-Powered Urban Threat Detection & Citizen Safety Platform</span>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {isStaff && (
              <>
                <span
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium border ${wsBadge.pill}`}
                >
                  <Radio className="w-3.5 h-3.5" />
                  <span className={`w-2 h-2 rounded-full ${wsBadge.dot}`} />
                  <span className="hidden sm:inline">{wsBadge.text}</span>
                </span>

                <button
                  type="button"
                  onClick={() => navigate('/alerts')}
                  className="relative p-2 rounded-lg text-slate-600 hover:bg-slate-100"
                  aria-label="View alerts"
                >
                  <Bell className="w-5 h-5" />
                  {unreadCount > 0 && (
                    <span className="absolute -top-0.5 -right-0.5 min-w-[18px] h-[18px] px-1 flex items-center justify-center rounded-full bg-red-600 text-white text-[10px] font-bold">
                      {unreadCount > 99 ? '99+' : unreadCount}
                    </span>
                  )}
                </button>
              </>
            )}

            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-700 bg-slate-100 hover:bg-slate-200"
            >
              <LogOut className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">Sign Out</span>
            </button>
          </div>
        </header>

        <main className="flex-1 p-4 sm:p-6 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
