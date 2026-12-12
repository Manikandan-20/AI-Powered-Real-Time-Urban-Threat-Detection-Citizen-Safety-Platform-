import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { BarChart3, Download, RefreshCw, Users } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { analyticsApi } from '../../api/analyticsApi';
import { getApiErrorMessage } from '../../api/client';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { CardSkeletonGrid, TableSkeleton } from '../../components/common/LoadingSkeleton';
import { exportToCsv, formatLabel } from '../../utils/formatters';

const SEVERITY_COLORS = {
  CRITICAL: '#dc2626',
  HIGH: '#ea580c',
  MEDIUM: '#f59e0b',
  LOW: '#10b981',
};

export function AnalyticsPage() {
  const [data, setData] = useState(null);
  const [days, setDays] = useState(14);
  const [weeks, setWeeks] = useState(8);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const loadAnalytics = useCallback(async () => {
    setError('');
    try {
      const payload = await analyticsApi.getDashboard(days, weeks);
      setData(payload);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load analytics data.'));
    } finally {
      setLoading(false);
    }
  }, [days, weeks]);

  useEffect(() => {
    loadAnalytics();
  }, [loadAnalytics]);

  const handleExportDailyCsv = () => {
    if (!data?.daily_incident_counts?.length) {
      toast.error('No daily incident data available to export.');
      return;
    }
    const ok = exportToCsv('daily_incident_trends.csv', data.daily_incident_counts);
    if (ok) toast.success('Exported daily_incident_trends.csv');
  };

  const handleExportCategoriesCsv = () => {
    if (!data?.incidents_by_category?.length) {
      toast.error('No incident category data available to export.');
      return;
    }
    const ok = exportToCsv('incidents_by_category.csv', data.incidents_by_category);
    if (ok) toast.success('Exported incidents_by_category.csv');
  };

  const crowdDistData = data?.crowd_statistics?.density_distribution
    ? Object.entries(data.crowd_statistics.density_distribution).map(([level, count]) => ({
        level,
        count,
      }))
    : [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Analytics & Reports</h1>
          <p className="text-sm text-slate-500">
            Time-series threat trends, crowd density statistics, emergency report breakdowns, and
            CSV exports.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={days}
            onChange={(e) => setDays(Number(e.target.value))}
            aria-label="Daily window"
            className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value={7}>Last 7 Days</option>
            <option value={14}>Last 14 Days</option>
            <option value={30}>Last 30 Days</option>
          </select>

          <select
            value={weeks}
            onChange={(e) => setWeeks(Number(e.target.value))}
            aria-label="Weekly window"
            className="px-3 py-2 text-sm border border-slate-300 rounded-lg bg-white"
          >
            <option value={4}>Last 4 Weeks</option>
            <option value={8}>Last 8 Weeks</option>
            <option value={12}>Last 12 Weeks</option>
          </select>

          <button
            type="button"
            onClick={handleExportDailyCsv}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="w-3.5 h-3.5" />
            Daily CSV
          </button>

          <button
            type="button"
            onClick={handleExportCategoriesCsv}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-50"
          >
            <Download className="w-3.5 h-3.5" />
            Category CSV
          </button>

          <button
            type="button"
            onClick={loadAnalytics}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-blue-600 text-white text-xs font-semibold hover:bg-blue-700"
          >
            <RefreshCw className="w-3.5 h-3.5" />
            Refresh
          </button>
        </div>
      </div>

      <ErrorBanner message={error} onRetry={loadAnalytics} />

      {loading ? (
        <>
          <CardSkeletonGrid count={4} />
          <TableSkeleton rows={5} />
        </>
      ) : data ? (
        <>
          {/* Summary KPIs */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <div className="text-xs font-semibold uppercase text-slate-500">Total Incidents</div>
              <div className="text-2xl font-bold text-slate-900 mt-1">
                {data.summary.total_incidents}
              </div>
              <div className="text-xs text-slate-500 mt-1">
                {data.summary.open_incidents} currently active
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <div className="text-xs font-semibold uppercase text-slate-500">
                Processed Videos
              </div>
              <div className="text-2xl font-bold text-slate-900 mt-1">
                {data.crowd_statistics.total_processed_videos}
              </div>
              <div className="text-xs text-slate-500 mt-1">
                Peak people: {data.crowd_statistics.max_person_count_recorded} (avg{' '}
                {data.crowd_statistics.average_person_count})
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <div className="text-xs font-semibold uppercase text-slate-500">
                Citizen Emergencies
              </div>
              <div className="text-2xl font-bold text-slate-900 mt-1">
                {data.emergency_statistics.total_reports}
              </div>
              <div className="text-xs text-slate-500 mt-1">
                {data.emergency_statistics.sos_count} SOS requests
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <div className="text-xs font-semibold uppercase text-slate-500">Smart Alerts</div>
              <div className="text-2xl font-bold text-slate-900 mt-1">
                {data.alert_statistics.total_alerts}
              </div>
              <div className="text-xs text-slate-500 mt-1">
                {data.alert_statistics.unread_alerts} unread / {data.alert_statistics.read_alerts}{' '}
                read
              </div>
            </div>
          </div>

          {/* Daily & Weekly Trends */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900 mb-4">
                Daily Incident Counts ({days} Days)
              </h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={data.daily_incident_counts}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis
                      dataKey="period"
                      tick={{ fontSize: 11, fill: '#64748b' }}
                      tickFormatter={(v) => v.slice(5)}
                    />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <Tooltip />
                    <Line
                      type="monotone"
                      dataKey="count"
                      name="Incidents"
                      stroke="#2563eb"
                      strokeWidth={2.5}
                      dot={{ r: 3 }}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900 mb-4">
                Weekly Incident Counts ({weeks} Weeks)
              </h2>
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.weekly_incident_counts}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="period" tick={{ fontSize: 11, fill: '#64748b' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Incidents" fill="#1d4ed8" radius={[6, 6, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Category, Severity, Crowd */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900 mb-4">
                Incidents by Category
              </h2>
              {data.incidents_by_category.length ? (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart
                      data={data.incidents_by_category.map((x) => ({
                        ...x,
                        label: formatLabel(x.label),
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 10, fill: '#64748b' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                      <Tooltip />
                      <Bar dataKey="count" fill="#2563eb" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState icon={BarChart3} title="No category data" />
              )}
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900 mb-4">
                Severity Distribution
              </h2>
              {data.incidents_by_severity.length ? (
                <div className="h-60">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.incidents_by_severity}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="label" tick={{ fontSize: 11, fill: '#64748b' }} />
                      <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                      <Tooltip />
                      <Bar dataKey="count" radius={[4, 4, 0, 0]}>
                        {data.incidents_by_severity.map((entry) => (
                          <Cell
                            key={entry.label}
                            fill={SEVERITY_COLORS[entry.label] || '#3b82f6'}
                          />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              ) : (
                <EmptyState icon={BarChart3} title="No severity data" />
              )}
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs">
              <h2 className="text-base font-semibold text-slate-900 mb-4 flex items-center gap-2">
                <Users className="w-4 h-4 text-blue-600" />
                Crowd Density Distribution
              </h2>
              <div className="h-60">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={crowdDistData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="level" tick={{ fontSize: 11, fill: '#64748b' }} />
                    <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Videos" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Emergency & Alert Statistics Tables */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
              <h2 className="text-base font-semibold text-slate-900">
                Emergency Report Statistics
              </h2>
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <div className="text-xs font-semibold uppercase text-slate-500 mb-2">
                    By Category
                  </div>
                  {data.emergency_statistics.by_category.length === 0 ? (
                    <div className="text-xs text-slate-400">No reports yet.</div>
                  ) : (
                    <ul className="space-y-1.5">
                      {data.emergency_statistics.by_category.map((item) => (
                        <li
                          key={item.label}
                          className="flex justify-between text-xs bg-slate-50 px-3 py-1.5 rounded"
                        >
                          <span>{item.label}</span>
                          <span className="font-bold">{item.count}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <div className="text-xs font-semibold uppercase text-slate-500 mb-2">
                    By Status
                  </div>
                  {data.emergency_statistics.by_status.length === 0 ? (
                    <div className="text-xs text-slate-400">No reports yet.</div>
                  ) : (
                    <ul className="space-y-1.5">
                      {data.emergency_statistics.by_status.map((item) => (
                        <li
                          key={item.label}
                          className="flex justify-between text-xs bg-slate-50 px-3 py-1.5 rounded"
                        >
                          <span>{formatLabel(item.label)}</span>
                          <span className="font-bold">{item.count}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>

            <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-xs space-y-3">
              <h2 className="text-base font-semibold text-slate-900">Alert Statistics</h2>
              <div className="grid grid-cols-2 gap-4 text-sm">
                <div>
                  <div className="text-xs font-semibold uppercase text-slate-500 mb-2">
                    By Alert Type
                  </div>
                  {data.alert_statistics.by_type.length === 0 ? (
                    <div className="text-xs text-slate-400">No alerts yet.</div>
                  ) : (
                    <ul className="space-y-1.5">
                      {data.alert_statistics.by_type.map((item) => (
                        <li
                          key={item.label}
                          className="flex justify-between text-xs bg-slate-50 px-3 py-1.5 rounded"
                        >
                          <span>{formatLabel(item.label)}</span>
                          <span className="font-bold">{item.count}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
                <div>
                  <div className="text-xs font-semibold uppercase text-slate-500 mb-2">
                    By Severity
                  </div>
                  {data.alert_statistics.by_severity.length === 0 ? (
                    <div className="text-xs text-slate-400">No alerts yet.</div>
                  ) : (
                    <ul className="space-y-1.5">
                      {data.alert_statistics.by_severity.map((item) => (
                        <li
                          key={item.label}
                          className="flex justify-between text-xs bg-slate-50 px-3 py-1.5 rounded"
                        >
                          <span>{item.label}</span>
                          <span className="font-bold">{item.count}</span>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </div>
            </div>
          </div>
        </>
      ) : null}
    </div>
  );
}
