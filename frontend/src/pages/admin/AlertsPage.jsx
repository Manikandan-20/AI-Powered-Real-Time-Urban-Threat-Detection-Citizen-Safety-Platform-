import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Bell, Check, CheckCheck, Radio, RefreshCw } from 'lucide-react';
import { alertsApi } from '../../api/alertsApi';
import { getApiErrorMessage } from '../../api/client';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { TableSkeleton } from '../../components/common/LoadingSkeleton';
import { SeverityBadge } from '../../components/common/StatusBadge';
import { useAlertSocket } from '../../context/AlertSocketContext';
import { ALERT_TYPES, INCIDENT_SEVERITIES } from '../../utils/constants';
import { formatDateTime, formatLabel } from '../../utils/formatters';

export function AlertsPage() {
  const { wsStatus, unreadCount, setUnreadCount, latestAlert, refreshUnreadCount } =
    useAlertSocket();

  const [alerts, setAlerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [unreadOnly, setUnreadOnly] = useState(false);
  const [severityFilter, setSeverityFilter] = useState('');
  const [typeFilter, setTypeFilter] = useState('');
  const [markingAll, setMarkingAll] = useState(false);

  const loadAlerts = useCallback(async () => {
    setError('');
    try {
      const data = await alertsApi.list({
        unread_only: unreadOnly,
        severity: severityFilter,
        alert_type: typeFilter,
        limit: 200,
      });
      setAlerts(data);
      await refreshUnreadCount();
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load smart alerts.'));
    } finally {
      setLoading(false);
    }
  }, [unreadOnly, severityFilter, typeFilter, refreshUnreadCount]);

  useEffect(() => {
    loadAlerts();
  }, [loadAlerts]);

  useEffect(() => {
    if (latestAlert) {
      loadAlerts();
    }
  }, [latestAlert, loadAlerts]);

  const handleMarkRead = async (alertId) => {
    try {
      const updated = await alertsApi.markAsRead(alertId);
      setAlerts((prev) =>
        unreadOnly
          ? prev.filter((a) => a.id !== alertId)
          : prev.map((a) => (a.id === alertId ? updated : a))
      );
      setUnreadCount((prev) => Math.max(0, prev - 1));
      toast.success(`Alert #${alertId} marked as read.`);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to mark alert as read.'));
    }
  };

  const handleMarkAllRead = async () => {
    setMarkingAll(true);
    try {
      const res = await alertsApi.markAllRead();
      toast.success(`Marked ${res.marked_read ?? 0} alert(s) as read.`);
      setUnreadCount(0);
      await loadAlerts();
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to mark all alerts as read.'));
    } finally {
      setMarkingAll(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Smart Alerts Center</h1>
          <p className="text-sm text-slate-500">
            Real-time WebSocket threat notifications with cooldown deduplication and read tracking.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <span
            className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg text-xs font-semibold border ${
              wsStatus === 'connected'
                ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                : wsStatus === 'connecting'
                ? 'bg-amber-50 text-amber-800 border-amber-200'
                : 'bg-red-50 text-red-800 border-red-200'
            }`}
          >
            <Radio className="w-3.5 h-3.5" />
            WebSocket: {wsStatus.toUpperCase()}
          </span>

          <button
            type="button"
            onClick={loadAlerts}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
          >
            <RefreshCw className="w-4 h-4" />
            Refresh
          </button>

          <button
            type="button"
            disabled={markingAll || unreadCount === 0}
            onClick={handleMarkAllRead}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-sm font-semibold disabled:opacity-50"
          >
            <CheckCheck className="w-4 h-4" />
            Mark All Read ({unreadCount})
          </button>
        </div>
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs flex flex-wrap items-center gap-4">
        <select
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          aria-label="Filter alerts by severity"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
        >
          <option value="">All Severities</option>
          {INCIDENT_SEVERITIES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>

        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          aria-label="Filter alerts by type"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
        >
          <option value="">All Alert Types</option>
          {ALERT_TYPES.map((t) => (
            <option key={t} value={t}>{formatLabel(t)}</option>
          ))}
        </select>

        <label className="inline-flex items-center gap-2 text-sm font-medium text-slate-700 cursor-pointer">
          <input
            type="checkbox"
            checked={unreadOnly}
            onChange={(e) => setUnreadOnly(e.target.checked)}
            className="rounded border-slate-300 text-blue-600 focus:ring-blue-500"
          />
          Show unread only
        </label>
      </div>

      <ErrorBanner message={error} onRetry={loadAlerts} />

      {loading ? (
        <TableSkeleton rows={5} />
      ) : alerts.length === 0 ? (
        <EmptyState
          icon={Bell}
          title="No alerts match the current filter"
          description="New alerts from CCTV AI detections or Citizen SOS reports will stream here automatically."
        />
      ) : (
        <div className="space-y-3">
          {alerts.map((alert) => (
            <div
              key={alert.id}
              className={`rounded-xl border p-4 shadow-xs transition-colors flex flex-col sm:flex-row sm:items-center justify-between gap-4 ${
                alert.is_read
                  ? 'bg-white border-slate-200'
                  : 'bg-blue-50/40 border-blue-200'
              }`}
            >
              <div className="space-y-1.5">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="font-mono text-xs text-slate-500">#{alert.id}</span>
                  <span className="text-sm font-bold text-slate-900">
                    {formatLabel(alert.alert_type)}
                  </span>
                  <SeverityBadge severity={alert.severity} />
                  {!alert.is_read ? (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-blue-600 text-white">
                      NEW
                    </span>
                  ) : (
                    <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-slate-100 text-slate-600">
                      READ
                    </span>
                  )}
                </div>
                <p className="text-sm text-slate-700">{alert.message}</p>
                <div className="text-xs text-slate-500 flex flex-wrap gap-3">
                  <span>{formatDateTime(alert.timestamp)}</span>
                  {alert.incident_id && <span>Incident #{alert.incident_id}</span>}
                  {alert.emergency_report_id && (
                    <span>Emergency Report #{alert.emergency_report_id}</span>
                  )}
                  {alert.camera_id && <span>Camera #{alert.camera_id}</span>}
                </div>
              </div>

              {!alert.is_read && (
                <button
                  type="button"
                  onClick={() => handleMarkRead(alert.id)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white border border-slate-300 text-xs font-semibold text-slate-700 hover:bg-slate-100 shrink-0 self-start sm:self-center"
                >
                  <Check className="w-3.5 h-3.5 text-emerald-600" />
                  Mark as Read
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
