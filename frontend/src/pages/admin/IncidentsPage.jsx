import { useCallback, useEffect, useMemo, useState } from 'react';
import toast from 'react-hot-toast';
import { AlertTriangle, Eye, RefreshCw, Search, Trash2, X } from 'lucide-react';
import { getApiErrorMessage } from '../../api/client';
import { incidentsApi } from '../../api/incidentsApi';
import { AuthorizedEvidenceImage } from '../../components/common/AuthorizedEvidenceImage';
import { ConfirmDialog } from '../../components/common/ConfirmDialog';
import { EmptyState } from '../../components/common/EmptyState';
import { ErrorBanner } from '../../components/common/ErrorBanner';
import { TableSkeleton } from '../../components/common/LoadingSkeleton';
import { SeverityBadge, StatusBadge } from '../../components/common/StatusBadge';
import { useAuth } from '../../context/AuthContext';
import {
  INCIDENT_SEVERITIES,
  INCIDENT_STATUSES,
  INCIDENT_TYPES,
  ROLES,
} from '../../utils/constants';
import { formatDateTime, formatLabel } from '../../utils/formatters';

export function IncidentsPage() {
  const { user } = useAuth();
  const isAdmin = user?.role === ROLES.ADMIN;

  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  // Server-side filters
  const [incidentType, setIncidentType] = useState('');
  const [severity, setSeverity] = useState('');
  const [statusFilter, setStatusFilter] = useState('');

  // Client-side search & date range
  const [searchText, setSearchText] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');

  const [selectedIncident, setSelectedIncident] = useState(null);
  const [updatingId, setUpdatingId] = useState(null);
  const [deleteTarget, setDeleteTarget] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const loadIncidents = useCallback(async () => {
    setError('');
    try {
      const data = await incidentsApi.list({
        incident_type: incidentType,
        severity,
        status: statusFilter,
        limit: 200,
      });
      setIncidents(data);
    } catch (err) {
      setError(getApiErrorMessage(err, 'Failed to load incidents.'));
    } finally {
      setLoading(false);
    }
  }, [incidentType, severity, statusFilter]);

  useEffect(() => {
    loadIncidents();
  }, [loadIncidents]);

  const filteredIncidents = useMemo(() => {
    return incidents.filter((inc) => {
      if (searchText.trim()) {
        const q = searchText.trim().toLowerCase();
        const matchesText =
          inc.description?.toLowerCase().includes(q) ||
          inc.incident_type?.toLowerCase().includes(q) ||
          String(inc.id).includes(q);
        if (!matchesText) return false;
      }
      if (dateFrom) {
        const ts = new Date(inc.timestamp);
        const start = new Date(`${dateFrom}T00:00:00`);
        if (ts < start) return false;
      }
      if (dateTo) {
        const ts = new Date(inc.timestamp);
        const end = new Date(`${dateTo}T23:59:59`);
        if (ts > end) return false;
      }
      return true;
    });
  }, [incidents, searchText, dateFrom, dateTo]);

  const handleStatusChange = async (incidentId, newStatus) => {
    setUpdatingId(incidentId);
    try {
      const updated = await incidentsApi.updateStatus(incidentId, newStatus);
      setIncidents((prev) => prev.map((i) => (i.id === incidentId ? updated : i)));
      if (selectedIncident?.id === incidentId) {
        setSelectedIncident(updated);
      }
      toast.success(`Incident #${incidentId} status updated to ${formatLabel(newStatus)}.`);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to update incident status.'));
    } finally {
      setUpdatingId(null);
    }
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await incidentsApi.remove(deleteTarget.id);
      toast.success(`Incident #${deleteTarget.id} deleted.`);
      setIncidents((prev) => prev.filter((i) => i.id !== deleteTarget.id));
      if (selectedIncident?.id === deleteTarget.id) {
        setSelectedIncident(null);
      }
      setDeleteTarget(null);
    } catch (err) {
      toast.error(getApiErrorMessage(err, 'Failed to delete incident.'));
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900">Incident Management</h1>
          <p className="text-sm text-slate-500">
            Review AI-detected threats and citizen emergency incidents, inspect evidence, and
            manage resolution workflows.
          </p>
        </div>
        <button
          type="button"
          onClick={loadIncidents}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-lg bg-white border border-slate-300 text-sm font-medium text-slate-700 hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </div>

      {/* Filters bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-xs grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3">
        <div className="lg:col-span-2 relative">
          <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={searchText}
            onChange={(e) => setSearchText(e.target.value)}
            placeholder="Search description or ID..."
            className="w-full pl-9 pr-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
          />
        </div>

        <select
          value={incidentType}
          onChange={(e) => setIncidentType(e.target.value)}
          aria-label="Filter by incident category"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
        >
          <option value="">All Categories</option>
          {INCIDENT_TYPES.map((t) => (
            <option key={t} value={t}>{formatLabel(t)}</option>
          ))}
        </select>

        <select
          value={severity}
          onChange={(e) => setSeverity(e.target.value)}
          aria-label="Filter by severity"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
        >
          <option value="">All Severities</option>
          {INCIDENT_SEVERITIES.map((s) => (
            <option key={s} value={s}>{s}</option>
          ))}
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by status"
          className="px-3 py-2 text-sm border border-slate-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:outline-none"
        >
          <option value="">All Statuses</option>
          {INCIDENT_STATUSES.map((s) => (
            <option key={s} value={s}>{formatLabel(s)}</option>
          ))}
        </select>

        <div className="flex gap-2">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="From date"
            className="w-1/2 px-2 py-2 text-xs border border-slate-300 rounded-lg"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="To date"
            className="w-1/2 px-2 py-2 text-xs border border-slate-300 rounded-lg"
          />
        </div>
      </div>

      <ErrorBanner message={error} onRetry={loadIncidents} />

      {loading ? (
        <TableSkeleton rows={6} />
      ) : filteredIncidents.length === 0 ? (
        <EmptyState
          icon={AlertTriangle}
          title="No matching incidents"
          description="Try clearing filters or process a CCTV video to generate incident detections."
        />
      ) : (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-50 border-b border-slate-200 text-xs uppercase text-slate-500">
                <tr>
                  <th className="px-4 py-3 font-semibold">ID</th>
                  <th className="px-4 py-3 font-semibold">Category</th>
                  <th className="px-4 py-3 font-semibold">Severity</th>
                  <th className="px-4 py-3 font-semibold">Confidence</th>
                  <th className="px-4 py-3 font-semibold">Description</th>
                  <th className="px-4 py-3 font-semibold">Status</th>
                  <th className="px-4 py-3 font-semibold">Timestamp</th>
                  <th className="px-4 py-3 font-semibold text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredIncidents.map((inc) => (
                  <tr key={inc.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono text-xs text-slate-500">#{inc.id}</td>
                    <td className="px-4 py-3 font-semibold text-slate-900">
                      {formatLabel(inc.incident_type)}
                    </td>
                    <td className="px-4 py-3">
                      <SeverityBadge severity={inc.severity} />
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      {inc.confidence_score !== null && inc.confidence_score !== undefined
                        ? `${(inc.confidence_score * 100).toFixed(1)}%`
                        : '—'}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-600 max-w-xs truncate">
                      {inc.description}
                    </td>
                    <td className="px-4 py-3">
                      <select
                        value={inc.status}
                        disabled={updatingId === inc.id}
                        onChange={(e) => handleStatusChange(inc.id, e.target.value)}
                        aria-label={`Status for incident ${inc.id}`}
                        className="px-2 py-1 text-xs font-medium border border-slate-300 rounded-lg bg-white"
                      >
                        {INCIDENT_STATUSES.map((s) => (
                          <option key={s} value={s}>{formatLabel(s)}</option>
                        ))}
                      </select>
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-500 whitespace-nowrap">
                      {formatDateTime(inc.timestamp)}
                    </td>
                    <td className="px-4 py-3 text-right space-x-1 whitespace-nowrap">
                      <button
                        type="button"
                        onClick={() => setSelectedIncident(inc)}
                        className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-blue-700 hover:bg-blue-50"
                      >
                        <Eye className="w-3.5 h-3.5" />
                        View
                      </button>
                      {isAdmin && (
                        <button
                          type="button"
                          onClick={() => setDeleteTarget(inc)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium text-red-700 hover:bg-red-50"
                        >
                          <Trash2 className="w-3.5 h-3.5" />
                          Delete
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Detail Modal */}
      {selectedIncident && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4">
          <div className="bg-white rounded-2xl shadow-2xl border border-slate-200 max-w-2xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-4">
            <div className="flex items-start justify-between border-b border-slate-100 pb-4">
              <div>
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className="text-lg font-bold text-slate-900">
                    Incident #{selectedIncident.id} — {formatLabel(selectedIncident.incident_type)}
                  </h3>
                  <SeverityBadge severity={selectedIncident.severity} />
                  <StatusBadge status={selectedIncident.status} />
                </div>
                <p className="text-xs text-slate-500 mt-1">
                  Recorded: {formatDateTime(selectedIncident.timestamp)}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedIncident(null)}
                className="p-1 rounded-lg text-slate-400 hover:text-slate-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-700">
              {selectedIncident.description}
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <span className="text-slate-500 block">Confidence</span>
                <span className="font-semibold text-slate-900">
                  {selectedIncident.confidence_score !== null &&
                  selectedIncident.confidence_score !== undefined
                    ? `${(selectedIncident.confidence_score * 100).toFixed(1)}%`
                    : 'N/A'}
                </span>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <span className="text-slate-500 block">Camera ID</span>
                <span className="font-semibold text-slate-900">
                  {selectedIncident.camera_id ?? 'Unassigned'}
                </span>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <span className="text-slate-500 block">Video Job ID</span>
                <span className="font-semibold text-slate-900">
                  {selectedIncident.video_job_id ?? 'Manual / Citizen'}
                </span>
              </div>
              {selectedIncident.bounding_box && (
                <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                  <span className="text-slate-500 block">Bounding Box</span>
                  <span className="font-mono font-semibold text-slate-900">
                    {selectedIncident.bounding_box}
                  </span>
                </div>
              )}
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <span className="text-slate-500 block">Update Status</span>
                <select
                  value={selectedIncident.status}
                  onChange={(e) => handleStatusChange(selectedIncident.id, e.target.value)}
                  className="mt-1 w-full px-2 py-1 border border-slate-300 rounded bg-white text-xs"
                >
                  {INCIDENT_STATUSES.map((s) => (
                    <option key={s} value={s}>{formatLabel(s)}</option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <h4 className="text-sm font-semibold text-slate-900 mb-2">Evidence Snapshot</h4>
              <AuthorizedEvidenceImage
                evidencePath={selectedIncident.evidence_path}
                alt={`Incident ${selectedIncident.id} evidence`}
              />
            </div>
          </div>
        </div>
      )}

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        title="Delete Incident"
        message={`Permanently delete Incident #${deleteTarget?.id} (${formatLabel(
          deleteTarget?.incident_type
        )})? Associated alerts will also be removed.`}
        confirmText="Delete Incident"
        loading={deleting}
        onConfirm={handleDelete}
        onCancel={() => setDeleteTarget(null)}
      />
    </div>
  );
}
