import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertOctagon,
  AlertTriangle,
  Bell,
  Camera,
  RefreshCw,
  ShieldAlert,
  Activity,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { alertsApi } from '../../api/alertsApi';
import { analyticsApi } from '../../api/analyticsApi';
import { getApiErrorMessage } from '../../api/client';
import { incidentsApi } from '../../api/incidentsApi';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { CardSkeletonGrid, TableSkeleton } from '../../components/common/LoadingSkeleton';
import { SeverityBadge, StatusBadge } from '../../components/common/StatusBadge';
import { useAlertSocket } from '../../context/AlertSocketContext';
import { formatDateTime, formatLabel } from '../../utils/formatters';

const SEVERITY_COLORS = {
  CRITICAL: '#dc2626',
  HIGH: '#ea580c',
  MEDIUM: '#f59e0b',
  LOW: '#10b981',
};

export function DashboardPage() {
  const { latestAlert } = useAlertSocket();
  const [dashboard, setDashboard] = useState(null);
  const [recentIncidents, setRecentIncidents] = useState([]);
  const [recentAlerts, setRecentAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadDashboard = useCallback(async () => {
    setError('');
    try {
      const [dashData, incData, alertData] = await Promise.all([
        analyticsApi.getDashboard(14, 8),
        incidentsApi.list({ limit: 6 }),
        alertsApi.list({ limit: 6 }),
      ]);
      setDashboard(dashData);
      setRecentIncidents(incData);
      setRecentAlerts(alertData);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load command dashboard data.'));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    if (latestAlert) {
      loadDashboard();
    }
  }, [latestAlert, loadDashboard]);

  const summary = dashboard?.summary;
  const criticalCount =
    dashboard?.incidents_by_severity?.find((s) => s.label === 'CRITICAL')?.count ?? 0;

  const kpiCards = summary
    ? [
        {
          label: 'Total Incidents',
          value: summary.total_incidents,
          sub: `${summary.total_video_jobs} video jobs logged`,
          icon: Activity,
          accent: 'text-blue-600 bg-blue-50',
        },
        {
          label: 'Active Incidents',
          value: summary.open_incidents,
          sub: 'Open or in progress',
          icon: AlertTriangle,
          accent: 'text-orange-600 bg-orange-50',
        },
        {
          label: 'Critical Incidents',
          value: criticalCount,
          sub: 'Highest severity tier',
          icon: AlertOctagon,
          accent: 'text-red-600 bg-red-50',
        },
        {
          label: 'Registered Cameras',
          value: summary.total_cameras,
          sub: `${summary.active_cameras} active`,
          icon: Camera,
          accent: 'text-emerald-600 bg-emerald-50',
        },
        {
          label: 'Unread Alerts',
          value: summary.unread_alerts,
          sub: `${summary.total_alerts} total alerts`,
          icon: Bell,
          accent: 'text-red-600 bg-red-50',
        },
        {
          label: 'Citizen Reports',
          value: summary.total_emergency_reports,
          sub: `${dashboard?.emergency_statistics?.sos_count ?? 0} SOS requests`,
          icon: ShieldAlert,
          accent: 'text-indigo-600 bg-indigo-50',
        },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Security Command Dashboard</h1>
          <p className="text-sm text-slate-500">
            Live overview of detected threats, CCTV cameras, citizen emergencies, and smart alerts.
          </p>
        </div>
        <button
          type="button"
          onClick={loadDashboard}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh Data
        </button>
      </div>

      <ErrorBanner message={error} onRetry={loadDashboard} />

      {loading ? (
        <>
          <CardSkeletonGrid count={6} />
          <TableSkeleton rows={5} />
        </>
      ) : (
        <>
          {/* KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
            {kpiCards.map(({ label, value, sub, icon: Icon, accent }) => (
              <div
                key={label}
                className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs flex flex-col justify-between"
              >
                <div className="flex items-center justify-between mb-3">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                    {label}
                  </span>
                  <div className={`p-2 rounded-lg ${accent}`}>
                    <Icon className="w-4 h-4" />
                  </div>
                </div>
                <div className="text-2xl font-bold text-slate-900">{value}</div>
                <div className="text-xs text-slate-500 mt-1">{sub}</div>
              </div>
            ))}
          </div>

          {/* Charts row */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Daily Incident Trend */}
            <div className="lg:col-span-2 bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <div className="flex items-center justify-between mb-4">
                <div>
                  <h2 className="text-base font-semibold text-slate-900">
                    Daily Incident Trends (14 Days)
                  </h2>
                  <p className="text-xs text-slate-500">
                    Incidents recorded per UTC calendar day
                  </p>
                </div>
              </div>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={dashboard?.daily_incident_counts || []}>
                    <defs>
                      <linearGradient id="incidentTrendFill" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#2563eb" stopOpacity={0.28} />
                        <stop offset="95%" stopColor="#2563eb" stopOpacity={0.02} />
                      </linearGradient>
                    </defs>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="period"
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      tickFormatter={(v) => v.slice(5)}
                    />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey="count"
                      name="Incidents"
                      stroke="#2563eb"
                      strokeWidth={2}
                      fill="url(#incidentTrendFill)"
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Severity Distribution */}
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900 mb-1">
                Severity Distribution
              </h2>
              <p className="text-xs text-slate-500 mb-4">Incidents grouped by severity level</p>
              {dashboard?.incidents_by_severity?.length ? (
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <PieChart>
                      <Pie
                        data={dashboard.incidents_by_severity}
                        dataKey="count"
                        nameKey="label"
                        cx="50%"
                        cy="50%"
                        innerRadius={48}
                        outerRadius={80}
                        paddingAngle={3}
                        label={({ label, count }) => `${label}: ${count}`}
                      >
                        {dashboard.incidents_by_severity.map((entry) => (
                          <Cell
                            key={entry.label}
                            fill={SEVERITY_COLORS[entry.label] || '#3b82f6'}
                          />
                        ))}
                      </Pie>
                      <Tooltip />
                    </PieChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState
                  icon={AlertTriangle}
                  title="No incident severity data"
                  description="Incidents created from video detections or citizen reports will appear here."
                />
              )}
            </div>
          </div>

          {/* Category Distribution */}
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
            <h2 className="text-base font-semibold text-slate-900 mb-1">
              Incident Category Distribution
            </h2>
            <p className="text-xs text-slate-500 mb-4">Total incidents grouped by threat type</p>
            {dashboard?.incidents_by_category?.length ? (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={dashboard.incidents_by_category.map((item) => ({
                      ...item,
                      displayLabel: formatLabel(item.label),
                    }))}
                  >
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="displayLabel" tick={{ fontSize: 11, fill: '#64748b' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Incidents" fill="#2563eb" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            ) : (
              <EmptyState
                icon={Activity}
                title="No incident categories recorded"
                description="Process a CCTV video or submit a test incident to populate category analytics."
              />
            )}
          </div>

          {/* Recent Incidents & Recent Alerts */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-semibold text-slate-900">Recent Incidents</h2>
                <Link
                  to="/incidents"
                  className="text-xs font-semibold text-blue-600 hover:text-blue-700"
                >
                  View all
                </Link>
              </div>
              {recentIncidents.length === 0 ? (
                <EmptyState
                  icon={AlertTriangle}
                  title="No incidents yet"
                  description="Detected threats and citizen emergencies will appear here."
                />
              ) : (
                <div className="divide-y divide-slate-100">
                  {recentIncidents.map((inc) => (
                    <div key={inc.id} className="py-3 flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-semibold text-slate-900">
                            {formatLabel(inc.incident_type)}
                          </span>
                          <SeverityBadge severity={inc.severity} />
                          <StatusBadge status={inc.status} />
                        </div>
                        <p className="text-xs text-slate-600 mt-1 line-clamp-2">{inc.description}</p>
                        <div className="text-[11px] text-slate-400 mt-1">
                          {formatDateTime(inc.timestamp)}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <div className="flex items-center justify-between mb-4">
                <h2 className="text-base font-semibold text-slate-900">Recent Smart Alerts</h2>
                <Link
                  to="/alerts"
                  className="text-xs font-semibold text-blue-600 hover:text-blue-700"
                >
                  Open Alerts Center
                </Link>
              </div>
              {recentAlerts.length === 0 ? (
                <EmptyState
                  icon={Bell}
                  title="No alerts generated"
                  description="High-severity threats and citizen SOS alerts appear here in real time."
                />
              ) : (
                <div className="divide-y divide-slate-100">
                  {recentAlerts.map((alert) => (
                    <div key={alert.id} className="py-3 flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-semibold text-slate-900">
                            {formatLabel(alert.alert_type)}
                          </span>
                          <SeverityBadge severity={alert.severity} />
                          {!alert.is_read && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-100 text-blue-800">
                              UNREAD
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-600 mt-1">{alert.message}</p>
                        <div className="text-[11px] text-slate-400 mt-1">
                          {formatDateTime(alert.timestamp)}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
