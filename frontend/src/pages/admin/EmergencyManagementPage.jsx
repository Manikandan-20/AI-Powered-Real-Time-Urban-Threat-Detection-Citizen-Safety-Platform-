import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Eye, MapPin, RefreshCw, ShieldAlert, Siren, X } from 'lucide-react';
import { getApiErrorMessage } from '../../api/client';
import { emergencyApi } from '../../api/emergencyApi';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { TableSkeleton } from '../../components/common/LoadingSkeleton';
import { StatusBadge } from '../../components/common/StatusBadge';
import { useAlertSocket } from '../../context/AlertSocketContext';
import { EMERGENCY_CATEGORIES, EMERGENCY_STATUSES, PROTOTYPE_NOTICE } from '../../utils/constants';
import { formatDateTime, formatLabel } from '../../utils/formatters';

export function EmergencyManagementPage() {
  const { latestAlert } = useAlertSocket();
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  const [categoryFilter, setCategoryFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [sosOnly, setSosOnly] = useState(false);

  const [selectedReport, setSelectedReport] = useState(null);
  const [updatingId, setUpdatingId] = useState(null);

  const loadReports = useCallback(async () => {
    setError('');
    try {
      const data = await emergencyApi.listAllReports({
        category: categoryFilter,
        status: statusFilter,
        sos_only: sosOnly,
        limit: 200,
      });
      setReports(data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load citizen emergency reports.'));
    } finally {
      setLoading(false);
    }
  }, [categoryFilter, statusFilter, sosOnly]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  useEffect(() => {
    if (
      latestAlert &&
      (latestAlert.alert_type === 'CITIZEN_SOS' || latestAlert.alert_type === 'EMERGENCY_REPORT')
    ) {
      loadReports();
    }
  }, [latestAlert, loadReports]);

  const handleStatusUpdate = async (reportId, newStatus) => {
    setUpdatingId(reportId);
    try {
      const updated = await emergencyApi.updateStatus(reportId, newStatus);
      setReports((prev) => prev.map((r) => (r.id === reportId ? updated : r)));
      if (selectedReport?.id === reportId) {
        setSelectedReport(updated);
      }
      toast.success(`Report #${reportId} updated to ${formatLabel(newStatus)}.`);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to update report status.'));
    } finally {
      setUpdatingId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Citizen Emergency & SOS Triage</h1>
          <p className="text-sm text-slate-500">
            Review citizen-submitted SOS requests and hazard reports routed to the admin dashboard.
          </p>
        </div>
        <button
          type="button"
          onClick={loadReports}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      <div className="bg-amber-50 border border-amber-200 text-amber-900 rounded-xl px-4 py-3 text-xs">
        {PROTOTYPE_NOTICE}
      </div>

      {/* Filters */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs flex flex-wrap items-center gap-4">
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          aria-label="Filter by emergency category"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
        >
          <option value="">All Categories</option>
          {EMERGENCY_CATEGORIES.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by emergency status"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg"
        >
          <option value="">All Statuses</option>
          {EMERGENCY_STATUSES.map((s) => (
            <option key={s} value={s}>{formatLabel(s)}</option>
          ))}
        </select>

        <label className="inline-flex items-center gap-2 text-sm font-medium text-slate-700 cursor-pointer">
          <input
            type="checkbox"
            checked={sosOnly}
            onChange={(e) => setSosOnly(e.target.checked)}
            className="rounded border-slate-300 text-red-600 focus:ring-red-500"
          />
          SOS requests only
        </label>
      </div>

      <ErrorBanner message={error} onRetry={loadReports} />

      {loading ? (
        <TableSkeleton rows={5} />
      ) : reports.length === 0 ? (
        <EmptyState
          icon={ShieldAlert}
          title="No emergency reports found"
          description="Citizen SOS requests and safety reports will appear here."
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-semibold">ID</th>
                  <th className="px-4 py-3 font-semibold">Type</th>
                  <th className="px-4 py-3 font-semibold">Category</th>
                  <th className="px-4 py-3 font-semibold">Location / Address</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Submitted</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {reports.map((rep) => (
                  <tr
                    key={rep.id}
                    className={rep.is_sos ? 'bg-red-50/40 hover:bg-red-50/70' : 'hover:bg-slate-50/70'}
                  >
                    <td className="px-4 py-3 font-mono text-xs text-slate-500">#{rep.id}</td>
                    <td className="px-4 py-3">
                      {rep.is_sos ? (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-xs font-bold bg-red-600 text-white">
                          <Siren className="w-3 h-3" />
                          SOS
                        </span>
                      ) : (
                        <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-slate-100 text-slate-700">
                          Report
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 font-semibold text-slate-900">{rep.category}</td>
                    <td className="px-4 py-3 text-xs text-slate-600 max-w-xs">
                      {rep.location_consent && rep.latitude !== null && rep.longitude !== null && (
                        <div className="font-mono text-blue-700">
                          GPS: {rep.latitude.toFixed(5)}, {rep.longitude.toFixed(5)}
                        </div>
                      )}
                      {rep.manual_address && <div className="truncate">{rep.manual_address}</div>}
                      {!rep.location_consent && !rep.manual_address && (
                        <span className="text-slate-400">Location not shared</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={rep.status}
                        disabled={updatingId === rep.id}
                        onChange={(e) => handleStatusUpdate(rep.id, e.target.value)}
                        aria-label={`Update status for report ${rep.id}`}
                        className="px-2 py-1 text-xs font-medium border border-slate-300 rounded-lg bg-white"
                      >
                        {EMERGENCY_STATUSES.map((s) => (
                          <option key={s} value={s}>{formatLabel(s)}</option>
                        ))}
                      </select>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                      {formatDateTime(rep.created_at)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        type="button"
                        onClick={() => setSelectedReport(rep)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-blue-700 hover:bg-blue-50"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        Details
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Detail Modal */}
      {selectedReport && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-lg w-full p-6 space-y-4">
            <div className="flex items-start justify-between border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-lg font-bold text-slate-900">
                    {selectedReport.is_sos ? 'Citizen SOS' : 'Emergency Report'} #{selectedReport.id}
                  </h3>
                  <StatusBadge status={selectedReport.status} />
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Category: {selectedReport.category} • {formatDateTime(selectedReport.created_at)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedReport(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-800">
              {selectedReport.description}
            </div>

            <div className="space-y-2 text-sm">
              <div className="flex items-center gap-2 font-semibold text-slate-800">
                <MapPin className="w-4 h-4 text-blue-600" />
                Location Information
              </div>
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-1 text-slate-700">
                <div>
                  Consent Granted:{' '}
                  <strong>{selectedReport.location_consent ? 'Yes' : 'No'}</strong>
                </div>
                {selectedReport.location_consent &&
                  selectedReport.latitude !== null &&
                  selectedReport.longitude !== null && (
                    <div className="font-mono text-blue-700">
                      Coordinates: {selectedReport.latitude}, {selectedReport.longitude}
                    </div>
                  )}
                <div>
                  Manual Address:{' '}
                  <span>{selectedReport.manual_address || 'Not provided'}</span>
                </div>
                <div>
                  Linked Incident ID: <span>{selectedReport.incident_id ?? 'None'}</span>
                </div>
              </div>
            </div>

            <div className="flex items-center justify-between pt-2 border-t border-slate-100">
              <span className="text-xs font-medium text-slate-600">Update Workflow Status</span>
              <select
                value={selectedReport.status}
                onChange={(e) => handleStatusUpdate(selectedReport.id, e.target.value)}
                className="px-3 py-1.5 text-sm border border-slate-300 rounded-lg bg-white"
              >
                {EMERGENCY_STATUSES.map((s) => (
                  <option key={s} value={s}>{formatLabel(s)}</option>
                ))}
              </select>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
